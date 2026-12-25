import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Takes } from "../bring/api";
import { bring } from "../bring/api";
import { lithophanes, type Lithophane } from "../lithophanes/api";
import { PhotoChoice } from "./PhotoChoice";

const one = (id: string, name: string, fits = true): Lithophane => ({ id, name, made_at: "2026-12-25T10:00:00", geometry: {}, framing: {}, fits, says: fits ? "" : "Made for another lamp" });
const TAKES: Takes = { files: 10, bytes: { picture: 1000 }, kinds: { png: "picture", jpg: "picture", txt: "text" }, folder: true };
const whose = { design: "lamp-1", number: 2, photo: "photo" };

describe("a photo for a lithophane", () => {
  beforeEach(() => {
    vi.spyOn(lithophanes, "of").mockResolvedValue({ lithophanes: [one("aaaaaaaaaaaa", "Sea", false), one("bbbbbbbbbbbb", "Grandma")] });
  });
  afterEach(() => vi.restoreAllMocks());

  it("is one of My lithophanes, each lit, or none, and those made for another lamp are there and can't be chosen", async () => {
    const chosen: string[] = [];
    render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={(id) => chosen.push(id)} />);
    const grandma = await screen.findByRole("radio", { name: "Grandma" });
    expect(lithophanes.of).toHaveBeenCalledWith(whose);
    expect(screen.getAllByRole("radio").map((button) => button.getAttribute("aria-label") ?? button.textContent)).toEqual(["No photo", "Grandma", "Sea, made for another lamp"]);
    expect(screen.getByRole("radio", { name: "No photo" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: "Sea, made for another lamp" })).toBeDisabled();
    expect(screen.getByText("Made for another lamp")).toBeVisible();
    await userEvent.click(grandma);
    expect(chosen).toEqual(["bbbbbbbbbbbb"]);
  });

  it("is added the way any picture is brought, and chosen at once", async () => {
    vi.spyOn(bring, "file").mockResolvedValue({ file: { id: "cccccccccccc", name: "new.png", kind: "picture", says: "Picture", trouble: "", picture: true } });
    vi.spyOn(lithophanes, "add").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new")] });
    const chosen: string[] = [];
    const { container } = render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={(id) => chosen.push(id)} />);
    await screen.findByRole("radio", { name: "Grandma" });
    await userEvent.upload(container.querySelector<HTMLInputElement>("input[type=file]")!, new File(["x"], "new.png", { type: "image/png" }));
    await waitFor(() => expect(chosen).toEqual(["dddddddddddd"]));
    expect(lithophanes.add).toHaveBeenCalledWith(whose, "cccccccccccc");
    expect(screen.getByRole("radio", { name: "new" })).toBeVisible();
  });

  it("keeps to the limits of what is brought, and says so", async () => {
    const file = vi.spyOn(bring, "file");
    const { container } = render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={() => undefined} />);
    const input = container.querySelector<HTMLInputElement>("input[type=file]")!;
    await userEvent.upload(input, new File(["x".repeat(2000)], "big.png", { type: "image/png" }));
    expect(screen.getByRole("status")).toHaveTextContent("It is larger than 0 MB");
    await userEvent.upload(input, new File(["x"], "notes.txt", { type: "text/plain" }), { applyAccept: false });
    expect(screen.getByRole("status")).toHaveTextContent("Add a photo");
    expect(file).not.toHaveBeenCalled();
  });
});

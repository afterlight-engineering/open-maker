import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Takes } from "../bring/api";
import { bring } from "../bring/api";
import { FIRST, lithophanes, type Lithophane, type Look } from "../lithophanes/api";
import { PhotoChoice } from "./PhotoChoice";

const one = (id: string, name: string, fits = true): Lithophane => ({ id, name, made_at: "2026-12-25T10:00:00", geometry: {}, framing: FIRST, fits, says: fits ? "" : "Made for another lamp" });
const LOOK: Look = { lit: "data:image/png;base64,AAAA", framing: FIRST, aspect: 1.2747, frame: { left: 0.1, top: 0, width: 0.8, height: 1 } };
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

  it("is added the way any picture is brought, framed, and chosen once it is kept", async () => {
    vi.spyOn(bring, "file").mockResolvedValue({ file: { id: "cccccccccccc", name: "new.png", kind: "picture", says: "Picture", trouble: "", picture: true } });
    vi.spyOn(lithophanes, "add").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new")] });
    vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    vi.spyOn(lithophanes, "change").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new")] });
    const chosen: string[] = [];
    const { container } = render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={(id) => chosen.push(id)} />);
    await screen.findByRole("radio", { name: "Grandma" });
    await userEvent.upload(container.querySelector<HTMLInputElement>("input[type=file]")!, new File(["x"], "new.png", { type: "image/png" }));
    expect(await screen.findByRole("region", { name: "Make a lithophane" })).toBeVisible();
    expect(lithophanes.add).toHaveBeenCalledWith(whose, "cccccccccccc");
    expect(chosen).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Keep" }));
    await waitFor(() => expect(chosen).toEqual(["dddddddddddd"]));
    expect(lithophanes.change).toHaveBeenCalledWith(whose, "dddddddddddd", FIRST, false); // nobody has it yet: framed as it is
    expect(screen.queryByRole("region", { name: "Make a lithophane" })).toBeNull();
  });

  it("is framed with four things only, seen lit, and an older one framed anew becomes another one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const look = vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    vi.spyOn(lithophanes, "change").mockResolvedValue({ lithophane: one("eeeeeeeeeeee", "Grandma"), lithophanes: [] });
    const chosen: string[] = [];
    render(<PhotoChoice label="Photo" value="bbbbbbbbbbbb" whose={whose} takes={TAKES} onChoose={(id) => chosen.push(id)} />);
    await userEvent.click(await screen.findByRole("button", { name: "Make a lithophane" }));
    const editor = screen.getByRole("region", { name: "Make a lithophane" });
    expect(within(editor).getAllByRole("slider").map((one) => one.closest("label")!.textContent)).toEqual(["Zoom", "Dark", "Light"]);
    expect(within(editor).getAllByRole("checkbox").map((one) => one.closest("label")!.textContent)).toEqual(["Fill the sides", "Grey background"]);
    expect(within(editor).getByRole("group", { name: "Levels" })).toBeVisible();
    await userEvent.click(within(editor).getByRole("checkbox", { name: "Grey background" }));
    fireEvent.change(within(editor).getByRole("slider", { name: "Dark" }), { target: { value: "0.1" } });
    await vi.advanceTimersByTimeAsync(200);
    expect(look).toHaveBeenLastCalledWith(whose, "bbbbbbbbbbbb", { ...FIRST, grey: true, low: 0.1 });
    expect(look.mock.calls.length).toBeLessThanOrEqual(3); // not with each step, once they rest
    expect(await within(editor).findByRole("img", { name: "As it looks lit" })).toHaveAttribute("src", LOOK.lit);
    await userEvent.click(within(editor).getByRole("button", { name: "Keep" }));
    await waitFor(() => expect(chosen).toEqual(["eeeeeeeeeeee"]));
    expect(lithophanes.change).toHaveBeenCalledWith(whose, "bbbbbbbbbbbb", { ...FIRST, grey: true, low: 0.1 }, true);
    vi.useRealTimers();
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

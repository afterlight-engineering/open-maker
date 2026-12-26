import { fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Takes } from "../bring/api";
import { bring } from "../bring/api";
import { FIRST, lithophanes, type Lithophane, type Look } from "../lithophanes/api";
import { forgetLightIt, useLightIt } from "../viewer/lightIt";
import { IN_VIEW, PhotoChoice } from "./PhotoChoice";

const one = (id: string, name: string, fits = true): Lithophane => ({ id, name, made_at: "2026-12-25T10:00:00", geometry: {}, framing: FIRST, fits, says: fits ? "" : "Made for another kind of lamp", size: 1 });
const LOOK: Look = { lit: "data:image/png;base64,AAAA", framing: FIRST, aspect: 1.2747, frame: { left: 0.1, top: 0, width: 0.8, height: 1 } };
const TAKES: Takes = { files: 10, bytes: { picture: 1000 }, kinds: { png: "picture", jpg: "picture", txt: "text" }, folder: true };
const whose = { design: "lamp-1", number: 2, photo: "photo" };

describe("a photo for a lithophane", () => {
  beforeEach(() => {
    vi.spyOn(lithophanes, "of").mockResolvedValue({ lithophanes: [one("aaaaaaaaaaaa", "Sea", false), one("bbbbbbbbbbbb", "Grandma")] });
  });
  afterEach(() => {
    vi.restoreAllMocks();
    forgetLightIt();
  });

  it("asks to make a lithophane first, then offers two rows of My lithophanes, each lit, with Plain, and its size under them", async () => {
    const chosen: [string, number | undefined][] = [];
    render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} sizing={<p>The size</p>} onChoose={(id, size) => chosen.push([id, size])} />);
    const grandma = await screen.findByRole("radio", { name: "Grandma" });
    expect(lithophanes.of).toHaveBeenCalledWith(whose);
    const order = [screen.getByRole("button", { name: "Make a lithophane" }), screen.getByRole("radiogroup", { name: "Choose lithophane" }), screen.getByRole("button", { name: /Open full library/ }), screen.getByText("The size")];
    expect(order.every((one, at) => at === 0 || order[at - 1]!.compareDocumentPosition(one) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(true);
    expect(screen.getAllByRole("radio").map((button) => button.getAttribute("aria-label") ?? button.textContent)).toEqual(["Plain", "Grandma"]); // the one for another kind of lamp is only in the library
    expect(screen.getByRole("radio", { name: "Plain" })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(grandma);
    expect(chosen).toEqual([["bbbbbbbbbbbb", 1]]); // and the size it was made at
  });

  it("marks our sample lithophane, which comes with Open Maker, as the sample", async () => {
    vi.spyOn(lithophanes, "of").mockResolvedValue({ lithophanes: [one("bbbbbbbbbbbb", "Grandma"), { ...one("5a3b1e000001", "Sample"), sample: true }] });
    render(<PhotoChoice label="Photo" value="5a3b1e000001" whose={whose} takes={TAKES} onChoose={() => undefined} />);
    const sample = await screen.findByRole("radio", { name: "Sample" });
    expect(sample).toHaveAttribute("aria-checked", "true");
    expect(within(sample).getByText("Sample")).toBeVisible();
    expect(within(screen.getByRole("radio", { name: "Grandma" })).queryByText("Sample")).toBeNull();
  });

  it("shows two rows at most, and the chosen one among them, and the rest in the whole library", async () => {
    const many = Array.from({ length: 12 }, (_, at) => one(at.toString(16).padStart(12, "0"), `Photo ${at}`));
    vi.spyOn(lithophanes, "of").mockResolvedValue({ lithophanes: many });
    vi.spyOn(lithophanes, "remove").mockResolvedValue({ lithophanes: many.slice(1) });
    const chosen: string[] = [];
    render(<PhotoChoice label="Photo" value={many[10]!.id} whose={whose} takes={TAKES} onChoose={(id) => chosen.push(id)} />);
    await screen.findByRole("radio", { name: "Photo 0" });
    expect(screen.getAllByRole("radio")).toHaveLength(IN_VIEW);
    expect(screen.getByRole("radio", { name: "Photo 10" })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(screen.getByRole("button", { name: "Open full library (12)" }));
    const library = screen.getByRole("dialog", { name: "My lithophanes" });
    expect(within(library).getAllByRole("listitem")).toHaveLength(12);
    await userEvent.click(within(library).getByRole("button", { name: "Choose Photo 11" }));
    expect(chosen).toEqual([many[11]!.id]);
    expect(screen.queryByRole("dialog", { name: "My lithophanes" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Open full library (12)" }));
    await userEvent.click(within(screen.getByRole("dialog", { name: "My lithophanes" })).getByRole("button", { name: "Take Photo 0 away" }));
    await waitFor(() => expect(lithophanes.remove).toHaveBeenCalledWith(whose, many[0]!.id));
  });

  it("has those made for another kind of lamp in the library, where they can't be chosen", async () => {
    render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: /Open full library/ }));
    const sea = within(screen.getByRole("dialog", { name: "My lithophanes" })).getByRole("button", { name: "Sea, made for another kind of lamp" });
    expect(sea).toBeDisabled();
  });

  it("asks for a photo, frames it, and Generate makes it and chooses it, at the size the lamp is now", async () => {
    vi.spyOn(bring, "file").mockResolvedValue({ file: { id: "cccccccccccc", name: "new.png", kind: "picture", says: "Picture", trouble: "", picture: true } });
    vi.spyOn(lithophanes, "add").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new")] });
    vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    vi.spyOn(lithophanes, "change").mockResolvedValue({ lithophane: { ...one("dddddddddddd", "new"), size: 0 }, lithophanes: [one("dddddddddddd", "new")] });
    const chosen: [string, number | undefined][] = [];
    const { container } = render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} size={0} onChoose={(id, size) => chosen.push([id, size])} />);
    await screen.findByRole("radio", { name: "Grandma" });
    const input = container.querySelector<HTMLInputElement>("input[type=file]")!;
    const asked = vi.spyOn(input, "click").mockImplementation(() => undefined);
    await userEvent.click(screen.getByRole("button", { name: "Make a lithophane" }));
    expect(asked).toHaveBeenCalled(); // the photos open at once
    await userEvent.upload(input, new File(["x"], "new.png", { type: "image/png" }));
    expect(await screen.findByRole("dialog", { name: "Make a lithophane" })).toBeVisible();
    expect(lithophanes.add).toHaveBeenCalledWith(whose, "cccccccccccc", 0);
    expect(chosen).toEqual([]);
    expect(screen.queryByRole("button", { name: "Keep" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    await waitFor(() => expect(chosen).toEqual([["dddddddddddd", 0]]));
    expect(lithophanes.change).toHaveBeenCalledWith(whose, "dddddddddddd", FIRST, false, 0); // nobody has it yet: framed as it is
    expect(screen.queryByRole("dialog", { name: "Make a lithophane" })).toBeNull();
  });

  it("takes a photo that was just added away again when another one is chosen instead, or none", async () => {
    vi.spyOn(bring, "file").mockResolvedValue({ file: { id: "cccccccccccc", name: "new.png", kind: "picture", says: "Picture", trouble: "", picture: true } });
    vi.spyOn(lithophanes, "add").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new")] });
    vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    const remove = vi.spyOn(lithophanes, "remove").mockResolvedValue({ lithophanes: [] });
    const { container } = render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={() => undefined} />);
    await screen.findByRole("radio", { name: "Grandma" });
    const input = container.querySelector<HTMLInputElement>("input[type=file]")!;
    const asked = vi.spyOn(input, "click").mockImplementation(() => undefined);
    await userEvent.upload(input, new File(["x"], "new.png", { type: "image/png" }));
    await userEvent.click(await screen.findByRole("button", { name: "Choose another photo" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(whose, "dddddddddddd"));
    expect(asked).toHaveBeenCalled();
    await userEvent.upload(input, new File(["x"], "new.png", { type: "image/png" }));
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(remove).toHaveBeenCalledTimes(2));
  });

  it("is framed with four things only, seen lit, and an older one framed anew from the library becomes another one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const look = vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    vi.spyOn(lithophanes, "change").mockResolvedValue({ lithophane: one("eeeeeeeeeeee", "Grandma"), lithophanes: [] });
    const chosen: string[] = [];
    render(<PhotoChoice label="Photo" value="bbbbbbbbbbbb" whose={whose} takes={TAKES} size={1} onChoose={(id) => chosen.push(id)} />);
    await userEvent.click(await screen.findByRole("button", { name: /Open full library/ }));
    await userEvent.click(screen.getByRole("button", { name: "Frame Grandma again" }));
    const editor = screen.getByRole("dialog", { name: "Make a lithophane" });
    expect(within(editor).getAllByRole("slider").map((one) => one.closest("label")!.textContent)).toEqual(["Zoom", "Dark", "Light"]);
    expect(within(editor).getAllByRole("checkbox").map((one) => one.closest("label")!.textContent)).toEqual(["Fill the sides", "Grey background"]);
    expect(within(editor).getByRole("group", { name: "Levels" })).toBeVisible();
    expect(within(editor).queryByRole("button", { name: "Choose another photo" })).toBeNull();
    await userEvent.click(within(editor).getByRole("checkbox", { name: "Grey background" }));
    fireEvent.change(within(editor).getByRole("slider", { name: "Dark" }), { target: { value: "0.1" } });
    await vi.advanceTimersByTimeAsync(200);
    expect(look).toHaveBeenLastCalledWith(whose, "bbbbbbbbbbbb", { ...FIRST, grey: false, low: 0.1 });
    expect(look.mock.calls.length).toBeLessThanOrEqual(3); // not with each step, once they rest
    expect(await within(editor).findByRole("img", { name: "As it looks lit" })).toHaveAttribute("src", LOOK.lit);
    await userEvent.click(within(editor).getByRole("button", { name: "Generate" }));
    await waitFor(() => expect(chosen).toEqual(["eeeeeeeeeeee"]));
    expect(lithophanes.change).toHaveBeenCalledWith(whose, "bbbbbbbbbbbb", { ...FIRST, grey: false, low: 0.1 }, true, 1);
    vi.useRealTimers();
  });

  it("has Light it beside Make a lithophane: off until pressed, Plain or not, and the same as the bar under the design", async () => {
    const seen = renderHook(() => useLightIt(whose.design)); // the bar's button
    const { rerender } = render(<PhotoChoice label="Photo" value="bbbbbbbbbbbb" whose={whose} takes={TAKES} onChoose={() => undefined} />);
    await screen.findByRole("radio", { name: "Grandma" });
    const light = screen.getByRole("button", { name: /Light it/ });
    expect(light).toHaveAttribute("aria-pressed", "false"); // white plastic, as printed
    expect(screen.getByRole("button", { name: "Make a lithophane" }).compareDocumentPosition(light) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await userEvent.click(light);
    expect(screen.getByRole("button", { name: /Lit/ })).toHaveAttribute("aria-pressed", "true");
    expect(seen.result.current).toBe(true);
    rerender(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={() => undefined} />);
    expect(screen.getByRole("button", { name: /Lit/ })).toHaveAttribute("aria-pressed", "true"); // the plain panel lights up too, lamp or not
  });

  it("shows what was just generated, and what is chosen from My lithophanes, as printed: it is lit only when asked", async () => {
    vi.spyOn(bring, "file").mockResolvedValue({ file: { id: "cccccccccccc", name: "new.png", kind: "picture", says: "Picture", trouble: "", picture: true } });
    vi.spyOn(lithophanes, "add").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new")] });
    vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    vi.spyOn(lithophanes, "change").mockResolvedValue({ lithophane: one("dddddddddddd", "new"), lithophanes: [one("dddddddddddd", "new"), one("bbbbbbbbbbbb", "Grandma")] });
    const chosen: string[] = [];
    const seen = renderHook(() => useLightIt(whose.design));
    const { container } = render(<PhotoChoice label="Photo" value="" whose={whose} takes={TAKES} onChoose={(id) => chosen.push(id)} />);
    await screen.findByRole("radio", { name: "Grandma" });
    vi.spyOn(container.querySelector<HTMLInputElement>("input[type=file]")!, "click").mockImplementation(() => undefined);
    await userEvent.upload(container.querySelector<HTMLInputElement>("input[type=file]")!, new File(["x"], "new.png", { type: "image/png" }));
    await userEvent.click(await screen.findByRole("button", { name: "Generate" }));
    await waitFor(() => expect(chosen).toEqual(["dddddddddddd"]));
    await userEvent.click(screen.getByRole("radio", { name: "Grandma" })); // and another chosen from My lithophanes
    expect(chosen).toEqual(["dddddddddddd", "bbbbbbbbbbbb"]);
    expect(seen.result.current).toBe(false);
  });

  it("frames a tall photo no higher than a laptop has room for: narrower instead, so the sheet needs no scrolling", async () => {
    vi.spyOn(lithophanes, "look").mockResolvedValue(LOOK);
    render(<PhotoChoice label="Photo" value="bbbbbbbbbbbb" whose={whose} takes={TAKES} size={1} onChoose={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: /Open full library/ }));
    await userEvent.click(screen.getByRole("button", { name: "Frame Grandma again" }));
    const photo = within(screen.getByRole("dialog", { name: "Make a lithophane" })).getByRole("img", { name: "The photo" });
    Object.defineProperties(photo, { naturalWidth: { value: 1000 }, naturalHeight: { value: 2000 } });
    fireEvent.load(photo);
    const room = photo.parentElement!;
    expect(Number(room.style.getPropertyValue("--aspect"))).toBeLessThan(1); // as tall as the photo, and adjust.css keeps it to --most-photo high
    const sheet = (await import("./adjust.css?raw")).default;
    expect(sheet).toMatch(/\.litho-editor \.on-photo \{[^}]*width: min\(100%, calc\(var\(--most-photo\) \* var\(--aspect/);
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

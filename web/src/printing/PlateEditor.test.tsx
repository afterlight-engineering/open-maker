import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { arrange } from "./arrange";
import { PlateEditor } from "./PlateEditor";
import { usePlateEditor, usePlates, type PlateLayout, type PlateOverview } from "./usePlates";

const setup = { design: "d", number: 3, printer: "A1", slicer: "OrcaSlicer", nozzle: 0.4 };
const original = { name: "Block", plate: 1, x: 100, y: 90 };

function fixture() {
  const requests: { layout?: PlateLayout }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_path, options) => {
    const request = JSON.parse(options.body);
    requests.push(request);
    const layout: PlateLayout = request.layout ?? [original];
    if (layout.some((one) => one.x === 13)) return Response.json({ ok: false, error: { message: "Excluded area" } }, { status: 422 });
    const placements = layout.map(({ name, plate, x, y }) => ({ name, plate, center: [x, y, 4], axes: [1,0,0,0,1,0,0,0,1], size: [20, 10, 8] }));
    const plates = [...new Set(layout.map((one) => one.plate))].map((plate) => ({ plate, parts: [], supports: false, brim: false }));
    return Response.json({ ok: true, data: { plates, arrangement: { size: [200, 180, 200], placements } } });
  }));
  return requests;
}

function useEditor(current: typeof setup | null = setup) {
  const initial = usePlates(current, false);
  return usePlateEditor(initial, current, false, undefined, false);
}

afterEach(() => vi.unstubAllGlobals());

it("adds a draft plate, duplicates there, moves by millimetres and resets to the automatic plan", async () => {
  const requests = fixture();
  function Panel() {
    const editor = useEditor();
    return editor.arrangement && <PlateEditor overview={{ ...editor.arrangement, count: editor.beds, selected: 1, locked: false, choose: editor.choose }} views={null} />;
  }
  render(<Panel />);
  expect(await screen.findByRole("toolbar", { name: "Build plates" })).toBeVisible();
  expect(screen.queryByRole("textbox", { name: "X position" })).toBeNull();
  const button = (name: string) => screen.getByRole("button", { name });
  fireEvent.click(button("Add plate"));
  expect(requests).toHaveLength(1);
  expect(screen.queryByRole("button", { name: /Duplicate/ })).toBeNull();
  fireEvent.keyDown(document.body, { key: "c", metaKey: true });
  await waitFor(() => expect(requests.at(-1)?.layout).toEqual([original, { ...original, plate: 2 }]));
  fireEvent.click(button("Position"));
  const x = await screen.findByRole("textbox", { name: "X position" });
  await waitFor(() => expect(x).toBeEnabled());
  expect(fireEvent.keyDown(x, { key: "c", ctrlKey: true })).toBe(true);
  fireEvent.change(x, { target: { value: "74" } });
  fireEvent.blur(x);
  await waitFor(() => expect(requests.at(-1)?.layout).toEqual([original, { ...original, plate: 2, x: 74 }]));
  await waitFor(() => expect(button("Reset arrangement")).toBeEnabled());
  fireEvent.click(button("Reset arrangement"));
  expect(screen.queryByRole("button", { name: "Remove copy" })).toBeNull();
});

it("asks once for a size that is still changing, waits for a busy slicer, and can be asked again", async () => {
  let answers: Response[] = [];
  const refused = (code: string, message: string) => Response.json({ ok: false, error: { code, message } }, { status: 409 });
  const asked = vi.fn(async () => answers.shift() ?? Response.json({ ok: true, data: { plates: [{ plate: 1, parts: [], supports: false, brim: false }] } }));
  vi.stubGlobal("fetch", asked);
  const { result, rerender } = renderHook((width: number) => usePlates({ width }, false), { initialProps: 0 });
  await waitFor(() => expect(result.current.plates).toHaveLength(1));
  for (let width = 1; width < 10; width++) rerender(width); // an arrow key that is held
  answers = [refused("slicer_busy", "The slicing queue is full.")];
  await waitFor(() => expect(result.current.plates).toHaveLength(1), { timeout: 4000 });
  expect(asked).toHaveBeenCalledTimes(3);
  expect(result.current.problem).toBeFalsy();
  answers = [refused("slice_failed", "It went wrong.")];
  rerender(20);
  await waitFor(() => expect(result.current.problem).toBe("It went wrong."));
  act(() => result.current.retry?.());
  await waitFor(() => expect(result.current.plates).toHaveLength(1));
  expect(result.current.retry).toBeUndefined();
});

it("shares validated placements with chat and never treats an empty bed as a slice", async () => {
  fixture();
  const { result, rerender } = renderHook(useEditor, { initialProps: setup as typeof setup | null });
  const ready = () => waitFor(() => expect(result.current.loading).toBe(false));
  await ready();
  act(() => result.current.applyAction({ action: "duplicate" }));
  await ready();
  expect(result.current.layout).toHaveLength(2);
  const copy = result.current.layout![1]!;
  expect(Math.abs(copy.x - 100) >= 25 || Math.abs(copy.y - 90) >= 15).toBe(true);
  act(() => result.current.applyAction({ action: "add" }));
  expect(result.current.beds).toBe(2);
  expect(result.current.plates).toHaveLength(1);
  act(() => result.current.applyAction({ action: "move", object: "Block", copy: 2, plate: 2, x: 30, y: 40 }));
  await ready();
  expect(result.current.selected?.plate).toBe(2);
  expect(result.current.arrangement?.placements[1]?.center).toEqual([30, 40, 4]);
  expect(result.current.layout).toEqual([original, { ...original, plate: 2, x: 30, y: 40 }]);
  act(() => result.current.applyAction({ action: "move", x: 13 }));
  await ready();
  expect(result.current.problem).toMatch(/Excluded area/);
  act(() => result.current.applyAction({ action: "move", x: 41 }));
  await ready();
  expect(result.current.problem).toBeFalsy();
  expect(result.current.layout?.[1]?.x).toBe(41);
  rerender(null);
  expect(result.current.layout).toBeUndefined();
  rerender({ ...setup, nozzle: 0.6 });
  await ready();
  expect(result.current.layout?.[1]?.x).toBe(41);
  expect(result.current.beds).toBe(2);
  rerender({ ...setup, number: 4 });
  await ready();
  expect(result.current.layout).toBeUndefined();
  expect(result.current.beds).toBe(1);
});

it("previews movement locally, keeps the spare plate while moving, and lets people remove one copy", async () => {
  const requests = fixture();
  const { result } = renderHook(() => useEditor());
  const ready = () => waitFor(() => expect(result.current.loading).toBe(false));
  await ready();
  act(() => result.current.applyAction({ action: "add" }));
  act(() => result.current.slide(0, 66));
  expect(result.current.arrangement?.placements[0]?.center[0]).toBe(66);
  expect(requests).toHaveLength(1);
  act(() => result.current.arrangement?.edit?.place(1, 66, 52));
  await ready();
  expect(result.current.beds).toBe(2);
  expect(result.current.layout).toEqual([{ ...original, x: 66, y: 52 }]);
  act(() => result.current.applyAction({ action: "duplicate" }));
  await ready();
  expect(result.current.layout?.[1]?.plate).toBe(2);
  act(() => result.current.remove());
  await ready();
  expect(result.current.layout).toEqual([{ ...original, x: 66, y: 52 }]);
  expect(result.current.beds).toBe(1);
});

it("copies the right-clicked part and leaves typing and selected text alone", async () => {
  const requests = fixture();
  const { result } = renderHook(() => useEditor());
  await waitFor(() => expect(result.current.loading).toBe(false));
  const show = () => <PlateEditor overview={{ ...result.current.arrangement!, count: 1, selected: 1, locked: false, choose: vi.fn() }} views={null} />;
  const { rerender } = render(show());
  act(() => result.current.arrangement!.edit!.pick(0, { x: 70, y: 80 }));
  rerender(show());
  fireEvent.click(screen.getByRole("menuitem", { name: "Duplicate" }));
  await waitFor(() => expect(requests.at(-1)?.layout).toHaveLength(2));
  await waitFor(() => expect(result.current.loading).toBe(false));
  rerender(show());
  expect(screen.queryByRole("menu")).toBeNull();
  const selection = window.getSelection()!;
  selection.selectAllChildren(screen.getByText("Position"));
  expect(fireEvent.keyDown(document.body, { key: "c", ctrlKey: true })).toBe(true);
  selection.removeAllRanges();
  expect(fireEvent.keyDown(document.body, { key: "c", ctrlKey: true, repeat: true })).toBe(true);
  expect(fireEvent.keyDown(document.body, { key: "c", ctrlKey: true })).toBe(false);
  await waitFor(() => expect(requests.at(-1)?.layout).toHaveLength(3));
  expect(requests).toHaveLength(3);
});

it("arranges a plate without losing copies, changing their plate or ignoring the brim", async () => {
  const requests = fixture();
  function Panel() {
    const initial = usePlates(setup, false);
    const editor = usePlateEditor(initial, setup, true, 3, false);
    return editor.arrangement && <PlateEditor overview={{ ...editor.arrangement, count: editor.beds, selected: 1, locked: false, choose: editor.choose }} views={null} />;
  }
  render(<Panel />);
  const arrange = await screen.findByRole("button", { name: "Arrange" });
  await waitFor(() => expect(arrange).toBeEnabled());
  fireEvent.keyDown(document.body, { key: "c", ctrlKey: true });
  await waitFor(() => expect(requests.at(-1)?.layout).toHaveLength(2));
  await waitFor(() => expect(arrange).toBeEnabled());
  fireEvent.click(arrange);
  await waitFor(() => expect(requests.at(-1)?.layout).toEqual([{ ...original, y: 79.5 }, { ...original, y: 100.5 }]));
  await waitFor(() => expect(arrange).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Add plate" }));
  fireEvent.keyDown(document.body, { key: "c", metaKey: true });
  await waitFor(() => expect(requests.at(-1)?.layout).toHaveLength(3));
  await waitFor(() => expect(arrange).toBeEnabled());
  fireEvent.click(arrange);
  await waitFor(() => expect(requests.at(-1)?.layout?.[2]).toEqual({ ...original, plate: 2 }));
});

it("shifts a group clear of reserved areas or declines an impossible layout", () => {
  const placements: PlateOverview["placements"] = [{ name: "Block", plate: 1, center: [10, 10, 5], size: [20, 20, 10], axes: [] }];
  const bed: Pick<PlateOverview, "size" | "placements"> = { size: [100, 100, 100], placements };
  expect(arrange({ ...bed, exclusions: [[0, 0, 45, 100]] }, 2)).toEqual([{ name: "Block", plate: 1, x: 57, y: 50 }]);
  expect(arrange({ ...bed, exclusions: [[0, 0, 95, 100]] }, 2)).toBeUndefined();
});

it("rechecks the preview when a shared brim differs from a single plate in the batch", async () => {
  const requests = fixture();
  const { result } = renderHook(() => {
    const initial = usePlates(setup, false);
    const plates = initial.plates && [...initial.plates, { plate: 2, parts: [], supports: false, brim: true }];
    return usePlateEditor({ ...initial, plates }, setup, true, undefined, false);
  });
  await waitFor(() => expect(result.current.selected).toBeDefined());
  expect(requests.at(-1)).toMatchObject({ brim: true });
});

it("offers the selected copy its own actions and protects the last instance", async () => {
  const requests = fixture();
  const { result } = renderHook(() => useEditor());
  const ready = () => waitFor(() => expect(result.current.loading).toBe(false));
  await ready();
  const show = () => <PlateEditor overview={{ ...result.current.arrangement!, count: 1, selected: 1, locked: false, choose: vi.fn() }} views={null} />;
  act(() => result.current.pick(0, { x: 20, y: 25 }));
  const { rerender } = render(show());
  expect(screen.getByRole("menuitem", { name: "Delete copy" })).toBeDisabled();
  fireEvent.click(screen.getByRole("menuitem", { name: "Duplicate" }));
  await ready();
  rerender(show());
  fireEvent.click(screen.getByRole("button", { name: /Block · Copy 2/ }));
  rerender(show());
  fireEvent.click(screen.getByRole("menuitem", { name: "Move to new plate" }));
  await ready();
  expect(result.current.beds).toBe(2);
  act(() => result.current.pick(1, { x: 30, y: 40 }));
  rerender(show());
  fireEvent.click(screen.getByRole("menuitem", { name: "Centre on plate" }));
  await ready();
  expect(requests.at(-1)?.layout?.[1]).toMatchObject({ x: 100, y: 90, plate: 2 });
  rerender(show());
  fireEvent.keyDown(document.body, { key: "Delete" });
  await ready();
  expect(requests.at(-1)?.layout).toEqual([original]);
  const before = requests.length;
  act(() => result.current.remove());
  expect(requests).toHaveLength(before);
});

it("exposes the same four actions for a single selection and a group, with one layout check per action", async () => {
  const requests = fixture();
  const { result } = renderHook(() => useEditor());
  const ready = () => waitFor(() => expect(result.current.loading).toBe(false));
  await ready();
  const show = () => <PlateEditor overview={{ ...result.current.arrangement!, count: result.current.beds, selected: 1, locked: false, choose: result.current.choose }} views={null} />;
  const { rerender } = render(show());
  const button = (name: string) => screen.getByRole("button", { name });
  const click = async (label: string) => {
    const before = requests.length;
    fireEvent.click(button(label));
    await ready();
    expect(requests).toHaveLength(before + 1);
    rerender(show());
  };
  act(() => result.current.pick(0));
  rerender(show());
  expect(button("Delete copy")).toBeDisabled();
  await click("Duplicate");
  act(() => result.current.pick(0, undefined, true));
  rerender(show());
  expect(screen.getByText("2 selected")).toBeVisible();
  expect(button("Delete copies")).toBeDisabled();
  await click("Centre on plate");
  const pair = result.current.layout!;
  expect(pair[0]!.x + pair[1]!.x).toBe(200);
  expect(pair[0]!.y + pair[1]!.y).toBe(180);
  await click("Duplicate");
  expect(result.current.layout).toHaveLength(4);
  expect(result.current.arrangement!.edit!.selection).toEqual([2, 3]);
  act(() => result.current.pick(2, { x: 10, y: 10 }));
  rerender(show());
  expect(screen.getByRole("menuitem", { name: "Delete copies" })).toBeEnabled();
  fireEvent.click(screen.getByRole("menuitem", { name: "Move to new plate" }));
  await ready();
  rerender(show());
  expect(result.current.layout!.map(part => part.plate)).toEqual([1, 1, 2, 2]);
  await click("Delete copies");
  expect(result.current.layout).toEqual(pair);
  act(() => result.current.pick(0));
  act(() => result.current.pick(1, undefined, true));
  act(() => result.current.pick(0, undefined, true));
  expect(result.current.arrangement!.edit!.selection).toEqual([1]);
  act(() => result.current.arrangement!.edit!.clear!());
  rerender(show());
  expect(screen.queryByRole("button", { name: "Duplicate" })).toBeNull();
});

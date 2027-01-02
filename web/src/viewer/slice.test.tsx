import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { BuiltRevision } from "../api/types";
import { GcodePanel, type Command } from "../printing/GcodePanel";
import { useSliceInspection } from "../printing/SlicePreview";
import { SlicePaths } from "../printing/SlicePaths";
import { Stage } from "./Stage";
import type { ViewProps } from "./View";

vi.mock("./View", () => ({
  View: ({ plate, sliced, overview }: ViewProps) =>
    overview ? <output aria-label="Arranged model">{overview.slicing ? "Scanning" : "Ready"}</output> : sliced ? <output aria-label="Build plate preview">{plate?.join(" × ")}</output> : null,
}));

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
});
afterEach(() => { vi.unstubAllGlobals(); });

const built: BuiltRevision = { kind: "tray", revision: "tray/1", mesh: { vertices: [], indices: [] } };
const stage = {
  built, version: 1, colour: { hexes: ["#dedede"], finish: "" as const }, room: { left: 0, right: 0, top: 0, bottom: 0 },
  dimmed: false, area: null, facings: {}, rests: false, seen: built, forSteps: { title: "Tray", filament: () => undefined, onAsk: vi.fn() },
};

it("opens sliced layers in the design viewer with just the build plate", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers: [
    { height: 0.2, paths: { "Outer wall": [10, 20, 0.2, 20, 20, 0.2] }, moves: [["Outer wall", 1]] },
    { height: 0.4, paths: { "Sparse infill": [20, 20, 0.4, 25, 25, 0.4] }, moves: [["Sparse infill", 1]] },
  ] } })));
  render(<Stage {...stage} sliced={{ job: "tray-sliced", plate: [320, 300, 340] }} />);
  const toolbar = await screen.findByRole("toolbar", { name: "Sliced preview" });
  const slider = await within(toolbar).findByRole("slider", { name: "Layer" });
  expect(slider).toHaveValue("2");
  const paths = within(toolbar).getByRole("button", { name: "Toolpaths" });
  await userEvent.click(paths);
  const features = screen.getByRole("button", { name: "Visible features" });
  expect(features).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("checkbox", { name: "Outer wall" })).toBeNull();
  expect(screen.queryByRole("slider", { name: "Path through this layer" })).toBeNull();
  await userEvent.click(features);
  expect(features).toHaveAttribute("aria-expanded", "true");
  const wall = () => screen.getByText("Outer wall").querySelector(".slice-swatch");
  expect(wall()).toHaveStyle({ backgroundColor: "#dedede" });
  const byFeature = screen.getByRole("checkbox", { name: "Colour by feature" });
  expect(byFeature.closest("label")).toHaveClass("switch");
  expect(screen.getByRole("checkbox", { name: "Show only this layer" }).closest("label")).toHaveClass("switch");
  const filter = screen.getByRole("checkbox", { name: "Outer wall" });
  expect(filter).toHaveAccessibleDescription("The outside of the print.");
  expect(screen.getByText("The outside of the print.")).toBeVisible();
  expect(filter.closest("label")).toHaveClass("switch");
  await userEvent.click(filter);
  expect(filter).not.toBeChecked();
  await userEvent.click(features);
  await userEvent.click(features);
  expect(screen.getByRole("checkbox", { name: "Outer wall" })).not.toBeChecked();
  await userEvent.click(byFeature);
  expect(wall()).toHaveStyle({ backgroundColor: "#f29a45" });
  await userEvent.click(byFeature);
  expect(wall()).toHaveStyle({ backgroundColor: "#dedede" });
  await userEvent.click(paths);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByRole("status", { name: "Build plate preview" })).toHaveTextContent("320 × 300 × 340");
  expect(within(toolbar).queryByRole("button", { name: "Back to design" })).toBeNull();
  await userEvent.click(within(toolbar).getByRole("button", { name: "View" }));
  expect(screen.getByRole("button", { name: "Top view" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Show printer" })).toBeNull();
});

it("moves the layer and path sliders along the same track as Adjust", async () => {
  const layers = [0.2, 0.4, 0.6].map((height) => ({ height, paths: { Wall: Array(24).fill(0) }, moves: [["Wall", 4]] }));
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers, commands: [1, 2, 3, 4].map(n => [n, n, "G1 X" + n]) } })));
  render(<Stage {...stage} sliced={{ job: "tray", plate: [320, 300, 340] }} />);
  const layer = await screen.findByRole("slider", { name: "Layer" });
  expect(layer.closest(".slide")).toHaveStyle({ "--at": "1" });
  fireEvent.change(layer, { target: { value: "2" } });
  expect(layer.closest(".slide")).toHaveStyle({ "--at": "0.5" });
  expect(layer).toHaveAttribute("aria-valuetext", "2 of 3, 0.4 millimetres");
  await userEvent.click(screen.getByRole("button", { name: "G-code" }));
  await screen.findByText("G1 X4");
  const panel = screen.getByRole("region", { name: "G-code" });
  const path = within(panel).getByRole("slider", { name: "Move in layer 2" });
  fireEvent.change(path, { target: { value: "1" } });
  expect(path.closest(".slide")).toHaveStyle({ "--at": "0.25" });
  fireEvent.change(layer, { target: { value: "1" } });
  expect(layer.closest(".slide")).toHaveStyle({ "--at": "0" });
  await waitFor(() => expect(path).toHaveValue("4"));
});

it("disables the layer slider for a single layer", async () => {
  const layers = [{ height: 0.2, paths: {}, moves: [] }];
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers } })));
  render(<Stage {...stage} sliced={{ job: "tray", plate: [320, 300, 340] }} />);
  expect(await screen.findByRole("slider", { name: "Layer" })).toBeDisabled();
});

it("keeps the inspected layer when revisiting a slice, and resets for a new slice", async () => {
  const layers = [0.2, 0.4, 0.6].map((height) => ({ height, paths: {}, moves: [] }));
  const read = vi.fn(async () => Response.json({ ok: true, data: { layers } }));
  vi.stubGlobal("fetch", read);
  const sliced = { job: "first", plate: [256, 256, 256] };
  const { rerender } = render(<Stage {...stage} sliced={sliced} />);
  fireEvent.change(await screen.findByRole("slider", { name: "Layer" }), { target: { value: "2" } });
  rerender(<Stage {...stage} />);
  rerender(<Stage {...stage} sliced={sliced} />);
  expect(read).toHaveBeenCalledOnce();
  expect(screen.getByRole("slider", { name: "Layer" })).toHaveValue("2");
  rerender(<Stage {...stage} sliced={{ ...sliced, job: "second" }} />);
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("3");
});

it("keeps a large build in view and reads the full paths for a layer between samples", async () => {
  const layers = [0.2, 0.4, 0.6].map((height) => ({ height, paths: {}, moves: [] }));
  const full = { height: 0.2, paths: { Perimeter: [0, 0, 0.2, 1, 1, 0.2] }, moves: [["Perimeter", 1]] };
  const fetch = vi.fn(async (url: string) => Response.json({ ok: true, data: url.endsWith("&layer=1") ? { layers: [full] } : { layers, stride: 2 } }));
  vi.stubGlobal("fetch", fetch);
  render(<Stage {...stage} sliced={{ job: "large", plate: [256, 256, 256] }} />);
  const layer = await screen.findByRole("slider", { name: "Layer" });
  expect(screen.getByRole("status", { name: "Sampled preview" })).toHaveTextContent("Showing every 2 layers");
  fireEvent.change(layer, { target: { value: "1" } });
  await userEvent.click(screen.getByRole("button", { name: "Toolpaths" }));
  await userEvent.click(screen.getByRole("button", { name: "Visible features" }));
  expect(await screen.findByText("Perimeter")).toBeVisible();
  expect(screen.getByText(/every 2 layers/i)).toBeVisible();
  expect(fetch.mock.calls.at(-1)?.[0]).toBe("/api/printing?preview=large&layer=1");
  fireEvent.change(layer, { target: { value: "2" } });
  expect(screen.queryByText("Perimeter")).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(2);
});

it("ignores a late reply for an earlier job", async () => {
  const response = (...heights: number[]) => Response.json({ ok: true, data: {
    layers: heights.map((height) => ({ height, paths: {}, moves: [] })),
  } });
  let complete!: (response: Response) => void;
  const pending = new Promise<Response>((resolve) => { complete = resolve; });
  const read = vi.fn().mockReturnValueOnce(pending).mockResolvedValueOnce(response(0.2, 0.4));
  vi.stubGlobal("fetch", read);
  const plate = [256, 256, 256];
  const { rerender } = render(<Stage {...stage} sliced={{ job: "old", plate }} />);
  rerender(<Stage {...stage} sliced={{ job: "new", plate }} />);
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("2");
  await act(async () => complete(response(0.25)));
  expect(screen.getByRole("slider", { name: "Layer" })).toHaveValue("2");
  expect(read).toHaveBeenCalledTimes(2);
});

it("draws solid extrusion instances at plate coordinates and clips the selected layer by segment count", () => {
  const layers = [0.2, 0.45].map((height) => ({
    height, paths: { Wall: [0, 0, height, 20, 0, height, 20, 0, height, 300, 210, height], Travel: [0, 0, height, 2, 0, height] },
    widths: { Wall: [0.54, 0.4] }, moves: [],
  }));
  const { result, rerender } = renderHook((hidden: Set<string>) => SlicePaths({
    filament: "#017344", layers, roles: ["Wall", "Travel"], hidden, first: 2, last: 2,
    current: new Map([["Wall", 1], ["Travel", 1]]), plate: [300, 210, 320],
  }), { initialProps: new Set<string>() });
  const wall = () => result.current.props.children[0];
  const travel = result.current.props.children[1];
  expect(wall().type).toBe("instancedMesh");
  expect(wall().props.visible).toBe(true);
  expect(wall().props.count).toBe(1);
  const matrix = wall().props.children[0].props.args[0];
  // A flat contact patch joins adjacent beads without widening the toolpath.
  const edge = wall().props.args[0].getAttribute("position");
  const top = Array.from({ length: edge.count }, (_, i) => i).filter(i => edge.getY(i) > 0.499);
  expect(Math.max(...top.map(i => edge.getZ(i))) - Math.min(...top.map(i => edge.getZ(i)))).toBeGreaterThan(0.5);
  const shader = { uniforms: {}, vertexShader: "#include <common>\n#include <begin_vertex>" };
  const material = wall().props.children[1].props;
  material.onBeforeCompile(shader);
  material.onBeforeRender({ domElement: { height: 1080 } });
  expect(shader.uniforms).toMatchObject({ viewportHeight: { value: 1080 } });
  expect(shader.vertexShader).toContain("instanceMatrix[1]");
  expect(matrix[12]).toBe(-140);
  expect(matrix[13]).toBeCloseTo(0.325);
  expect(matrix[14]).toBe(105);
  expect(matrix[5]).toBeCloseTo(0.25);
  expect(matrix[10]).toBeCloseTo(0.54);
  expect(wall().props.children[1].props.color).toBe("#017344");
  expect(travel.type).toBe("lineSegments");
  expect(travel.props.children[0].props.drawRange).toEqual({ start: 2, count: 2 });
  expect(travel.props.children[1].props.transparent).toBe(true);
  rerender(new Set(["Wall"]));
  expect(wall().props.visible).toBe(false);
});

it("keeps the cut slider on its original range when the layer preview closes", async () => {
  const { rerender } = render(<Stage {...stage} />);
  await userEvent.click(screen.getByRole("button", { name: "Cut through" }));
  const slider = screen.getByRole("slider", { name: "How far" });
  expect(slider).toHaveAttribute("min", "2");
  expect(slider).toHaveAttribute("max", "98");
  fireEvent.change(slider, { target: { value: "26" } });
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers: [{ height: 0.2, paths: {}, moves: [] }] } })));
  rerender(<Stage {...stage} sliced={{ job: "slice", plate: [200, 210, 240] }} />);
  expect(await screen.findByRole("slider", { name: "Layer" })).toBeDisabled();
  expect(screen.queryByRole("slider", { name: "How far" })).toBeNull();
  rerender(<Stage {...stage} />);
  expect(screen.getByRole("slider", { name: "How far" }).closest(".cut-through .slide")).toHaveStyle({ "--at": "0.25" });
});

it.each(["unknown_slice", "slice_preview"])("reports only an expired job to the print panel (%s)", async code => {
  const onExpired = vi.fn();
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: false, error: { code, message: "Preview unavailable" } }, { status: 404 })));
  render(<Stage {...stage} sliced={{ job: "old", plate: [200, 200, 200], onExpired }} />);
  expect(await screen.findByText(/Preview unavailable/)).toBeVisible();
  expect(onExpired).toHaveBeenCalledTimes(code === "unknown_slice" ? 1 : 0);
});

it("loads the layers again when somebody asks for it, and not by itself", async () => {
  const layers = [0.2, 0.4].map((height) => ({ height, paths: {}, moves: [] }));
  const asked = vi.fn(async () => Response.json({ ok: false, error: { code: "slice_preview", message: "Preview unavailable" } }, { status: 409 }));
  vi.stubGlobal("fetch", asked);
  render(<Stage {...stage} sliced={{ job: "one", plate: [200, 200, 200] }} />);
  const again = await screen.findByRole("button", { name: "Try again" });
  expect(asked).toHaveBeenCalledOnce();
  asked.mockImplementation(async () => Response.json({ ok: true, data: { layers } }));
  fireEvent.click(again);
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("2");
  expect(asked).toHaveBeenCalledTimes(2);
});

it("restores the inspected layer when returning to a plate in the same batch", async () => {
  const layers = [0.2, 0.4, 0.6].map((height) => ({ height, paths: {}, moves: [] }));
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers } })));
  const plate = [256, 256, 256];
  const batch = { id: "batch", choose: vi.fn(), plates: [{ name: "Base", job: "id1", warnings: [] }, { name: "Lid", job: "id2", warnings: ["Check overhangs", "Check the bed"] }] };
  const show = (index: number) => <Stage {...stage} sliced={{ job: "id" + index, plate, batch: { ...batch, selected: index } }} />;
  const { rerender } = render(show(1));
  expect(screen.getByRole("button", { name: "Plate 1", pressed: true })).toBeVisible();
  expect(screen.getByAltText("Plate 2 preview")).toHaveAttribute("src", "/api/printing?thumbnail=id2");
  fireEvent.click(screen.getByRole("button", { name: "Plate 2 warnings" }));
  expect(screen.getByText("Check overhangs")).toBeVisible();
  expect(screen.getByText("Check the bed")).toBeVisible();
  expect(batch.choose).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Plate 2 warnings" }));
  fireEvent.change(await screen.findByRole("slider", { name: "Layer" }), { target: { value: "2" } });
  const layer = screen.getByRole("slider", { name: "Layer" });
  const timeline = layer.closest(".slice-timeline");
  expect(timeline).toContainElement(screen.getByText("Layer"));
  expect(timeline).not.toContainElement(screen.getByRole("button", { name: "Toolpaths" }));
  expect(screen.getByRole("group", { name: "Build plates" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Plate 2" }));
  expect(batch.choose).toHaveBeenCalledWith(2);
  rerender(show(2));
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("3");
  expect(screen.queryByRole("button", { name: "Review plate" })).toBeNull();
  expect(screen.getByRole("button", { name: "Plate 2", pressed: true })).toHaveAccessibleDescription(/Lid/);
  // Visiting Adjust and reopening Layers should preserve the other plates too.
  rerender(<Stage {...stage} />);
  rerender(show(2));
  rerender(show(1));
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("2");
});

it("scrubs source commands with the visible segments, including arcs, and holds the last labelled layer until the next arrives", async () => {
  const layers = [0.2, 0.4].map(height => ({ height, paths: {}, moves: [["Wall", 10]] }));
  const fetch = vi.fn(async (url: string) => Response.json({ ok: true, data: url.endsWith("layer=2")
    ? { layers: [layers[1]], commands: [[1, 21, "G1 X2"], [9, 23, "G2 X5 I1"], [10, 24, "G1 X8"]] }
    : url.endsWith("layer=1") ? { layers: [layers[0]], commands: [[10, 8, "G1 X1"]] } : { layers } }));
  vi.stubGlobal("fetch", fetch);
  render(<Stage {...stage} sliced={{ job: "tray", plate: [256, 256, 256] }} />);
  await userEvent.click(await screen.findByRole("button", { name: "G-code" }));
  const panel = await screen.findByRole("region", { name: "G-code" });
  expect(screen.getByRole("toolbar", { name: "Sliced preview" })).not.toContainElement(panel);
  const line = await within(panel).findByText("G1 X8");
  expect(line.closest("li")).toHaveAttribute("aria-current", "step");
  const path = screen.getByRole("slider", { name: "Move in layer 2" });
  expect(path).toHaveAttribute("max", "3");
  expect(path).toHaveValue("3");
  fireEvent.pointerDown(path, { pointerId: 1 });
  fireEvent.change(path, { target: { value: "2" } });
  expect(screen.getByText("G2 X5 I1").closest("li")).toHaveAttribute("aria-current", "step");
  fireEvent.pointerUp(path, { pointerId: 1 });
  expect(screen.getByText("G2 X5 I1").closest("li")).toHaveAttribute("aria-current", "step");
  fireEvent.click(within(panel).getByRole("button", { name: "Previous command" }));
  expect(screen.getByText("G1 X2").closest("li")).toHaveAttribute("aria-current", "step");
  expect(path).toHaveValue("1");
  fireEvent.click(within(panel).getByRole("button", { name: "Next command" }));
  expect(path).toHaveValue("2");
  expect(screen.getByText("G2 X5 I1").closest("li")).toHaveAttribute("aria-current", "step");
  fireEvent.change(path, { target: { value: "0" } });
  expect(screen.getByText("G1 X2").closest("li")).not.toHaveAttribute("aria-current");
  fireEvent.change(screen.getByRole("slider", { name: "Layer" }), { target: { value: "1" } });
  expect(screen.getByText("G1 X2")).toBeVisible();
  expect(screen.getByText("Layer 2")).toBeVisible();
  expect(screen.getByRole("list", { name: "G-code moves" })).toHaveAttribute("aria-busy", "true");
  expect(within(panel).getByRole("button", { name: "Next command" })).toBeDisabled();
  expect(await screen.findByText("G1 X1")).toBeVisible();
  expect(screen.queryByText("G1 X2")).toBeNull();
  expect(screen.getByRole("slider", { name: "Move in layer 1" })).toHaveValue("1");
  expect(fetch).toHaveBeenCalledTimes(3);
  fireEvent.click(within(panel).getByRole("button", { name: "Close G-code" }));
  expect(screen.queryByRole("region", { name: "G-code" })).toBeNull();
});

it("keeps the same command window during a layer seek and small path changes", () => {
  const commands: Command[] = Array.from({ length: 140 }, (_, i) => [i + 1, i + 1, "G1 X" + i]);
  const panel = (segment: number, pending = false) => <GcodePanel layer={1} commands={commands}
    segment={segment} error={undefined} move={vi.fn()} close={vi.fn()} pending={pending} />;
  const { rerender } = render(panel(97));
  const page = () => screen.getAllByRole("listitem").map(row => row.textContent);
  const original = page();
  rerender(panel(96));
  expect(page()).toEqual(original);
  rerender(panel(0, true));
  expect(page()).toEqual(original);
  expect(screen.queryByRole("listitem", { current: "step" })).toBeNull();
  rerender(panel(140));
  rerender(panel(0, true));
  expect(screen.getByRole("slider", { name: "Move in layer 1" })).toHaveValue("140");
});

it("keeps the overview buffers stable while filling in a skipped layer", async () => {
  const layers = [0.2, 0.4, 0.6].map(height => ({ height, paths: {}, moves: [] }));
  const full = { height: 0.2, paths: { Wall: [0, 0, 0.2, 1, 1, 0.2] }, moves: [["Wall", 1]] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => Response.json({ ok: true, data: url.endsWith("layer=1")
    ? { layers: [full] } : { layers, stride: 2 } })));
  const { result } = renderHook(() => useSliceInspection("large", "#00aa00"));
  await waitFor(() => expect(result.current.view).toBeDefined());
  const overview = result.current.view!.layers;
  act(() => result.current.update({ layer: 1 }));
  await waitFor(() => expect(result.current.current).toEqual(full));
  expect(result.current.view!.layers).toBe(overview);
  expect(result.current.visible.get("Wall")).toBe(1);
  act(() => result.current.update({ layer: 2 }));
  expect(result.current.current).toEqual(layers[1]);
  expect(result.current.view!.layers).toBe(overview);
});

it("keeps the timeline and plate choices visible on a phone until the inspection tools are requested", async () => {
  const layers = [0.2, 0.4].map(height => ({ height, paths: {}, moves: [] }));
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers } })));
  const batch = { id: "batch", choose: vi.fn(), plates: [{ name: "Base", warnings: [] }, { name: "Lid", warnings: [], job: "lid" }], selected: 2 };
  render(<Stage {...stage} room={{ ...stage.room, held: "below" }} sliced={{ job: "lid", plate: [256, 256, 256], batch }} />);
  const layer = await screen.findByRole("slider", { name: "Layer" });
  expect(screen.getByText("Plate 2")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Toolpaths" })).toBeNull();
  const tools = screen.getByRole("button", { name: "Layer tools" });

  expect(screen.getByRole("button", { name: "Plate 1" })).toHaveAccessibleDescription(/Slice/);
  expect(screen.getByText("Not sliced")).toBeVisible();
  expect(screen.queryByAltText("Plate 1 preview")).toBeNull();
  fireEvent.error(screen.getByAltText("Plate 2 preview"));
  expect(screen.getByText("No preview")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Plate 1" }));
  expect(batch.choose).toHaveBeenCalledWith(1);
  await userEvent.click(tools);
  await userEvent.click(screen.getByRole("button", { name: "G-code" }));
  expect(tools).toHaveAttribute("aria-expanded", "false");
  expect(screen.getByRole("region", { name: "G-code" })).toBeVisible();
  expect(layer).toBeVisible();
});

it("keeps the arranged model on the bed until the sliced paths are available", async () => {
  let finish!: (reply: Response) => void;
  vi.stubGlobal("fetch", () => new Promise<Response>(resolve => { finish = resolve; }));
  const arranged = { size: [256, 256, 256] as [number, number, number], count: 1, selected: 1, locked: true, slicing: 1,
    choose: vi.fn(), placements: [{ name: "Block", center: [100, 120, 7] as [number, number, number], plate: 1, axes: [] }] };
  const { rerender } = render(<Stage {...stage} overview={arranged} />);
  const sliced = { job: "slow", plate: arranged.size, arranged };
  rerender(<Stage {...stage} sliced={sliced} />);
  expect(screen.getByLabelText("Arranged model")).toHaveTextContent("Scanning");
  expect(screen.getByRole("progressbar", { name: "Loading layers" })).toBeVisible();
  expect(screen.queryByRole("toolbar", { name: "Build plates" })).toBeNull();
  await act(async () => finish(Response.json({ ok: true, data: { layers: [
    { height: 14, paths: { Wall: [0, 0, 14, 1, 1, 14] }, moves: [["Wall", 1]] },
  ] } })));
  expect(screen.queryByLabelText("Arranged model")).toBeNull();
  expect(screen.getByLabelText("Build plate preview")).toBeVisible();
});

it("tracks each live scrub position with real numbered moves before detail arrives", async () => {
  const layers = [1, 2, 3].map(height => ({ height, paths: {}, moves: [] }));
  const endings = layers.map(({ height }) => ({ count: 80, moves: [[80, height * 100, "G1 X" + height]] }));
  const fetch = vi.fn(async (url: string) => Response.json({ ok: true, data: url.includes("layer=")
    ? { layers: [{ height: 2, paths: {}, moves: [["Travel", 80]] }], commands: [[1, 102, "G1 Y2"], ...endings[1]!.moves] } : { layers, endings, stride: 3 } }));
  vi.stubGlobal("fetch", fetch);
  render(<Stage {...stage} sliced={{ job: "live", plate: [256, 256, 256] }} />);
  fireEvent.click(await screen.findByRole("button", { name: "G-code" }));
  const panel = within(screen.getByRole("region", { name: "G-code" }));
  const scrub = screen.getByRole("slider", { name: "Layer" });
  const tip = panel.getByRole("listitem", { current: "step" });
  for (const n of [3, 1, 2, 1, 3, 2]) {
    fireEvent.change(scrub, { target: { value: String(n) } });
    expect(panel.getByText("Layer " + n)).toBeVisible();
    const current = panel.getByRole("listitem", { current: "step" });
    expect(current).toBe(tip);
    expect(current).toHaveTextContent(String(n * 100));
    expect(current).toHaveTextContent("G1 X" + n);
    expect(panel.getByRole("slider")).toBeDisabled();
    expect(panel.getByRole("slider")).toHaveValue("80");
  }
  expect(fetch).toHaveBeenCalledOnce();
  expect(await panel.findByText("G1 Y2")).toBeVisible();
  expect(panel.getByRole("slider")).toBeEnabled();
  expect(panel.getByRole("listitem", { current: "step" })).toBe(tip);
  expect(tip).toHaveTextContent("G1 X2");
});

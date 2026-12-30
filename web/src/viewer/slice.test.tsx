import { act, fireEvent, render, renderHook, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { BuiltRevision } from "../api/types";
import { SlicePaths } from "../printing/SlicePaths";
import { Stage } from "./Stage";
import type { ViewProps } from "./View";

vi.mock("./View", () => ({
  View: ({ plate, sliced }: ViewProps) =>
    sliced ? <output aria-label="Build plate preview">{plate?.join(" × ")}</output> : null,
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
  const close = vi.fn();
  render(<Stage {...stage} sliced={{ job: "tray-sliced", plate: [320, 300, 340] }} onCloseSlice={close} />);
  const toolbar = await screen.findByRole("toolbar", { name: "Sliced preview" });
  const slider = await within(toolbar).findByRole("slider", { name: "Layer" });
  expect(slider).toHaveValue("2");
  const paths = within(toolbar).getByRole("button", { name: "Toolpaths" });
  await userEvent.click(paths);
  const wall = screen.getByText("Outer wall").querySelector(".slice-swatch");
  expect(wall).toHaveStyle({ backgroundColor: "#dedede" });
  const byFeature = screen.getByRole("checkbox", { name: "Colour by feature" });
  expect(byFeature.closest("label")).toHaveClass("switch");
  expect(screen.getByRole("checkbox", { name: "Show only this layer" }).closest("label")).toHaveClass("switch");
  await userEvent.click(byFeature);
  expect(wall).toHaveStyle({ backgroundColor: "#f29a45" });
  await userEvent.click(byFeature);
  expect(wall).toHaveStyle({ backgroundColor: "#dedede" });
  await userEvent.click(paths);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByRole("status", { name: "Build plate preview" })).toHaveTextContent("320 × 300 × 340");
  await userEvent.click(within(toolbar).getByRole("button", { name: "Back to design" }));
  expect(close).toHaveBeenCalledOnce();
  expect(screen.queryByRole("button", { name: "Show printer" })).toBeNull();
});

it("moves the layer and path sliders along the same track as Adjust", async () => {
  const layers = [0.2, 0.4, 0.6].map((height) => ({ height, paths: {}, moves: [] }));
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers } })));
  render(<Stage {...stage} sliced={{ job: "tray", plate: [320, 300, 340] }} />);
  const layer = await screen.findByRole("slider", { name: "Layer" });
  expect(layer.closest(".slide")).toHaveStyle({ "--at": "1" });
  fireEvent.change(layer, { target: { value: "2" } });
  expect(layer.closest(".slide")).toHaveStyle({ "--at": "0.5" });
  expect(layer).toHaveAttribute("aria-valuetext", "2 of 3, 0.4 millimetres");
  await userEvent.click(screen.getByRole("button", { name: "Toolpaths" }));
  const path = screen.getByRole("slider", { name: "Path through this layer" });
  fireEvent.change(path, { target: { value: "25" } });
  expect(path.closest(".slide")).toHaveStyle({ "--at": "0.25" });
  fireEvent.change(layer, { target: { value: "1" } });
  expect(layer.closest(".slide")).toHaveStyle({ "--at": "0" });
  expect(path).toHaveValue("100");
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
  expect(screen.getByText(/every 2 layers/i)).toBeVisible();
  fireEvent.change(layer, { target: { value: "1" } });
  await userEvent.click(screen.getByRole("button", { name: "Toolpaths" }));
  expect(await screen.findByText("Perimeter")).toBeVisible();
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

it("centres toolpaths on a rectangular plate and clips the selected layer by segment count", () => {
  const layers = [1, 2].map((height) => ({
    height, paths: { Wall: [0, 0, height, 20, 40, height, 20, 40, height, 300, 210, height] }, moves: [],
  }));
  const { result, rerender } = renderHook((hidden: Set<string>) => SlicePaths({
    filament: undefined, layers, roles: ["Wall"], hidden, first: 2, last: 2,
    current: new Map([["Wall", 1]]), plate: [300, 210, 320],
  }), { initialProps: new Set<string>() });
  const line = () => result.current.props.children[0];
  const geometry = line().props.children[0];
  expect(line().props.visible).toBe(true);
  expect(geometry.props.drawRange).toEqual({ start: 4, count: 2 });
  expect(Array.from(geometry.props.children.props.args[0]).slice(12)).toEqual([
    -150, 2, 105, -130, 2, 65, -130, 2, 65, 150, 2, -105,
  ]);
  rerender(new Set(["Wall"]));
  expect(line().props.visible).toBe(false);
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

it("restores the inspected layer when returning to a plate in the same batch", async () => {
  const layers = [0.2, 0.4, 0.6].map((height) => ({ height, paths: {}, moves: [] }));
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true, data: { layers } })));
  const plate = [256, 256, 256];
  const batch = { id: "batch", choose: vi.fn(), plates: [{ name: "Base", warning: false }, { name: "Lid", warning: true }] };
  const show = (index: number) => <Stage {...stage} sliced={{ job: "id" + index, plate, batch: { ...batch, selected: index } }} />;
  const { rerender } = render(show(1));
  fireEvent.change(await screen.findByRole("slider", { name: "Layer" }), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Plate 2" }));
  expect(batch.choose).toHaveBeenCalledWith(2);
  rerender(show(2));
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("3");
  expect(screen.getByRole("button", { name: "Plate 2", pressed: true })).toHaveAccessibleDescription(/Lid/);
  // Visiting Adjust and reopening Layers should preserve the other plates too.
  rerender(<Stage {...stage} />);
  rerender(show(2));
  rerender(show(1));
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("2");
});

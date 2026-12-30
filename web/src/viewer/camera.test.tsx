import { OrbitControls as ViewerOrbit } from "@react-three/drei";
import { Children, isValidElement, type ReactNode } from "react";
import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { BoxGeometry, PerspectiveCamera, Vector3 } from "three";
import { OrbitControls } from "three-stdlib";
import type { BuiltRevision, Version } from "../api/types";
import { Stage } from "./Stage";
import { forget, useChanges, useSeen, useSizes } from "../live/live";
import { api } from "../api/client";

const renderer = vi.hoisted(() => {
  const size = { width: 1000, height: 750 };
  const frame: (state: unknown, delta: number) => void = () => undefined;
  return { state: { size, camera: null as PerspectiveCamera | null, controls: null as OrbitControls | null, invalidate: vi.fn() }, frame };
});

// Use the view's camera and controls without asking jsdom to draw the scene in WebGL.
vi.mock("@react-three/fiber", async (load) => ({
  ...await load<typeof import("@react-three/fiber")>(),
  Canvas: ({ children }: { children: ReactNode }) => Children.toArray(children).filter((child) =>
    isValidElement(child) && (child.type === ViewerOrbit || (typeof child.type === "function" && ["Camera", "Turned"].includes(child.type.name))),
  ),
  useThree: (select?: (state: typeof renderer.state) => unknown) => select ? select(renderer.state) : renderer.state,
  useStore: () => ({ getState: () => renderer.state, subscribe: () => () => {} }),
  useFrame: (frame: typeof renderer.frame) => { renderer.frame = frame; },
}));

vi.mock("@react-three/drei", async (load) => ({
  ...await load<typeof import("@react-three/drei")>(),
  OrbitControls: ({ maxPolarAngle }: { maxPolarAngle?: number }) => {
    if (renderer.state.controls) renderer.state.controls.maxPolarAngle = maxPolarAngle ?? Math.PI;
    return null;
  },
}));

function built(revision: number, size: [number, number, number]): BuiltRevision {
  const box = new BoxGeometry(...size);
  return {
    kind: "box", revision: `box/${revision}`,
    mesh: { vertices: Array.from(box.getAttribute("position").array), indices: Array.from(box.getIndex()!.array) },
  };
}

const stage = {
  colour: { hexes: ["#dedede"], finish: "" as const }, room: { left: 0, right: 0, top: 0, bottom: 0 },
  dimmed: false, area: null, facings: {}, rests: false, forSteps: { title: "Box", filament: () => undefined, onAsk: vi.fn() },
};

beforeEach(() => vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} }));
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); forget(); });

function setup() {
  const camera = new PerspectiveCamera(30, renderer.state.size.width / renderer.state.size.height, 1, 6000);
  camera.position.set(150, 150, 240);
  const orbit = new OrbitControls(camera);
  renderer.state.camera = camera;
  renderer.state.controls = orbit;
  const settle = () => act(() => { for (let at = 0; at < 12; at++) renderer.frame(null, 0.05); });
  const zoom = (amount = 0.6) => act(() => {
    orbit.dispatchEvent({ type: "start", target: orbit });
    camera.position.lerp(orbit.target, amount);
    orbit.update();
    orbit.dispatchEvent({ type: "end", target: orbit });
  });
  const distance = () => camera.position.distanceTo(orbit.target);
  return { camera, orbit, settle, zoom, distance };
}

function blocks(count: number) {
  const shown = built(1, [40, 40, 20]);
  shown.mesh.parts = Array.from({ length: count }, (_, i) => ({
    name: `Block ${i + 1}`, triangles: 12 / count, size_mm: [10, 10, 10], lies_on: "", opens: null,
  }));
  return shown;
}

it("lists the finished edit's parts before Save and restores saved assembly tools on Reset", () => {
  setup();
  const request = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 404 }));
  const saved = blocks(2);
  const { rerender } = render(<Stage {...stage} built={saved} version={1} seen={blocks(3)} />);
  const third = screen.getByRole("button", { name: "Show Block 3" });
  fireEvent.click(third);
  expect(third).toHaveAttribute("aria-pressed", "false");
  expect(screen.queryByText("Put it together")).not.toBeInTheDocument();
  expect(request).not.toHaveBeenCalled();
  rerender(<Stage {...stage} built={saved} version={1} seen={saved} />);
  expect(screen.queryByRole("button", { name: "Show Block 3" })).not.toBeInTheDocument();
  expect(screen.getByText("Put it together")).toBeInTheDocument();
});

it("follows a preview's parts without making it measurable or losing the saved view during a reversal", async () => {
  setup();
  const old = blocks(3);
  const version: Version = { design: "blocks", number: 1, why: "", made_at: "", ours: true, code: "# blocks",
    sizes: { count: 3 }, schema: { count: { kind: "count", value: 3, min: 1, max: 3, step: 1, label: "Blocks" } },
    notes: [], mesh: old.mesh, size_mm: [40, 40, 20] };
  const saved = { ...old, revision: "blocks/1", of: version };
  const rough = { mesh: blocks(2).mesh, size_mm: [40, 40, 20] };
  let finish!: (value: typeof rough) => void;
  const fine = new Promise<typeof rough>((resolve) => { finish = resolve; });
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 404 }));
  vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
  vi.spyOn(api, "unsaved").mockResolvedValue({});
  vi.spyOn(api, "moving").mockImplementation(async (_id, _version, _sizes, finely) => finely ? fine : rough);
  const Live = () => <Stage {...stage} built={saved} version={1} seen={useSeen(saved)} />;
  const { result } = renderHook(() => ({ sizes: useSizes(version), seen: useSeen(saved), changes: useChanges(version) }));
  render(<Live />);
  const third = () => screen.queryByRole("button", { name: "Show Block 3" });
  fireEvent.click(third()!);
  await act(async () => result.current.sizes.move("count", 2));
  await waitFor(() => expect(third()).toBeNull());
  expect(screen.getByRole("button", { name: "Show Block 2" })).toBeVisible();
  expect(screen.queryByText("Put it together")).toBeNull();
  expect(result.current.seen).toBeNull();
  act(() => result.current.sizes.move("count", 3));
  expect(third()).toHaveAttribute("aria-pressed", "false");
  await act(async () => result.current.sizes.done("count", 2));
  expect(third()).toBeNull();
  expect(result.current.seen).toBeNull();
  const final = blocks(2).mesh;
  await act(async () => finish({ ...rough, mesh: final }));
  expect(result.current.seen?.mesh).toBe(final);
  expect(third()).toBeNull();
  await act(async () => result.current.changes.undo!());
  expect(third()).toBeVisible();
});

it("refits a larger saved mesh that arrives after Reset view", () => {
  const { orbit, settle, zoom, distance } = setup();
  const small = built(1, [40, 40, 20]);
  const large = built(2, [40, 40, 300]);
  const { rerender } = render(<Stage {...stage} built={small} version={1} seen={small} />);
  settle();
  const fitted = distance();
  zoom();
  fireEvent.click(screen.getByRole("button", { name: "Reset view" }));
  settle();

  rerender(<Stage {...stage} built={large} version={2} seen={large} />);
  settle();

  expect(orbit.target.y).toBeCloseTo(150);
  expect(distance()).toBeGreaterThan(fitted * 4);
});

it("keeps the selected view through a save until Reset view fits the new size", () => {
  const { camera, orbit, settle, zoom, distance } = setup();
  const small = built(1, [40, 40, 20]);
  const large = built(2, [300, 40, 20]);
  const { rerender } = render(<Stage {...stage} built={small} version={1} seen={small} />);
  settle();
  zoom(-0.6);
  const before = camera.position.clone();

  rerender(<Stage {...stage} built={large} version={2} seen={large} />);
  settle();
  expect(camera.position.distanceTo(before)).toBeCloseTo(0);

  fireEvent.click(screen.getByRole("button", { name: "Reset view" }));
  settle();
  expect(orbit.target).toEqual(new Vector3(0, 10, 0));
  expect(distance()).toBeGreaterThan(500);
});

it("holds the view while changing sizes and eases to the finished mesh after release", async () => {
  const { camera, orbit, settle, distance } = setup();
  const old = built(1, [40, 40, 20]);
  const next = built(1, [40, 40, 280]);
  const version: Version = { design: "motion-box", number: 1, why: "", made_at: "", ours: true, code: "# a box",
    sizes: { high: 20 }, schema: { high: { value: 20, min: 20, max: 280, step: 1, label: "Height" } },
    notes: [], mesh: old.mesh, size_mm: [40, 40, 20] };
  const solid = { ...old, kind: version.design, of: version };
  vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
  vi.spyOn(api, "unsaved").mockResolvedValue({});
  let answer!: (data: { mesh: BuiltRevision["mesh"]; size_mm: number[] }) => void;
  const fine = new Promise<{ mesh: BuiltRevision["mesh"]; size_mm: number[] }>((resolve) => { answer = resolve; });
  const moving = vi.spyOn(api, "moving").mockImplementation(async (_design, _number, _sizes, finely) => finely
    ? fine : { mesh: next.mesh, size_mm: [40, 40, 280] });

  render(<Stage {...stage} built={solid} version={1} seen={solid} />);
  const sliders = renderHook(() => useSizes(version));
  settle();
  const eye = camera.position.clone();
  const fitted = distance();

  act(() => sliders.result.current.move("high", 280));
  await waitFor(() => expect(moving).toHaveBeenCalled());
  settle();
  expect(camera.position.distanceTo(eye)).toBeCloseTo(0);

  act(() => sliders.result.current.done("high", 280));
  await waitFor(() => expect(moving).toHaveBeenCalledWith(version.design, 1, { high: 280 }, true, expect.any(AbortSignal), undefined));
  settle();
  expect(camera.position.distanceTo(eye)).toBeCloseTo(0);
  await act(async () => answer({ mesh: next.mesh, size_mm: [40, 40, 280] }));
  expect(camera.position.distanceTo(eye)).toBeCloseTo(0);
  settle();
  expect(orbit.target.y).toBeCloseTo(140);
  expect(distance()).toBeGreaterThan(fitted * 4);
});

it("resolves the bed, contact shadow and model as distinct depths after zooming out", () => {
  const { camera, orbit, settle } = setup();
  const model = built(1, [40, 40, 20]);
  const props = { ...stage, built: model, version: 1, seen: model };
  const { rerender } = render(<Stage {...props} plate={[256, 256, 256]} />);
  settle();
  expect(orbit.target.y).toBeCloseTo(10);
  for (const distance of [900, 1800, 2500]) {
    camera.position.copy(orbit.target).add(new Vector3(0, distance, 0));
    orbit.update();
    settle();
    camera.updateMatrixWorld();
    const depth = (height: number) => Math.round((1 + new Vector3(0, height, 0).project(camera).z) * 2 ** 23);
    expect(depth(0) - depth(0.025)).toBeGreaterThan(2);
    expect(depth(0.025) - depth(0.05)).toBeGreaterThan(2);
  }
  rerender(<Stage {...props} />);
  settle();
  expect(camera.near).toBe(1);
});

it("keeps the print visible above the plate and permits underside inspection in Adjust", () => {
  const { camera, orbit, settle } = setup();
  const model = built(1, [40, 40, 20]);
  const props = { ...stage, built: model, version: 1, seen: model };
  const { rerender } = render(<Stage {...props} plate={[256, 256, 256]} />);
  settle();
  const turnUnder = () => {
    camera.position.copy(orbit.target).add(new Vector3(0, -100, 100));
    orbit.update();
  };
  turnUnder();
  expect(camera.position.y).toBeGreaterThanOrEqual(orbit.target.y);
  rerender(<Stage {...props} />);
  settle();
  turnUnder();
  expect(camera.position.y).toBeLessThan(orbit.target.y);
});

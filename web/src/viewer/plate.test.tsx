import { OrbitControls as ViewerOrbit } from "@react-three/drei";
import { Children, isValidElement, type ReactNode } from "react";
import { act, render } from "@testing-library/react";
import { BoxGeometry, PerspectiveCamera, Vector3 } from "three";
import { OrbitControls } from "three-stdlib";
import type { BuiltRevision } from "../api/types";
import { Stage } from "./Stage";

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
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

function setup() {
  const camera = new PerspectiveCamera(30, renderer.state.size.width / renderer.state.size.height, 1, 6000);
  camera.position.set(150, 150, 240);
  const orbit = new OrbitControls(camera);
  renderer.state.camera = camera;
  renderer.state.controls = orbit;
  const settle = () => act(() => { for (let at = 0; at < 12; at++) renderer.frame(null, 0.05); });
  return { camera, orbit, settle };
}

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

it("places three beds in centred rows without moving their local origins or copying the assembly", async () => {
  const { displayedPart, plateGrid } = await import("./PlateGrid");
  const pose = { name: "Side", plate: 2, center: [93, 104, 5] as [number, number, number], axes: [0, 0, -1, 0, 1, 0, 1, 0, 0] };
  const overview = { size: [200, 180, 120] as [number, number, number], count: 3, placements: [pose], selected: 2, locked: false, choose: vi.fn() };
  const { positions, height } = plateGrid(overview);
  expect(height).toBe(10);
  expect(positions[1]!.x - positions[0]!.x).toBeGreaterThan(200);
  expect(positions[2]!.z - positions[0]!.z).toBeGreaterThan(180);
  expect(positions[2]!.x).toBe(0);
  const middle = new Vector3(18, 19, 100);
  const matrix = displayedPart(pose, overview.size, middle);
  expect(middle.clone().applyMatrix4(matrix).toArray()).toEqual([-7, 14, expect.closeTo(5.05)]);
  expect(middle.clone().addScalar(-5).applyMatrix4(matrix).z).toBeCloseTo(0.05);
});

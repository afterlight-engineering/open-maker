import { OrbitControls as ViewerOrbit } from "@react-three/drei";
import { Children, isValidElement, type ReactNode } from "react";
import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { applyProps } from "@react-three/fiber";
import { BoxGeometry, PerspectiveCamera, ShaderMaterial, Vector3 } from "three";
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

it("reuses the single-object mesh for each copy and preserves the slicer’s rotated centre", async () => {
  const { PlateGrid, plateGrid } = await import("./PlateGrid");
  const { partGeometry } = await import("./geometry");
  const pose = { name: "Box", plate: 1, center: [100, 90, 5] as [number, number, number], offset: [1, 2] as [number, number], axes: [0, -1, 0, 1, 0, 0, 0, 0, 1] };
  const overview = { size: [200, 180, 120] as [number, number, number], count: 1, placements: [pose, { ...pose, center: [135, 90, 5] as [number, number, number] }], selected: 1, locked: false, choose: vi.fn() };
  const geometry = partGeometry(built(1, [20, 20, 10]).mesh);
  const { result } = renderHook(() => PlateGrid({ grid: plateGrid(overview), overview, geometry, colour: stage.colour, dark: false, shape: () => null }));
  const items = result.current.props.children(null)[0].props.children[1].props.children;
  expect(items[0].props.children[0].props.geometry).toBe(geometry);
  expect(items[1].props.children[0].props.geometry).toBe(geometry);
  expect(items[0].key).not.toBe(items[1].key);
  expect(new Vector3().applyMatrix4(items[1].props.matrix).toArray()).toEqual([36, 2, expect.closeTo(5.05)]);
});

it("drags the grabbed copy across beds without orbiting or submitting partial moves", async () => {
  const { PlateGrid, plateGrid } = await import("./PlateGrid");
  const { partGeometry } = await import("./geometry");
  const { PlateEdge } = await import("./Plate");
  const { camera, orbit } = setup();
  camera.position.set(30, 360, 410);
  orbit.update();
  camera.updateMatrixWorld();
  const pose = { name: "Box", plate: 1, center: [100, 90, 5] as [number, number, number], size: [20,20,10] as [number,number,number], axes: [1,0,0,0,1,0,0,0,1] };
  const edit = { selection: [0], actOnSelection: vi.fn(), pick: vi.fn(), place: vi.fn(), index: 0, applyAction: vi.fn(), slide: vi.fn(), arrange: vi.fn(), remove: vi.fn(), reset: vi.fn(),
    empty: true, changed: true, loading: false, margin: 0 };
  const overview = { size: [200, 180, 120] as [number, number, number], count: 2, placements: [{ ...pose, center: [35, 30, 5] as [number, number, number] }, pose], selected: 1, locked: false, choose: vi.fn(), edit };
  const grid = plateGrid(overview);
  const geometry = partGeometry(built(1, [20, 20, 10]).mesh);
  const { result, unmount } = renderHook(() => PlateGrid({ grid, overview, geometry, colour: stage.colour, dark: false, shape: () => null }));
  const canvas = document.createElement("canvas");
  vi.spyOn(canvas, "getBoundingClientRect").mockReturnValue(new DOMRect(0,0,1000,750));
  canvas.setPointerCapture = vi.fn();
  canvas.hasPointerCapture = () => false;
  const at = (point: Vector3) => {
    const p = point.clone().project(camera);
    return { clientX: (1+p.x)*500, clientY: (1-p.y)*375, pointerId: 3, button: 0 };
  };
  const point = grid.positions[0]!.clone().add(new Vector3(6,10,4));
  const end = at(grid.positions[1]!.clone().add(new Vector3(-64,10,54)));
  const down = () => {
    const first = result.current.props.children(null)[0];
    const copy = first.props.children[1].props.children[1];
    act(() => copy.props.onPointerDown({ ...at(point), point, camera, nativeEvent: { target: canvas }, stopPropagation: vi.fn() }));
  };
  const copies = result.current.props.children(null)[0].props.children[1].props.children;
  expect(copies[0].props.children[0].props.selected).toBe(true);
  expect(copies[1].props.children[0].props.selected).toBe(false);
  for (const modifier of ["shiftKey", "ctrlKey", "metaKey"]) {
    copies[1].props.onClick({ [modifier]: true, nativeEvent: {}, delta: 0, stopPropagation: vi.fn() });
    expect(edit.pick).toHaveBeenLastCalledWith(1, undefined, true);
  }
  const rightClick = { clientX: 70, clientY: 80, nativeEvent: { preventDefault: vi.fn() }, stopPropagation: vi.fn() };
  result.current.props.children(null)[0].props.children[1].props.children[1].props.onContextMenu(rightClick);
  expect(edit.pick).toHaveBeenCalledWith(1, { x: 70, y: 80 });
  expect(rightClick.nativeEvent.preventDefault).toHaveBeenCalledOnce();
  // Plate selection and dragging never draw over the build surface.
  function outlines(nodes: ReactNode): unknown[] {
    return Children.toArray(nodes).flatMap((node) => {
      if (!isValidElement<{ children?: ReactNode; size?: number[] }>(node)) return [];
      return node.type === PlateEdge ? [node.props.size] : outlines(node.props.children);
    });
  }
  expect(outlines(result.current.props.children(null))).toEqual([]);
  // The grabbed point is just inside the bed. Its offset puts the requested
  // centre beyond the edge, so the object should settle flush with the corner.
  const corner = at(grid.positions[0]!.clone().add(new Vector3(-98, 10, 87)));
  down();
  fireEvent.pointerMove(window, corner);
  fireEvent.pointerUp(window, corner);
  expect(edit.place).toHaveBeenCalledWith(1, 10, 10, 1);
  edit.margin = 5;
  down();
  fireEvent.pointerUp(window, corner);
  expect(edit.place).toHaveBeenLastCalledWith(1, 15, 15, 1);
  down();
  fireEvent.pointerUp(window, at(new Vector3(500, 10, 300)));
  expect(edit.place).toHaveBeenCalledTimes(2);
  edit.place.mockClear();
  down();
  expect(orbit.enabled).toBe(false);
  fireEvent.pointerMove(window, end);
  expect(result.current.props.children("active", "muted")[1].props.children[0]).toBe("active");
  expect(edit.place).not.toHaveBeenCalled();
  expect(outlines(result.current.props.children(null))).toEqual([]);
  fireEvent.pointerUp(window, end);
  expect(orbit.enabled).toBe(true);
  expect(outlines(result.current.props.children(null))).toEqual([]);
  expect(edit.place).toHaveBeenCalledWith(2, expect.closeTo(30, 0), expect.closeTo(40, 0), 1);
  down();
  fireEvent.pointerMove(window, end);
  fireEvent.pointerCancel(window, end);
  expect(orbit.enabled).toBe(true);
  down();
  unmount();
  expect(orbit.enabled).toBe(true);
  expect(edit.place).toHaveBeenCalledTimes(1);
});

it("starts each sweep at the bed and limits motion after a stalled frame", async () => {
  const { PlateGrid, plateGrid } = await import("./PlateGrid");
  const { partGeometry } = await import("./geometry");
  const pose = { name: "Box", plate: 1, center: [100, 90, 5] as [number, number, number], axes: [1,0,0,0,1,0,0,0,1] };
  const overview = { size: [200, 180, 120] as [number, number, number], count: 1, placements: [pose], selected: 1, locked: true, slicing: 1, choose: vi.fn() };
  const geometry = partGeometry(built(1, [20, 20, 10]).mesh);
  const { result } = renderHook(() => PlateGrid({ grid: plateGrid(overview), overview, geometry, colour: stage.colour, dark: false, shape: () => null }));
  const light = result.current.props.children(null)[0].props.children[1].props.children[0].props.children[1];
  // Fiber shallow-copies uniforms into the material actually used by WebGL.
  const material = new ShaderMaterial();
  applyProps(material, { uniforms: light.props.children.props.uniforms });
  const y = () => material.uniforms.band!.value.x;
  expect(y()).toBe(0);
  renderer.frame(renderer.state, 5);
  expect(y()).toBeGreaterThan(0);
  expect(y()).toBeLessThan(0.1);
});

it("keeps only the active bed and its parts in colour, including during a batch slice", async () => {
  const { PlateGrid, plateGrid } = await import("./PlateGrid");
  const { partGeometry } = await import("./geometry");
  const colour = { hexes: ["#f4521e"], finish: "silk" as const };
  const placements = [1, 2].map(plate => ({ plate, name: "Box", center: [100, 90, 5] as [number, number, number], axes: [1,0,0,0,1,0,0,0,1] }));
  const overview = { size: [200, 180, 120] as [number, number, number], count: 2, placements, locked: false, choose: vi.fn() };
  const geometry = partGeometry(built(1, [20, 20, 10]).mesh);
  const { result, rerender } = renderHook(({ selected, slicing }: { selected: number; slicing?: number }) => PlateGrid({
    grid: plateGrid({ ...overview, selected }), overview: { ...overview, selected, ...(slicing && { slicing }) }, geometry, colour, dark: false, shape: () => null,
  }), { initialProps: { selected: 1 } as { selected: number; slicing?: number } });
  function check(active: number) {
    const beds = result.current.props.children("active", "muted");
    for (const index of [0, 1]) {
      const [surface, items] = beds[index].props.children;
      expect(surface).toBe(index === active ? "active" : "muted");
      const part = items.props.children[0].props.children[0].props;
      expect(part.geometry).toBe(geometry);
      if (index === active) expect(part.colour).toBe(colour);
      else expect(part.colour.hexes[0]).toMatch(/^#([a-f0-9]{2})\1\1$/i);
    }
  }
  check(0);
  result.current.props.children("active", "muted")[1].props.onClick({ stopPropagation: vi.fn(), delta: 0 });
  expect(overview.choose).toHaveBeenCalledWith(2);
  rerender({ selected: 2 });
  check(1);
  rerender({ selected: 2, slicing: 1 });
  check(0);
});


it("selects the part by its silhouette without changing the filament material", async () => {
  const { Shape } = await import("./View");
  const { partGeometry } = await import("./geometry");
  const geometry = partGeometry(built(1, [25, 20, 10]).mesh);
  const colour = { hexes: ["#ee2288"], finish: "glow" as const };
  const { result, rerender } = renderHook((selected: boolean) =>
    Shape({ selected, geometry, colour, surface: null, dimmed: false, dark: false, cut: null }), { initialProps: false });
  const children = () => Children.toArray(result.current.props.children[0].props.children);
  const material = () => ({ ...result.current.props.children[0].props.children[0].props });
  const original = material();
  expect(children()).toHaveLength(1);
  rerender(true);
  expect(material()).toEqual(original);
  expect(children()).toHaveLength(2);
  expect(children()[1]).toMatchObject({ props: { angle: 0 } });
});

it("leaves room for the height label while measuring on a phone", () => {
  const previous = renderer.state.size;
  renderer.state.size = { width: 390, height: 844 };
  try {
    const { camera, settle } = setup();
    const model = built(1, [64, 38, 17]);
    render(<Stage {...stage} room={{ ...stage.room, held: "below", top: 80, bottom: 240 }} built={model} version={1} seen={model} />);
    settle();
    fireEvent.click(screen.getByRole("button", { name: "Measure" }));
    settle();
    camera.updateMatrixWorld();
    // Height is marked one gap to the left and in front of the model.
    const gap = 64 * 0.1 + 3;
    const label = new Vector3(-32 - gap, 8.5, 19 + gap).project(camera);
    expect((1 + label.x) * renderer.state.size.width / 2).toBeGreaterThan(26);
  } finally {
    renderer.state.size = previous;
  }
});

import { act, renderHook } from "@testing-library/react";
import { api } from "../api/client";
import type { Mesh, Version } from "../api/types";
import { blender, partGeometry } from "../viewer/geometry";
import { follow, type Drawn } from "./follow";
import { forget, useMoving, useSeen, useSizes } from "./live";
import { useMovingGeometry } from "./useMovingGeometry";

// A hollow corrugated sleeve with a nonzero start angle, unlike a cylinder, a straight gear or a stack of shifted rings.
function sleeve(turn = 75, flutes = 6, offset = 0, curved = false, straightBore = false, taper = 0, levels = 24): Mesh {
  const vertices: number[] = [], indices: number[] = [];
  const around = 96;
  const quad = (a: number, b: number, c: number, d: number) => indices.push(a, b, c, a, c, d);
  for (let row = 0; row <= levels; row++) {
    const t = row / levels;
    for (let i = 0; i < around; i++) {
      const angle = i * 2 * Math.PI / around;
      const phase = (curved ? t * t : t) * turn * Math.PI / 180;
      const rise = 1.5 * Math.cos(flutes * (angle - phase) + 0.37);
      const mean = 25 - taper * t;
      for (const radius of [mean + rise, straightBore ? mean - 3 : mean - 3 + rise]) vertices.push(offset + radius * Math.cos(angle), radius * Math.sin(angle), t * 90);
      const a = 2 * (row * around + i), b = 2 * (row * around + (i + 1) % around), up = 2 * around;
      if (row < levels) {
        quad(a, b, b + up, a + up);
        quad(b + 1, a + 1, a + 1 + up, b + 1 + up);
      }
      if (row === 0) quad(b, a, a + 1, b + 1);
      if (row === levels) quad(a, b, b + 1, a + 1);
    }
  }
  return { vertices, indices };
}

const schema = {
  tall: { label: "Height", value: 90, min: 70, max: 150, step: 5 },
  mid: { label: "Body scale (mm)", value: 54, min: 45, max: 66, step: 1 },
  turn: { label: "Twist (degrees)", value: 75, min: 15, max: 110, step: 5 },
};
const sizes = { tall: 90, mid: 54, turn: 75 };
const base = { mesh: sleeve(), sizes, size_mm: [53, 53, 90] };
const move = (one: Drawn, more = { turn: 45 }) => follow([one], schema, { ...one.sizes, ...more });

it("recognises a helix and follows just the twist or the body scale until the drawing arrives", () => {
  const next = { ...sizes, turn: 45 };
  expect(move(base).axial?.kind).toBe("twist");
  const plainBore = { ...base, mesh: sleeve(75, 6, 0, false, true) };
  expect(follow([plainBore], schema, { ...sizes, mid: 60 })).toMatchObject({ axial: { kind: "scale" }, stretch: [60 / 54, 60 / 54, 1] });
  const typed = { ...schema, turn: { ...schema.turn, kind: "angle" as const } };
  expect(follow([base], typed, next).axial?.kind).toBe("twist");
  const real = { ...base, sizes: next, mesh: sleeve(45) };
  for (const rough of [true, false]) {
    const seen = follow([base, { ...real, rough }], typed, next);
    expect(seen.axial).toBeUndefined();
    expect("mesh" in seen && seen.mesh).toBe(real.mesh);
  }
});

it("requires a centred uniform winding, the right height and units, and one change on a single solid", () => {
  for (const mesh of [sleeve(0), sleeve(-75), sleeve(75, 0), sleeve(75, 6, 1), sleeve(75, 6, 0, true), { ...base.mesh, parts: [{}] as Mesh["parts"] }]) {
    expect(move({ ...base, mesh }).axial).toBeUndefined();
  }
  expect(move({ ...base, sizes: { ...sizes, tall: 110 } }).axial).toBeUndefined();
  expect(follow([base], { ...schema, turn: { ...schema.turn, kind: "length" } }, { ...sizes, turn: 45 }).axial).toBeUndefined();
  expect(follow([base], schema, { ...sizes, turn: 45, mid: 60 }).axial).toBeUndefined();
  expect(move(base, { turn: 120 }).axial).toBeUndefined();
  const large = { ...base, mesh: { ...base.mesh, indices: new Array<number>(900_003) } };
  expect(follow([large], schema, { ...sizes, mid: 60 }).axial).toBeUndefined();
  expect(follow([base], schema, { ...sizes, tall: 100, mid: 60 }).axial).toBeUndefined();
  expect(follow([base], { ...schema, mid: { ...schema.mid, kind: "count" } }, { ...sizes, mid: 60 }).axial).toBeUndefined();
});

it("follows the measured taper while keeping rib depth and wall thickness independent of width", () => {
  const source = sleeve(75, 6, 0, false, false, 8);
  const out = new Float32Array(source.vertices.length);
  const withDepth = { ...schema, depth: { label: "Flute depth", value: 3, min: 1, max: 5, step: 0.5 } };
  const from = { ...sizes, depth: 3 };
  for (const factor of [1, 1.5]) {
    const mesh = { ...source, vertices: source.vertices.map((value) => value * factor) };
    const drawn = { ...base, sizes: from, mesh, percent: factor * 100 };
    for (const [mid, depth] of [[45, 3], [66, 3], [54, 5], [54, 2], [45, 3]] as const) {
      const next = follow([drawn], withDepth, { ...from, mid, depth }, {}, drawn.percent);
      expect(next.stretch).toEqual([1, 1, 1]);
      if (!next.axial || !("move" in next.axial)) throw new Error("No profile estimate");
      next.axial.move(out);
      let error = 0, wall = 0;
      for (let i = 0; i < out.length; i += 6) {
        const r = Math.hypot(out[i]!, out[i + 1]!) / factor;
        const inside = Math.hypot(out[i + 3]!, out[i + 4]!) / factor;
        const mean = 25 - 8 * source.vertices[i + 2]! / 90;
        const rise = Math.hypot(source.vertices[i]!, source.vertices[i + 1]!) - mean;
        const wanted = mean * (mid - depth) / (from.mid - from.depth) + rise * depth / from.depth;
        error = Math.max(error, Math.abs(r - wanted));
        wall = Math.max(wall, Math.abs(r - inside - 3));
      }
      expect(error).toBeLessThan(0.1);
      expect(wall).toBeLessThan(0.001);
    }
  }
});

it("only deepens matched inner and outer ribs with the measured depth, preserving the radial wall", () => {
  const flute = { label: "Rib depth", value: 3, min: 1, max: 5, step: 0.5 };
  const depth = (mesh: Mesh, label = flute.label, d = 3) =>
    follow([{ ...base, mesh, sizes: { ...sizes, d } }], { ...schema, d: { ...flute, label } }, { ...sizes, d: 5 }).axial;
  expect(depth(sleeve(75, 6, 0, false, true))).toBeUndefined();
  expect(depth(base.mesh, "Depth")).toBeUndefined();
  expect(depth(base.mesh, "Rib depth", 1)).toBeUndefined();
  const axial = depth(base.mesh);
  if (axial?.kind !== "depth") throw new Error("No estimate");
  const out = new Float32Array(base.mesh.vertices.length);
  axial.move(out);
  const radii: number[] = [];
  for (let i = 12 * 96 * 6; i < 13 * 96 * 6; i += 6) {
    const outer = Math.hypot(out[i]!, out[i + 1]!);
    radii.push(outer);
    expect(outer - Math.hypot(out[i + 3]!, out[i + 4]!)).toBeCloseTo(3, 4);
    expect(out[i + 2]).toBe(45);
  }
  expect(Math.max(...radii) - Math.min(...radii)).toBeCloseTo(5, 0);
  expect(Math.max(...radii)).toBeCloseTo(26.5, 1);
});

it("turns vertices at their own height, including normals and edges, without accumulating a turn or altering the real mesh", () => {
  const scratch = blender(), original = partGeometry(base.mesh);
  const before = original.surface.getAttribute("position").array.slice();
  const at = (turn: number) => {
    const axial = move(base, { turn }).axial;
    if (axial?.kind !== "twist") throw new Error("No estimate");
    return scratch.estimate(base.mesh, axial.move);
  };
  const first = at(45);
  const points = first.surface.getAttribute("position");
  expect(points).toBe(first.edges.getAttribute("position"));
  const copy = points.array.slice();
  for (const i of [0, 150, 4100, 9500, points.count - 1]) {
    const [x, y, z] = [before[3 * i]!, before[3 * i + 1]!, before[3 * i + 2]!];
    const angle = -Math.PI / 6 * z / 90;
    expect(points.getX(i)).toBeCloseTo(x * Math.cos(angle) - y * Math.sin(angle), 4);
    expect(points.getY(i)).toBeCloseTo(x * Math.sin(angle) + y * Math.cos(angle), 4);
    expect(points.getZ(i)).toBe(z);
  }
  expect(at(95).surface).toBe(first.surface);
  expect(points.array.some((x, i) => x !== copy[i])).toBe(true);
  expect(at(45).surface.getAttribute("position").array.every((x, i) => x === copy[i])).toBe(true);
  expect(original.surface.getAttribute("position").array.every((x, i) => x === before[i])).toBe(true);
  scratch.clear();
  expect(at(45).surface).not.toBe(first.surface);
});

it("shows the estimate while dragging and only offers a real final drawing for pointing or inspection", async () => {
  const version: Version = { ...base, design: "sleeve", number: 1, why: "", made_at: "", notes: [], schema, code: "", ours: true };
  const built = { of: version, kind: "sleeve", revision: "1", mesh: version.mesh };
  const real = sleeve(45);
  vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
  vi.spyOn(api, "unsaved").mockResolvedValue({});
  vi.spyOn(api, "moving").mockImplementation((_id, _n, _sizes, fine) => fine ? Promise.resolve({ mesh: real, size_mm: [53, 53, 90] }) : new Promise(() => undefined));
  try {
    const { result, unmount } = renderHook(() => ({ ...useSizes(version), view: useMovingGeometry(built), shown: useMoving(version), seen: useSeen(built) }));
    act(() => { result.current.move("turn", 45); });
    expect(result.current.shown?.stand.axial?.kind).toBe("twist");
    expect(result.current.view.geometry?.surface).not.toBe(result.current.view.own?.surface);
    expect(result.current.seen).toBeNull();
    await act(async () => { result.current.done("turn", 45); });
    expect(result.current.shown?.settled).toBe(true);
    expect(result.current.seen?.mesh).toBe(real);
    expect(result.current.view.geometry?.mesh).toBe(real);
    unmount();
  } finally {
    vi.restoreAllMocks();
    forget();
  }
});

it("keeps successive height, twist, rib and width edits moving from one measured profile", () => {
  const from = { ...sizes, d: 3 };
  const controls = { ...schema, d: { label: "Rib depth", value: 3, min: 2, max: 5, step: 0.5 } };
  const design = { ...base, sizes: from };
  const target = { turn: 45, tall: 100, mid: 60, d: 4 };
  // The untouched width and depth also need to be recognised at their
  // defaults, or the second and third gestures stay frozen until the fourth.
  for (const d of [3, 4]) {
    const current = follow([design], controls, { ...from, tall: 100, turn: 45, d });
    expect(current.axial).toBeDefined();
    expect(current.stretch).toEqual([1, 1, 100 / 90]);
  }
  const view = follow([design], controls, target);
  expect(view.stretch).toEqual([1, 1, 100 / 90]);
  expect(view.size_mm[2]).toBe(100);
  const out = new Float32Array(base.mesh.vertices.length);
  if (!view.axial || !("move" in view.axial)) throw new Error("missing combined estimate");
  view.axial.move(out);
  const end = out.length - 96 * 6;
  const x = base.mesh.vertices[end]!, y = base.mesh.vertices[end + 1]!;
  expect(Math.atan2(out[end + 1]!, out[end]!)).toBeCloseTo(Math.atan2(y, x) - Math.PI / 6, 4);
  expect(Math.hypot(out[end]!, out[end + 1]!)).toBeGreaterThan(Math.hypot(x, y));
  expect(follow([design], controls, { ...target, d: 9 }).axial).toBeUndefined();
});

it("keeps only the dense, plain held preview indexed, with a full fallback for inspection", async () => {
  const mesh = sleeve(75, 6, 0, false, false, 0, 270);
  const version: Version = { ...base, mesh, design: "dense", number: 1, why: "", made_at: "", notes: [], schema, code: "", ours: true };
  const built = { of: version, kind: "dense", revision: "1", mesh };
  vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
  vi.spyOn(api, "unsaved").mockResolvedValue({});
  vi.spyOn(api, "moving").mockResolvedValue({ mesh, size_mm: [53, 53, 90] });
  const { result, rerender, unmount } = renderHook((plain: boolean) => ({ ...useSizes(version), view: useMovingGeometry(built, plain) }), { initialProps: true });
  try {
    act(() => { result.current.move("turn", 45); });
    const held = result.current.view.geometry!;
    expect(held.surface.index?.count).toBe(mesh.indices.length);
    expect(held.surface.getAttribute("position").count).toBe(mesh.vertices.length / 3);
    rerender(false);
    expect(result.current.view.geometry!.surface.index).toBeNull();
    expect(result.current.view.geometry!.box).toEqual(held.box);
    rerender(true);
    await act(async () => { result.current.done("turn", 45); });
    expect(result.current.view.geometry!.surface.index).toBeNull();
  } finally {
    unmount();
    vi.restoreAllMocks();
    forget();
  }
});

it("uses the closest already drawn profile for height after Undo instead of bending the previous edit again", () => {
  const controls = { ...schema, d: { label: "Rib depth", value: 3, min: 2, max: 5, step: 0.5 } };
  const drawing = { ...base, sizes: { ...sizes, d: 3 } };
  const previous = { ...drawing, mesh: sleeve(60), sizes: { ...drawing.sizes, turn: 60 } };
  const wanted = { ...drawing.sizes, tall: 110 };
  const next = follow([previous, drawing], controls, wanted);
  expect(next.axial).toBeUndefined();
  expect("mesh" in next && next.mesh).toBe(drawing.mesh);
  expect(next.stretch).toEqual([1, 1, 110 / 90]);
});

it("keeps the reduced sleeve between pointer up and the fresh result, then restores the full surface", async () => {
  const mesh = sleeve(75, 6, 0, false, false, 0, 270);
  const version: Version = { ...base, mesh, design: "pending", number: 1, why: "", made_at: "", notes: [], schema, code: "", ours: true };
  const built = { of: version, kind: "pending", revision: "1", mesh };
  let finish!: (value: { mesh: Mesh; size_mm: number[] }) => void;
  vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
  vi.spyOn(api, "unsaved").mockResolvedValue({});
  vi.spyOn(api, "moving").mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
  const { result, unmount } = renderHook(() => ({ ...useSizes(version), view: useMovingGeometry(built, true), seen: useSeen(built) }));
  try {
    act(() => { result.current.move("turn", 45); });
    const estimate = result.current.view.geometry!.surface;
    expect(estimate.index).not.toBeNull();
    await act(async () => { result.current.done("turn", 45); });
    expect(result.current.view.denseDragging).toBe(true);
    expect(result.current.view.geometry!.surface).toBe(estimate);
    expect(result.current.seen).toBeNull();
    const fine = sleeve(45);
    await act(async () => { finish({ mesh: fine, size_mm: [53, 53, 90] }); });
    expect(result.current.view.denseDragging).toBe(false);
    expect(result.current.seen?.mesh).toBe(fine);
    expect(result.current.view.geometry!.surface).toBe(partGeometry(fine).surface);
    expect(result.current.view.geometry!.surface.index).toBeNull();
  } finally {
    unmount();
    vi.restoreAllMocks();
    forget();
  }
});

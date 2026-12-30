import { createElement, type ReactNode } from "react";
import { renderHook } from "@testing-library/react";
import { TorusGeometry } from "three";
import { DragPlan, useDragSurface } from "./useDragSurface";
import { blender, partGeometry } from "./geometry";
import { dragCorners, prepare } from "./drag";
import { solidOf } from "./solid";

// Weld the seam like a CAD mesh. The bore must remain open throughout a drag.
function torus(radius = 30) {
  const points = new TorusGeometry(radius, 6, 128, 400).getAttribute("position");
  const vertices: number[] = [], indices: number[] = [];
  for (let j = 0; j < 128; j++) {
    for (let i = 0; i < 400; i++) {
      const k = j * 401 + i;
      vertices.push(points.getX(k), points.getY(k), points.getZ(k));
      const a = j * 400 + i, b = j * 400 + (i + 1) % 400;
      const c = (a + 400) % 51200, d = (b + 400) % 51200;
      indices.push(a, b, c, b, d, c);
    }
  }
  return { vertices, indices };
}

it("draws a closed lighter surface from existing corners, without moving the extrema or touching the final", () => {
  const mesh = torus();
  const original = JSON.stringify(mesh);
  const part = partGeometry(mesh);
  const selected = dragCorners(prepare(part)!).get(0)!;
  expect(selected.length).toBeLessThan(mesh.indices.length * 0.65);
  const indices = Array.from(selected, (i) => mesh.indices[i]!);
  const solid = solidOf({ ...mesh, indices });
  expect(solid.across.includes(-1)).toBe(false);
  expect(new Set(indices).size - indices.length / 6).toBe(0);
  const bounds = part.surface.getAttribute("position");
  const points = Array.from(selected, (i) => [bounds.getX(i), bounds.getY(i), bounds.getZ(i)]);
  expect(points.every(([x,y]) => Math.hypot(x!, y!) > 23.99)).toBe(true);
  for (const axis of [0, 1, 2]) {
    expect(points.reduce((high, p) => Math.max(high, p[axis]!), -Infinity)).toBe(part.box.max.getComponent(axis));
    expect(points.reduce((low, p) => Math.min(low, p[axis]!), Infinity)).toBe(part.box.min.getComponent(axis));
  }
  expect(JSON.stringify(mesh)).toBe(original);
});

it("uses another short edge where the nearest one crosses a bend", () => {
  const mesh = torus(60);
  const selected = dragCorners(prepare(partGeometry(mesh))!).get(0)!;
  expect(selected.length).toBeLessThan(mesh.indices.length / 10);
  const indices = Array.from(selected, (i) => mesh.indices[i]!);
  expect(solidOf({ ...mesh, indices }).across.includes(-1)).toBe(false);
  expect(new Set(indices).size - indices.length / 6).toBe(0);
});

it("keeps separate ranges even where parts touch, and refuses open geometry", () => {
  const mesh = torus();
  const input = prepare(partGeometry(mesh))!;
  const end = input.indices.length;
  const plan = dragCorners({ ...input, counts: [end, end],
    indices: new Uint32Array([...input.indices, ...input.indices]),
    normal: new Float32Array([...input.normal, ...input.normal]) });
  expect(plan.size).toBe(2);
  expect(plan.get(0)!.every((i) => i < end)).toBe(true);
  expect(plan.get(end)!.every((i) => i >= end && i < end * 2)).toBe(true);
  expect(prepare(partGeometry({ ...mesh, indices: mesh.indices.slice(3) }))).toBeNull();
});

it("reduces small curved parts in a wide tray while preserving closed shells", () => {
  const n = 40;
  const vertices: number[] = [], indices: number[] = [];
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const u = i * 2 * Math.PI / n, v = j * 2 * Math.PI / n;
      const r = 7 + 3 * Math.cos(v);
      vertices.push(r * Math.cos(u), r * Math.sin(u), 3 * Math.sin(v));
      const a = j * n + i, b = j * n + (i + 1) % n;
      const c = (a + n) % (n * n), d = (b + n) % (n * n);
      indices.push(a, b, c, b, d, c);
    }
  }
  const part = partGeometry({ vertices, indices });
  const plan = dragCorners({
    vertices: new Float32Array([...vertices, 190, 0, 0]),
    indices: new Uint32Array([...indices, n * n, 0, 1]),
    sides: part.sides, normal: part.surface.getAttribute("normal").array as Float32Array,
    counts: [indices.length, 3],
  });
  const selected = plan.get(0)!;
  expect(selected).toBeDefined();
  const kept = Array.from(selected, (i) => indices[i]!);
  expect(solidOf({ vertices, indices: kept }).across.includes(-1)).toBe(false);
  expect(new Set(kept).size - kept.length / 6).toBe(0); // still a ring
  expect(kept.length).toBeLessThan(indices.length / 4);
  for (const i of kept) expect(Math.hypot(vertices[3 * i]!, vertices[3 * i + 1]!)).toBeGreaterThan(3.99);
});

it("ignores distant vertices belonging only to other parts within a part's index span", () => {
  const input = prepare(partGeometry(torus()))!;
  const expected = dragCorners(input).get(0)!;
  const vertices = new Float32Array(input.vertices.length + 3);
  vertices.set(input.vertices.subarray(0, 3));
  vertices.set([50000, 50000, 50000], 3);
  vertices.set(input.vertices.subarray(3), 6);
  const indices = input.indices.map((v) => v ? v + 1 : v);
  const result = dragCorners({ ...input, indices, vertices }).get(0)!;
  expect(result.length).toBe(expected.length);
  expect(result.every((corner, i) => corner === expected[i])).toBe(true);
});

it("follows edits to the expanded corners while held and restores the exact surface at release", () => {
  const part = partGeometry(torus());
  const value = new Map([[0, new Uint32Array([0, 1, 2])]]);
  const { result, rerender } = renderHook((held: boolean) => useDragSurface(part, held), {
    initialProps: true,
    wrapper: ({ children }: { children: ReactNode }) => createElement(DragPlan.Provider, { value }, children),
  });
  const light = result.current;
  const source = part.surface.getAttribute("position");
  expect(light.getAttribute("position").count).toBe(3);
  source.setX(0, 100);
  source.needsUpdate = true;
  rerender(true);
  expect(result.current).toBe(light);
  expect(light.getAttribute("position").getX(0)).toBe(100);
  rerender(false);
  expect(result.current).toBe(part.surface);
});

it("moves shared vertices once and draws the same selected triangles and edges as the full estimate", () => {
  const mesh = {
    vertices: [0, 0, 0, 5, 0, 0, 0, 4, 0, 0, 0, 6],
    indices: [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3],
  };
  const draw = blender();
  const move = (vertices: Float32Array) => {
    vertices.set(mesh.vertices);
    vertices[9] = 2;
  };
  const full = draw.estimate(mesh, move);
  const held = draw.indexed(mesh, move);
  expect(held.box).toEqual(full.box);
  expect(held.surface.getAttribute("position").count).toBe(4);
  expect(held.edges.toNonIndexed().getAttribute("position").array).toEqual(full.edges.toNonIndexed().getAttribute("position").array);
  const value = new Map([[0, new Uint32Array([9, 10, 11])]]);
  const { result, rerender } = renderHook((active: boolean) => useDragSurface(held, active), {
    initialProps: true,
    wrapper: ({ children }: { children: ReactNode }) => createElement(DragPlan.Provider, { value }, children),
  });
  for (const name of ["position", "normal"]) {
    expect(result.current.getAttribute(name).array).toEqual(full.surface.getAttribute(name).array.slice(27));
  }
  draw.indexed(mesh, (vertices) => vertices.set(mesh.vertices));
  rerender(true);
  expect(result.current.getAttribute("position").getX(2)).toBe(0);
  rerender(false);
  expect(result.current.getAttribute("position").array).toEqual(partGeometry(mesh).surface.getAttribute("position").array);
});

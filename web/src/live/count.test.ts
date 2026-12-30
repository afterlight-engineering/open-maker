import { partGeometry } from "../viewer/geometry";
import { eachOf } from "../parts/each";
import type { Mesh, Size } from "../api/types";
import { follow, type Drawn } from "./follow";

const copies: Size = { kind: "count", min: 1, max: 110, step: 1, value: 101, label: "Copies" };

function row(n: number): Drawn {
  const mesh: Mesh = { vertices: [], indices: [], parts: [] };
  for (let i = 0; i < n; i++) {
    const x = i * 10, a = 4 * i;
    mesh.vertices.push(x, 0, 0, x + 2, 0, 0, x, 3, 0, x, 0, 4);
    mesh.indices.push(a, a + 1, a + 2, a, a + 3, a + 1, a + 1, a + 3, a + 2, a + 2, a + 3, a);
    mesh.parts!.push({ name: "Piece " + i, triangles: 4, opens: null, lies_on: "bottom", size_mm: [2, 3, 4] });
  }
  return { sizes: { copies: n }, mesh, size_mm: [n * 10 - 8, 3, 4] };
}

function shown(drawings: Drawn[], n = 42, size = copies) {
  const stand = follow(drawings, { copies: size }, { copies: n });
  if (!("mesh" in stand)) throw new Error("Expected one mesh");
  return stand;
}

it("shows only the requested prefix of a static row, reuses it, and yields to real CAD", () => {
  const drawings = [row(100), row(101)];
  const exact = row(42);
  const estimate = shown(drawings);
  expect(estimate.mesh).toEqual(exact.mesh);
  expect(estimate.size_mm).toEqual(exact.size_mm);
  expect(shown(drawings).mesh).toBe(estimate.mesh);
  expect(shown([...drawings, exact]).mesh).toBe(exact.mesh);
  expect(shown(drawings, 1).mesh).toEqual(row(1).mesh);
  expect(shown(drawings, 102).mesh).toBe(drawings[1]!.mesh);
  expect(drawings[1]).toEqual(row(101));
});

it("requires two distinct, typed, matching counts and agreement from every applicable sample", () => {
  const a = row(100), b = row(101);
  expect(shown([a, row(100)]).mesh).toBe(a.mesh);
  expect(shown([a, b], 42, { ...copies, kind: "length" }).mesh.parts).toHaveLength(100);
  for (const change of [
    (one: Drawn) => { one.mesh.vertices[0] = 1; },
    (one: Drawn) => { one.mesh.indices[1] = 2; },
    (one: Drawn) => { one.mesh.parts![0]!.name = "Other"; },
    (one: Drawn) => { one.mesh.parts![0]!.opens = { to: "left", by: 1 }; },
    (one: Drawn) => { one.mesh.parts![0]!.on = "Piece 1"; },
    (one: Drawn) => { one.mesh.parts![0]!.bends = { label: "Tilt", round: [[0, 0, 0], [1, 0, 0]], from: 0, to: 90, at: 0 }; },
    (one: Drawn) => { one.percent = 110; },
    (one: Drawn) => { one.sizes.copies = 98; },
  ]) {
    const c = row(99);
    change(c);
    expect(shown([a, b, c]).mesh).toBe(c.mesh);
  }
});

it("matches every prefix of a 101-piece row, including truncation across a row boundary", () => {
  function grid(n: number) {
    const one = row(n);
    for (let i = 0; i < one.mesh.vertices.length; i += 3) {
      const line = Math.floor(i / (12 * 11));
      one.mesh.vertices[i]! -= 110 * line;
      one.mesh.vertices[i + 1]! += 10 * line;
    }
    one.size_mm = [Math.min(11, n) * 10 - 8, Math.floor((n - 1) / 11) * 10 + 3, 4];
    return one;
  }
  const drawings = [grid(101), { ...grid(91), rough: true }];
  for (let n = 101; n >= 1; n--) {
    const expected = grid(n), stand = shown(drawings, n);
    expect(stand.mesh).toEqual(expected.mesh);
    expect(stand.size_mm).toEqual(expected.size_mm);
  }
});

it("accounts for the source percentage exactly once and rejects mismatched dimensions", () => {
  const drawings = [row(100), row(101)].map((one) => ({ ...one, percent: 50 }));
  const stand = follow(drawings, { copies }, { copies: 42 }, {}, 150);
  expect(stand.stretch).toEqual([3, 3, 3]);
  expect(stand.size_mm).toEqual([1236, 9, 12]);
  drawings[1]!.sizes.width = 60;
  drawings[0]!.sizes.width = 61;
  const another = follow(drawings, { copies }, { copies: 42, width: 60 });
  expect("mesh" in another && another.mesh).toBe(drawings[1]!.mesh);
});

it("declines dense drawings and moving parts even beyond the shared prefix", () => {
  const a = row(100), b = row(101);
  const tail = b.mesh.parts![100]!;
  tail.opens = { to: "right", by: 2 };
  expect(shown([a, b]).mesh).toBe(a.mesh);
  tail.opens = null;
  tail.triangles += 10_000;
  for (let i = 0; i < 10_000; i++) b.mesh.indices.push(400, 401, 402);
  expect(shown([a, b]).mesh).toBe(a.mesh);
});

it("shares only the clipped coordinates of a proven prefix and keeps independent draw ranges", () => {
  const small = row(91), full = row(101);
  const source = partGeometry(full.mesh);
  const original = eachOf(source);
  const display = partGeometry(shown([small, full], 47).mesh);
  const exact = partGeometry(row(47).mesh);
  for (const key of ["position", "normal"]) {
    const visible = display.surface.getAttribute(key);
    const saved = source.surface.getAttribute(key);
    expect(visible).not.toBe(saved);
    expect(visible.array.buffer).toBe(saved.array.buffer);
    expect(visible.array).toEqual(exact.surface.getAttribute(key).array);
  }
  expect(display.solid).toEqual(exact.solid);
  expect(display.sides).toEqual(exact.sides);
  expect(display.edges.index!.array).toEqual(exact.edges.index!.array);
  expect(display.box).toEqual(exact.box);
  expect(display.offset).toEqual(exact.offset);
  const windows = (geometry: typeof source) => eachOf(geometry).map(({ edges, surface, own }) => [edges.drawRange, surface.drawRange, own]);
  expect(windows(display)).toEqual(windows(exact));
  const disposed = vi.fn();
  original[0]!.surface.addEventListener("dispose", disposed);
  display.surface.dispose();
  display.edges.dispose();
  expect(disposed).not.toHaveBeenCalled();
  expect(eachOf(source)).toBe(original);
  expect(source.surface.getAttribute("position").count).toBe(101 * 12);
});

it("does not clip topology when any part, including a trailing part, references a previous part's vertex", () => {
  const first = row(91), full = row(101);
  full.mesh.indices[100 * 12 + 5] = 0;
  expect(shown([first, full], 42).mesh).toBe(first.mesh);
});

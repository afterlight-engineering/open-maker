import { retained } from "./cache";
import type { Drawn } from "./follow";

const drawing = (width: number, vertices: number): Drawn => ({
  sizes: { width }, mesh: { vertices: new Array<number>(vertices), indices: [0, 1, 2] }, size_mm: [width, 12, 2],
});

it("keeps the latest drawing and fits older previews to both budgets", () => {
  const latest = drawing(30, 12);
  const huge = drawing(20, 300);
  const old = drawing(10, 12);
  expect(retained([latest, huge, old], 500)).toEqual([latest, old]);
  expect(retained([huge, latest], 500)).toEqual([huge]);
  expect(retained(Array.from({ length: 10 }, (_, i) => drawing(i, 12)))).toHaveLength(8);
});

it("accounts for face data as well as shared corners", () => {
  const small = drawing(10, 12);
  const dense = drawing(20, 12);
  dense.mesh.indices = new Array<number>(90);
  expect(retained([small, dense], 1024)).toEqual([small]);
});

it("keeps the active preview first, then recent finals, with a single budget", () => {
  const active = { ...drawing(50, 12), rough: true };
  const preview = { ...drawing(45, 12), rough: true };
  const final = drawing(40, 12);
  expect(retained([active, preview, final], 384)).toEqual([active, final]);
  expect(retained([active, preview, final], 383)).toEqual([active]);
});

it("removes redundant previews, keeping exact meshes at each scale distinct", () => {
  const base = drawing(40, 12);
  const bigger = { ...drawing(40, 12), percent: 150 };
  const late = { ...drawing(40, 12), rough: true };
  expect(retained([late, base, bigger, { ...base, percent: 100 }])).toEqual([base, bigger]);
  expect(retained([late, bigger, base], 192)).toEqual([base]);
});

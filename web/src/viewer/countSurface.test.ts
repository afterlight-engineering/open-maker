import { BufferAttribute, BufferGeometry, Color } from "three";
import { lit } from "../filaments/lit";
import { shade } from "../parts/pose";
import { countSurface, plainRow, rowPart, stationary } from "./countSurface";

it("draws every prefix triangle in part order with the same shades and independent attributes", () => {
  const surface = new BufferGeometry();
  for (const key of ["position", "normal"]) surface.setAttribute(key, new BufferAttribute(new Float32Array(9 * 15), 3));
  const parts = [2, 4, 1, 5, 3].map((triangles, at) => ({ name: String(at), triangles, lies_on: "", size_mm: [1, 1, 1], opens: null }));
  const hex = "#145ab0";
  expect(stationary({ surface, parts })).toBe(true);
  expect(stationary({ surface, parts: parts.slice(1) })).toBe(false);
  expect(stationary({ surface, parts: parts.map((one) => ({ ...one, on: "carrier" })) })).toBe(false);
  expect(stationary({ surface: surface.clone().setIndex([0, 1, 2]), parts })).toBe(false);
  expect([null, undefined, -1, 0, 1, 2, 5, 6, 7, 11, 12, 14, 15].map((i) => rowPart(parts, i)))
    .toEqual([null, null, null, 0, 0, 1, 1, 2, 3, 3, 4, 4, null]);
  const row = countSurface({ surface, parts }, hex);
  expect(row.getAttribute("position")).toBe(surface.getAttribute("position"));
  expect(row.getAttribute("normal")).toBe(surface.getAttribute("normal"));
  expect(surface.hasAttribute("color")).toBe(false);
  const expected = parts.flatMap(({ triangles }, i) => Array(triangles * 3).fill(new Color(lit(shade(hex, i))).toArray()).flat());
  expect(row.getAttribute("color").array).toEqual(new Float32Array(expected));
});

it("keeps selected, posed, hidden and specially painted parts separate", () => {
  const parts = { hidden: new Set<number>(), lit: null, moved: false, open: new Set<number>(), apart: 0, joints: [] };
  const paint = { hexes: ["#000000"], finish: "" as const };
  expect(plainRow(parts, paint)).toBe(true);
  for (const other of [{ hidden: new Set([2]) }, { lit: 0 }, { moved: true }, { apart: 0.2 }, { open: new Set([0]) }])
    expect(plainRow({ ...parts, ...other }, paint)).toBe(false);
  for (const other of [{ hexes: ["#000000", "#ffffff"] }, { parts: {} }, { finish: "clear" as const }, { finish: "glow" as const }])
    expect(plainRow(parts, { ...paint, ...other })).toBe(false);
});

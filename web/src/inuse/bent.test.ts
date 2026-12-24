import { Vector3 } from "three";
import type { Mesh, Version } from "../api/types";
import { solidsOf, standing } from "./ask";
import { asked, isLamp, plain, reachOf, type Asked } from "./scenario";
import { boxOf } from "./ways";

/** A foot, an arm on it that is drawn upright and bends at its foot, and a shade on the arm. Each is one triangle, 100 mm high. */
const up = (z: number) => [0, 0, z, 10, 0, z, 0, 0, z + 100];
const bends = { label: "Arm", round: [[0, 0, 100], [0, 1, 100]], from: -60, to: 90, at: 90 };
const part = (name: string, on: string | null, more = {}) => ({ name, triangles: 1, size_mm: [10, 0, 100], lies_on: "bottom", opens: null, on, bends: null, ...more });
const mesh = { vertices: [...up(0), ...up(100), ...up(200)], indices: [0, 1, 2, 3, 4, 5, 6, 7, 8], parts: [part("Foot", null), part("Arm", "Foot", { bends }), part("Shade", "Arm")] } as unknown as Mesh;
const colour = { hexes: ["#2f8f6f"], finish: "" as const };
const tip = (solid: ReturnType<typeof solidsOf>[number]) => new Vector3(0, 0, 300).applyMatrix4(solid.bent!).toArray().map(Math.round);

it("stands bent as it does at first, or as somebody bent it, and what is on an arm goes along", () => {
  const [foot, arm, shade] = solidsOf(mesh, null, standing(mesh));
  expect(foot).not.toHaveProperty("bent");
  expect(arm).toHaveProperty("bent");
  expect(tip(shade!)).toEqual([200, 0, 100]); // the arm lies flat to the right, and the shade at its end
  expect(solidsOf(mesh, null, standing(mesh, { Arm: 0 })).every((one) => !one.bent)).toBe(true);
  expect(tip(solidsOf(mesh, null, standing(mesh, { Arm: -400 }))[2]!)[2]).toBe(200); // no further than it goes
  expect(standing({ ...mesh, parts: [] }).size).toBe(0);
});

it("is as large as it is bent, and not as large as it is drawn", () => {
  expect(reachOf(solidsOf(mesh, null)).map(Math.round)).toEqual([10, 0, 300]);
  const solids = solidsOf(mesh, null, standing(mesh));
  expect(reachOf(solids).map(Math.round)).toEqual([200, 0, 100]);
  expect(boxOf(solids[1]!).min.z).toBeCloseTo(90);
  expect(reachOf([])).toEqual([]);
  expect(plain(colour, false, null, reachOf([])).place).toBe("desk");
});

it("carries an effect along that has only a place", () => {
  const scene = { says: "", light: null, seconds: 10, moved_by: null, speed: null, camera: {}, effects: [{ kind: "lights", strength: 1, at: [[0, 0, 290]] }] } as Asked;
  const effect = (bent: boolean) => asked(scene, colour, false, null, solidsOf(mesh, null, bent ? standing(mesh) : undefined), { schema: {} } as Version).effects![0];
  expect(effect(true)).toMatchObject({ on: ["Shade", 0], at: [[0, 0, 290]] });
  expect(effect(false)).not.toHaveProperty("on");
});

it("knows a lamp by its name", () => {
  expect(["Friendly robot arm desk lamp", "Palace lantern, for LED only", "Night light"].every(isLamp)).toBe(true);
  expect(["Clamp for a shelf", "Nine-cylinder radial aeroplane engine", ""].some(isLamp)).toBe(false);
});

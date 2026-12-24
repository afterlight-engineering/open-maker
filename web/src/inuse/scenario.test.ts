import type { Version } from "../api/types";
import { asked, plain, type Asked } from "./scenario";
import type { Solid } from "./theatre";
import type { Ways } from "./ways";

const cube = (part: string, k: number, x: number): Solid => ({ part, k, first: 0, triangles: 1, middle: [x, 0, 5], changes: false, way: null, corners: new Float32Array([x, 0, 0, x + 2, 0, 0, x, 4, 10]) });
const solids = [cube("Neck and tail", 0, 0), cube("Neck and tail", 1, 90), cube("Jaw", 0, 3)];
const colour = { hexes: ["#2f8f6f"], finish: "" as const, parts: { Jaw: { hexes: ["#aa0000"], finish: "matte" as const } } };
const ways = { size: "crank", round: true, stands: 0.25, steps: 12, second: "apart", solids } as Ways;
const version = { size_mm: [90, 60, 120], schema: { crank: { min: 0, max: 360 }, apart: { min: 0, max: 50 } } } as unknown as Version;
const scene = (more: Partial<Asked>): Asked => ({ says: "", light: null, seconds: 10, moved_by: "crank", speed: [[0, 0.5]], camera: {}, effects: [], ...more });

it("stands on a desk by day before anybody has said a word, moves calmly, and the camera stands still", () => {
  expect(plain(colour, true, ways)).toMatchObject({ light: "night", speed: 0.15, from: 0.25, colour: { hex: "#2f8f6f" }, parts: { Jaw: { hex: "#aa0000", finish: "matte" } } });
  expect(plain(colour, false, null)).toMatchObject({ light: "day", speed: 0, loops: true });
  const { place, beside, effects, camera } = plain(colour, false, ways, [190, 120, 240]);
  expect([place, beside, effects]).toEqual(["desk", ["mug", "books", "glasses"], undefined]);
  expect(Object.values(camera).every((one) => typeof one === "number")).toBe(true);
  expect(plain(colour, false, null, [80, 60, 820])).toMatchObject({ place: "floor", beside: [] });
  expect(plain(colour, false, null, [80, 60, 120], "sill").beside).toContain("succulent");
});

it("puts an effect on the solid of the part that lies nearest to its place", () => {
  const fire = { kind: "fire" as const, strength: 1, part: "Neck and tail", at: [[88, 0, 4]], size: 60, towards: [1, 0, 0], open: ["Jaw", "Neck and tail"] as [string, string] };
  expect(asked(scene({ effects: [fire] }), colour, true, ways, solids, version).effects).toEqual([
    { kind: "fire", on: ["Neck and tail", 1], at: [88, 0, 4], size: 60, strength: 1, towards: [1, 0, 0], when: { open: [["Jaw", 0], ["Neck and tail", 1]] } },
  ]);
});

it("lets it come out on top of a part when nobody said where, and leaves out what has no place", () => {
  const { effects } = asked(scene({ effects: [{ kind: "smoke", strength: 1, part: "Jaw", at: [], during: [[0, 1], [5, 0]] }, { kind: "water", strength: 1, part: null, at: [] }, { kind: "glow", strength: 1, part: null }, { kind: "snow", strength: 2 }] }), colour, true, ways, solids, version);
  expect(effects).toEqual([{ kind: "smoke", on: ["Jaw", 0], at: [[4, 2, 10]], size: 60, strength: 1, when: { during: [[0, 1], [5, 0]] } }, { kind: "snow", strength: 2 }]);
});

it("pulls it apart in the size's own values, once it is known how", () => {
  const says = scene({ light: "day", also: { size: "apart", over: [[0, 0], [5, 50]] }, camera: { around: [[0, 0], [10, 360]] } });
  expect(asked(says, colour, true, ways, solids, version)).toMatchObject({ light: "day", long: 10, speed: 0.5, second: [[0, 0], [5, 1]], camera: { round: [[0, 0], [10, 360]], near: 1.5 } });
  expect(asked(says, colour, true, { ...ways, second: undefined } as unknown as Ways, solids, version)).not.toHaveProperty("second");
  expect(asked(says, colour, true, null, solids, version).speed).toBe(0);
});

it("goes where the AI says, and somebody who presses another place comes first", () => {
  const says = scene({ place: "sill" });
  expect(asked(says, colour, false, ways, solids, version)).toMatchObject({ place: "sill", beside: ["succulent", "mug", "books"] });
  expect(asked(says, colour, false, ways, solids, version, "floor").place).toBe("floor");
  expect(asked(scene({ beside: ["keys"] }), colour, false, ways, solids, version)).toMatchObject({ place: "desk", beside: ["keys"] });
});

it("does one round by its timetable, and as many whole ones as fit", () => {
  const says = scene({ seconds: 20, one_round: [[0, 0], [3, 180], [3.5, 180], [6, 360]] });
  expect(asked(says, colour, false, ways, solids, version)).toMatchObject({ long: 18, round: [[0, 0], [3, 0.5], [3.5, 0.5], [6, 1]] });
  expect(asked(says, colour, false, { ...ways, size: "apart" }, solids, version)).not.toHaveProperty("round");
});

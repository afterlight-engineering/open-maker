import { Matrix4, Vector3 } from "three";
import type { Mesh } from "../api/types";
import { coarse, heightAt, highestAround, NOTHING, reliefOf, type Relief } from "./relief";
import type { Standing } from "./skin";
import type { Point } from "./mass";
import type { Flat, Thing } from "./tip";

/**
 * What often stands on a piece or in it, and where it would come to rest. Its weight can be reckoned with that way.
 * Whoever knows better, like the room, gives its own things to `useTryIt` and none of this is asked.
 */

/** iPhone 17, mm and g: https://support.apple.com/en-us/125089 */
export const PHONE = { wide: 71.5, high: 149.6, thick: 7.95, grams: 177 };
/** A ball pen, mm and g: https://cdn-s1.lyreco.com/staticswebshop/sds/ITIT/4894639.pdf */
export const PEN = { long: 147, thick: 8.3, grams: 5.6 };
/** Moist peat with perlite, g per cm³: 0.14 dry, and 0.67 of its room is water. https://ucanr.edu/node/101887 */
export const SOIL = 0.14 + 0.67;
/** What grows in a small pot weighs little beside its soil. That is a guess. */
const LEAVES = 0.1;

export type Kind = "phone" | "plant" | "pens";

export type Look =
  | { kind: "phone"; pose: Matrix4; /** How far the piece has to be turned until the phone looks at us, in radians. */ turned: number }
  | { kind: "pens"; pens: { foot: Point; top: Point }[] }
  | { kind: "plant"; level: number; spot: number; rows: [from: number, to: number, y: number][]; middle: Flat; wide: number; tall: number };

export interface Placed extends Thing {
  look: Look;
}

export const MENU: Record<Kind, string> = { phone: "A phone", plant: "A plant", pens: "Pens" };

/** All that finds a place on it, as it stands. */
export function thingsFor(mesh: Mesh, pose: Standing): Partial<Record<Kind, Placed>> {
  const found: Partial<Record<Kind, Placed>> = {};
  const map = reliefOf(mesh, pose, 1);
  const [phone, pens, plant] = [phoneOn(mesh, pose), pensIn(map), plantIn(map)];
  if (phone) found.phone = phone;
  if (plant) found.plant = plant;
  if (pens) found.pens = pens;
  return found;
}

/** The browser takes only so many numbers at once, and a large design has more. */
const most = (all: Float32Array) => all.reduce((one, other) => Math.max(one, other), 0);
const least = (all: Float32Array | number[]) => (all as number[]).reduce((one, other) => Math.min(one, other), Infinity);

/* A phone leans back in a slot, as far as the slot lets it. */

const LEANS = [10, 16, 22, 28, 34];
/** So far up it rests against something, and so high the lip in front of it is. In mm. */
const REST = 16;
const LIP = 2.5;

interface Lean {
  turned: number;
  lean: number;
  at: Point;
  /** How high its middle is. What can sink further does. */
  middle: number;
}

export function phoneOn(mesh: Mesh, pose: Standing): Placed | null {
  const rough = coarse(mesh, 1.2);
  let best: Lean | null = null;
  const look = (turned: number, leans: number[]) => {
    for (const lean of leans) {
      const found = leaning(rough, pose, turned, (lean * Math.PI) / 180);
      if (found && (!best || found.middle < best.middle - 0.05)) best = found;
    }
  };
  for (const turned of [0, 1, 2, 3]) look((turned * Math.PI) / 2, LEANS);
  if (!best) return null;
  const { turned, lean } = best as Lean;
  const degrees = Math.round((lean * 180) / Math.PI);
  look(turned, [-4, -2, -1, 1, 2, 3, 4].map((more) => degrees + more));
  const { at, lean: leans } = best as Lean;
  const stood = new Matrix4().makeRotationZ(-turned).multiply(new Matrix4().makeRotationX(-leans)).multiply(new Matrix4().makeTranslation(at[0], at[1], at[2] + PHONE.high / 2));
  const corner = (x: number, y: number, z: number): Point => new Vector3((x * PHONE.wide) / 2, (y * PHONE.thick) / 2, (z * PHONE.high) / 2).applyMatrix4(stood).toArray();
  return {
    id: "phone",
    says: "a phone on it",
    grams: PHONE.grams,
    centre: corner(0, 0, 0),
    corners: [-1, 1].flatMap((x) => [-1, 1].flatMap((y) => [-1, 1].map((z) => corner(x, y, z)))),
    firm: true,
    look: { kind: "phone", pose: stood, turned },
  };
}

/** The piece is turned until the phone would stand upright. Then the phone sinks straight down into it, and the map says how far. */
function leaning(mesh: Mesh, pose: Standing, turned: number, lean: number): Lean | null {
  const spot = 1.4;
  const map = reliefOf(mesh, new Matrix4().makeRotationX(lean).multiply(new Matrix4().makeRotationZ(turned)).multiply(pose), spot);
  const { wide, deep, high } = map;
  const half = PHONE.thick / 2;
  const cells = (mm: number) => Math.floor(mm / spot + 1e-6);
  const bottom = highestAround(map, cells(PHONE.wide / 2), cells(half + 0.25));
  // Left and right of its middle, each for itself: one tower behind it would not hold it.
  const beside = highestAround(map, cells(9), 0);
  const aside = cells(21);
  const [sin, cos] = [Math.sin(lean), Math.cos(lean)];
  const stands = most(high) - least(high.filter((one) => one > NOTHING));
  let best: Lean | null = null;
  for (let j = 0; j < deep; j++) {
    const y = map.y + j * spot;
    const ground = (y + half) * (sin / cos); // its lowest edge does not go below the ground
    for (let i = aside; i < wide - aside; i++) {
      const slot = j * wide + i;
      if (high[slot] === NOTHING && bottom[slot] === NOTHING) continue;
      const z = Math.max(bottom[slot]!, ground);
      const x = map.x + i * spot;
      const middle = -y * sin + (z + PHONE.high / 2) * cos + 0.03 * Math.abs(x);
      if (best && middle >= best.middle) continue;
      if (z * cos - y * sin > 0.45 * stands) continue; // on top of something is no stand
      // It rests against something behind it, and something in front keeps its foot from sliding away.
      const between = (from: number, to: number, side: number) => {
        let most = NOTHING;
        for (let row = j + from; row !== j + to; row += Math.sign(to)) if (row >= 0 && row < deep) most = Math.max(most, beside[row * wide + i + side]!);
        return most;
      };
      const held = (from: number, to: number, high: number) => between(from, to, -aside) > z + high && between(from, to, aside) > z + high;
      if (!held(cells(half) + 1, cells(half + 3.2) + 1, REST) || !held(-cells(half) - 1, -cells(half + 14) - 1, LIP)) continue;
      best = { turned, lean, at: [x, y, z], middle };
    }
  }
  return best;
}

/* Pens stand in what is deep and has a wall on every side. */

const HELD = 25; // so deep a hole has to be, in mm
const LOOKS = 16; // to so many sides
const REACH = 60; // and so far, in mm
const MOST = 3; // pens

export function pensIn(map: Relief): Placed | null {
  const { wide, deep, high, spot } = map;
  const r = PEN.thick / 2 + 0.3;
  const round: number[] = [];
  const cells = Math.ceil(r / spot);
  for (let j = -cells; j <= cells; j++) for (let i = -cells; i <= cells; i++) if (Math.hypot(i, j) * spot <= r) round.push(j * wide + i);
  const top = most(high);
  /** Where the foot of an upright pen comes to stand, or nothing when it would not be held there. */
  const foot = new Float32Array(high.length).fill(NaN);
  for (let j = cells; j < deep - cells; j++) {
    for (let i = cells; i < wide - cells; i++) {
      const slot = j * wide + i;
      let stands = 0;
      for (const step of round) stands = Math.max(stands, high[slot + step]!);
      if (stands > top - HELD) continue;
      let rim = Infinity;
      for (let look = 0; look < LOOKS && rim > stands + HELD; look++) {
        const [dx, dy] = [Math.cos((2 * Math.PI * look) / LOOKS), Math.sin((2 * Math.PI * look) / LOOKS)];
        let wall = NOTHING;
        for (let far = r; far < REACH; far += spot) {
          const [x, y] = [Math.round(i + (dx * far) / spot), Math.round(j + (dy * far) / spot)];
          if (x < 0 || y < 0 || x >= wide || y >= deep) break;
          wall = Math.max(wall, high[y * wide + x]!);
        }
        rim = Math.min(rim, wall);
      }
      if (rim > stands + HELD) foot[slot] = stands;
    }
  }
  const pockets = joined(foot, wide, 2).sort((a, b) => b.length - a.length);
  const pens: { foot: Point; top: Point }[] = [];
  for (const pocket of pockets) {
    const room = pocket.length * spot * spot;
    const many = Math.min(MOST - pens.length, room > 300 ? 3 : room > 80 ? 2 : 1);
    if (many < 1) break;
    const middle = inmost(pocket, foot, wide);
    const [mx, my] = [map.x + (middle % wide) * spot, map.y + Math.floor(middle / wide) * spot];
    for (let one = 0; one < many; one++) {
      // They fan out like flowers, so that none goes through another.
      const way = Math.PI * (0.3 + (2 * one) / many) + pens.length * (many === 1 ? 1.3 : 0);
      const from = many > 1 ? 5.4 : 0;
      const at: Flat = [mx + Math.cos(way) * from, my + Math.sin(way) * from];
      const stands = Math.max(...round.map((step) => high[Math.round((at[1] - map.y) / spot) * wide + Math.round((at[0] - map.x) / spot) + step] ?? 0), 0);
      pens.push(leaned(map, at, stands, way));
    }
  }
  if (!pens.length) return null;
  const mean = (axis: 0 | 1 | 2) => pens.reduce((sum, pen) => sum + (pen.foot[axis] + pen.top[axis]) / 2, 0) / pens.length;
  const says = ["a pen in it", "two pens in it", "three pens in it"][pens.length - 1] ?? "pens in it";
  return { id: "pens", says, grams: pens.length * PEN.grams, centre: [mean(0), mean(1), mean(2)], corners: pens.flatMap(({ foot: low, top: up }) => [low, ...[[4, 0], [-4, 0], [0, 4], [0, -4]].map(([x, y]): Point => [up[0] + x!, up[1] + y!, up[2]])]), look: { kind: "pens", pens } };
}

/** It leans over until it touches the rim. */
function leaned(map: Relief, at: Flat, stands: number, way: number): { foot: Point; top: Point } {
  const r = PEN.thick / 2;
  const [dx, dy] = [Math.cos(way), Math.sin(way)];
  const free = (lean: number) => {
    const [sin, cos] = [Math.sin(lean), Math.cos(lean)];
    const foot = stands + r * sin;
    for (let s = -r; s < PEN.long * sin + r; s += map.spot) {
      for (const l of [-0.7 * r, 0, 0.7 * r]) {
        const under = Math.max(foot + (s * cos) / sin - Math.sqrt(r * r - l * l) / sin, foot - (Math.min(s, r * cos) * sin) / cos);
        if (heightAt(map, at[0] + dx * s - dy * l, at[1] + dy * s + dx * l) > under + 0.8) return false;
      }
    }
    return true;
  };
  let lean = 0.01;
  while (lean < 0.6 && free(lean + 0.015)) lean += 0.015;
  const low = stands + r * Math.sin(lean);
  return { foot: [at[0], at[1], low], top: [at[0] + dx * PEN.long * Math.sin(lean), at[1] + dy * PEN.long * Math.sin(lean), low + PEN.long * Math.cos(lean)] };
}

/** Spots side by side that are nearly as high as each other. Those that are not a number belong to nothing. */
function joined(values: Float32Array, wide: number, step: number): number[][] {
  const seen = new Uint8Array(values.length);
  const groups: number[][] = [];
  for (let from = 0; from < values.length; from++) {
    if (seen[from] || Number.isNaN(values[from]!)) continue;
    const group = [from];
    seen[from] = 1;
    for (const at of group) {
      for (const next of [at - 1, at + 1, at - wide, at + wide]) {
        if (next < 0 || next >= values.length || seen[next] || Number.isNaN(values[next]!) || Math.abs(values[next]! - values[at]!) > step) continue;
        seen[next] = 1;
        group.push(next);
      }
    }
    groups.push(group);
  }
  return groups;
}

/** The spot of a group that is nearest to its middle, on its floor. */
function inmost(group: number[], height: Float32Array, wide: number): number {
  const floor = least(group.map((at) => height[at]!));
  const low = group.filter((at) => height[at]! < floor + 1);
  const [x, y] = [low.reduce((sum, at) => sum + (at % wide), 0) / low.length, low.reduce((sum, at) => sum + Math.floor(at / wide), 0) / low.length];
  const far = (at: number) => Math.hypot((at % wide) - x, Math.floor(at / wide) - y);
  return low.reduce((best, at) => (far(at) < far(best) ? at : best));
}

/* A plant stands where water would stay: in the largest hollow. */

const POT = { wide: 28, deep: 25 }; // at least, in mm

export function plantIn(map: Relief): Placed | null {
  const { wide, deep, high, spot } = map;
  const floor = high.map((one) => Math.max(0, one)); // a hole in the floor is closed by the ground under it
  const water = flooded(floor, wide, deep);
  const depth = water.map((one, at) => (one - floor[at]! > 0.5 ? one : NaN));
  const pool = joined(depth, wide, 0.01).sort((a, b) => b.length - a.length)[0];
  if (!pool) return null;
  const rim = water[pool[0]!]!;
  const low = least(pool.map((at) => floor[at]!));
  const across = 2 * Math.sqrt((pool.length * spot * spot) / Math.PI);
  if (across < POT.wide || rim - low < POT.deep) return null;
  const level = rim - Math.min(8, (rim - low) * 0.15);
  let [room, mx, my, mz] = [0, 0, 0, 0];
  const filled = pool.filter((at) => floor[at]! < level);
  for (const at of filled) {
    const column = level - floor[at]!;
    room += column;
    mx += column * (map.x + (at % wide) * spot);
    my += column * (map.y + Math.floor(at / wide) * spot);
    mz += (column * (level + floor[at]!)) / 2;
  }
  const middle: Flat = [mx / room, my / room];
  const soil = ((room * spot * spot) / 1000) * SOIL;
  const tall = Math.min(90, across * 0.9);
  const centre = (mz / room + LEAVES * (level + tall * 0.45)) / (1 + LEAVES);
  const reach = across * 0.5;
  const crown = Array.from({ length: 8 }, (_, at): Point => [middle[0] + reach * Math.cos((at * Math.PI) / 4), middle[1] + reach * Math.sin((at * Math.PI) / 4), level + tall * 0.6]);
  return { id: "plant", says: "a plant in it", grams: soil * (1 + LEAVES), centre: [middle[0], middle[1], centre], corners: [...crown, [middle[0], middle[1], level + tall]], look: { kind: "plant", level, spot, rows: rowsOf(map, filled), middle, wide: across, tall } };
}

/** How high water would stand on every spot, if it rained for a long time: the lowest way out decides. */
function flooded(floor: Float32Array, wide: number, deep: number): Float32Array {
  const water = new Float32Array(floor.length).fill(Infinity);
  // Heights in tenths of a millimetre, each with a row of its own: quicker than sorting.
  const rows: number[][] = [];
  const put = (at: number, height: number) => {
    water[at] = height;
    (rows[Math.ceil(height * 10)] ??= []).push(at);
  };
  for (let at = 0; at < floor.length; at++) if (at < wide || at >= floor.length - wide || at % wide === 0 || at % wide === wide - 1) put(at, floor[at]!);
  for (let row = 0; row < rows.length; row++) {
    for (const at of rows[row] ?? []) {
      for (const next of [at - 1, at + 1, at - wide, at + wide]) {
        if (next < 0 || next >= wide * deep || water[next] !== Infinity) continue;
        put(next, Math.max(water[at]!, floor[next]!));
      }
    }
  }
  return water;
}

/** The soil as stripes, a spot wider than the hollow, so that its edge hides in the wall. */
function rowsOf({ wide, x, y, spot, high }: Relief, spots: number[]): [number, number, number][] {
  const ends = new Map<number, [number, number][]>();
  for (const at of [...spots].sort((a, b) => a - b)) {
    const [i, j] = [at % wide, Math.floor(at / wide)];
    const row = ends.get(j) ?? ends.set(j, []).get(j)!;
    const last = row.at(-1);
    if (last && last[1] === i - 1) last[1] = i;
    else row.push([i, i]);
  }
  const wall = (i: number, j: number) => (high[j * wide + i] ?? NOTHING) > NOTHING ? 1 : 0.5;
  return [...ends].flatMap(([j, row]) => row.map(([from, to]): [number, number, number] => [x + (from - wall(from - 1, j)) * spot, x + (to + wall(to + 1, j)) * spot, y + j * spot]));
}

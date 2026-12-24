import { Vector3 } from "three";

/**
 * Feels the shape of a design, so that things can be put in it and on it: a phone in its slot, pens in a cup, earth in a pot.
 * Everything is measured on the triangles themselves, in millimetres, with Y up and the ground at 0.
 */

/** How far a design reaches in one direction, over a field of small squares across that direction. */
export interface Field {
  /** Across, along the depth, and the direction it was felt in. */
  right: Vector3;
  out: Vector3;
  up: Vector3;
  /** The size of a square, across and along. */
  cell: [number, number];
  /** Where the first square begins. */
  from: [number, number];
  /** How many squares, across and along. */
  many: [number, number];
  /** How far up the design reaches in each square. Where there is nothing of it: no number at all, but minus infinity. */
  high: Float32Array;
}

const NOTHING = Number.NEGATIVE_INFINITY;
/** Squares left free around it. */
const EDGE = 3;

export function feel(spots: ArrayLike<number>, up: Vector3, out: Vector3, cell: [number, number] = [1, 1]): Field {
  const right = new Vector3().crossVectors(up, out);
  const count = spots.length / 3;
  const [x, z, y] = [new Float32Array(count), new Float32Array(count), new Float32Array(count)];
  let [left, back, far, near] = [Infinity, Infinity, NOTHING, NOTHING];
  for (let at = 0; at < count; at++) {
    const [a, b, c] = [spots[at * 3]!, spots[at * 3 + 1]!, spots[at * 3 + 2]!];
    const across = a * right.x + b * right.y + c * right.z;
    const along = a * out.x + b * out.y + c * out.z;
    x[at] = across;
    z[at] = along;
    y[at] = a * up.x + b * up.y + c * up.z;
    if (across < left) left = across;
    if (across > far) far = across;
    if (along < back) back = along;
    if (along > near) near = along;
  }
  const from: [number, number] = [left - EDGE * cell[0], back - EDGE * cell[1]];
  const many: [number, number] = [Math.ceil((far - left) / cell[0]) + 2 * EDGE + 1, Math.ceil((near - back) / cell[1]) + 2 * EDGE + 1];
  const high = new Float32Array(many[0] * many[1]).fill(NOTHING);
  for (let at = 0; at < count; at++) {
    x[at] = (x[at]! - from[0]) / cell[0];
    z[at] = (z[at]! - from[1]) / cell[1];
  }
  const touch = (i: number, j: number, reach: number) => {
    const here = Math.floor(j) * many[0] + Math.floor(i);
    if (reach > high[here]!) high[here] = reach;
  };
  for (let a = 0; a + 2 < count; a += 3) {
    const [b, c] = [a + 1, a + 2];
    // its corners and edges: a wall that stands upright is nothing but an edge from here
    for (const [one, other] of [[a, b], [b, c], [c, a]] as const) {
      const steps = Math.ceil(Math.max(Math.abs(x[other]! - x[one]!), Math.abs(z[other]! - z[one]!)) * 2) || 1;
      for (let step = 0; step < steps; step++) {
        const part = step / steps;
        touch(x[one]! + (x[other]! - x[one]!) * part, z[one]! + (z[other]! - z[one]!) * part, y[one]! + (y[other]! - y[one]!) * part);
      }
    }
    const twice = (x[b]! - x[a]!) * (z[c]! - z[a]!) - (x[c]! - x[a]!) * (z[b]! - z[a]!);
    if (Math.abs(twice) < 1e-6) continue;
    const [first, last] = [Math.ceil(Math.min(x[a]!, x[b]!, x[c]!) - 0.5), Math.floor(Math.max(x[a]!, x[b]!, x[c]!) - 0.5)];
    const [top, foot] = [Math.ceil(Math.min(z[a]!, z[b]!, z[c]!) - 0.5), Math.floor(Math.max(z[a]!, z[b]!, z[c]!) - 0.5)];
    for (let j = top; j <= foot; j++)
      for (let i = first; i <= last; i++) {
        const [px, pz] = [i + 0.5, j + 0.5];
        const u = ((x[c]! - x[b]!) * (pz - z[b]!) - (px - x[b]!) * (z[c]! - z[b]!)) / twice;
        const v = ((x[a]! - x[c]!) * (pz - z[c]!) - (px - x[c]!) * (z[a]! - z[c]!)) / twice;
        if (u < 0 || v < 0 || u + v > 1) continue;
        touch(px, pz, u * y[a]! + v * y[b]! + (1 - u - v) * y[c]!);
      }
  }
  return { right, out: out.clone(), up: up.clone(), cell, from, many, high };
}

/** How high it is here, or what stands instead of nothing. */
export function highAt({ many, from, cell, high }: Field, across: number, along: number, nothing = 0): number {
  const [i, j] = [Math.floor((across - from[0]) / cell[0]), Math.floor((along - from[1]) / cell[1])];
  if (i < 0 || j < 0 || i >= many[0] || j >= many[1]) return nothing;
  return Math.max(nothing, high[j * many[0] + i]!);
}

/** The middle of a square. */
export const middleOf = ({ many, from, cell }: Field, at: number): [number, number] => [from[0] + ((at % many[0]) + 0.5) * cell[0], from[1] + (Math.floor(at / many[0]) + 0.5) * cell[1]];

/** The same field for something this wide: in each square the highest that a round foot of this radius would touch there. */
export function widened(field: Field, radius: number, nothing = 0): Field {
  const { many, cell } = field;
  const near: [number, number][] = [];
  const [wide, deep] = [Math.ceil(radius / cell[0]), Math.ceil(radius / cell[1])];
  for (let j = -deep; j <= deep; j++) for (let i = -wide; i <= wide; i++) if (Math.hypot(i * cell[0], j * cell[1]) <= radius) near.push([i, j]);
  const high = new Float32Array(field.high.length);
  for (let j = 0; j < many[1]; j++)
    for (let i = 0; i < many[0]; i++) {
      let most = nothing;
      for (const [di, dj] of near) {
        const [x, z] = [i + di, j + dj];
        if (x < 0 || z < 0 || x >= many[0] || z >= many[1]) continue;
        const there = field.high[z * many[0] + x]!;
        if (there > most) most = there;
      }
      high[j * many[0] + i] = most;
    }
  return { ...field, high };
}

export interface Pocket {
  /** Its squares. */
  cells: number[];
  /** Its lowest spot, and the height at which water would run out of it. */
  floor: number;
  rim: number;
  /** The middle of it, across and along. */
  middle: [number, number];
  /** In square millimetres. */
  area: number;
}

/**
 * Where water would stand: every hollow at least this deep, the largest first. Water comes in from the edge of the field, and
 * runs over each rim at its lowest spot.
 */
export function pocketsIn(field: Field, deep: number): Pocket[] {
  const { many, high, cell } = field;
  const [wide, long] = many;
  const level = new Float32Array(high.length).fill(Infinity);
  const heights = high.map((one) => Math.max(0, one));
  const heap = new Heap(level);
  for (let at = 0; at < high.length; at++) {
    const [i, j] = [at % wide, Math.floor(at / wide)];
    if (i > 0 && j > 0 && i < wide - 1 && j < long - 1) continue;
    level[at] = heights[at]!;
    heap.push(at);
  }
  const around = (at: number) => {
    const i = at % wide;
    return [i > 0 ? at - 1 : -1, i < wide - 1 ? at + 1 : -1, at - wide, at + wide].filter((one) => one >= 0 && one < level.length);
  };
  for (let at = heap.pop(); at !== undefined; at = heap.pop())
    for (const next of around(at)) {
      if (level[next] !== Infinity) continue;
      level[next] = Math.max(heights[next]!, level[at]!);
      heap.push(next);
    }
  const seen = new Uint8Array(high.length);
  const found: Pocket[] = [];
  for (let start = 0; start < high.length; start++) {
    if (seen[start] || level[start]! - heights[start]! < deep) continue;
    const cells: number[] = [];
    const waiting = [start];
    seen[start] = 1;
    let [floor, rim, x, z] = [Infinity, 0, 0, 0];
    while (waiting.length) {
      const at = waiting.pop()!;
      cells.push(at);
      floor = Math.min(floor, heights[at]!);
      rim = Math.max(rim, level[at]!);
      const [mx, mz] = middleOf(field, at);
      x += mx;
      z += mz;
      for (const next of around(at)) {
        if (seen[next] || level[next]! - heights[next]! < deep) continue;
        seen[next] = 1;
        waiting.push(next);
      }
    }
    found.push({ cells, floor, rim, middle: [x / cells.length, z / cells.length], area: cells.length * cell[0] * cell[1] });
  }
  return found.sort((one, other) => other.area - one.area);
}

/** The lowest first. */
class Heap {
  private readonly all: number[] = [];
  constructor(private readonly level: Float32Array) {}
  push(one: number) {
    const { all, level } = this;
    let at = all.length;
    all.push(one);
    while (at > 0) {
      const above = (at - 1) >> 1;
      if (level[all[above]!]! <= level[one]!) break;
      all[at] = all[above]!;
      at = above;
    }
    all[at] = one;
  }
  pop(): number | undefined {
    const { all, level } = this;
    const first = all[0];
    const last = all.pop();
    if (last === undefined || all.length === 0) return first;
    let at = 0;
    for (;;) {
      let below = 2 * at + 1;
      if (below >= all.length) break;
      if (below + 1 < all.length && level[all[below + 1]!]! < level[all[below]!]!) below++;
      if (level[all[below]!]! >= level[last]!) break;
      all[at] = all[below]!;
      at = below;
    }
    all[at] = last;
    return first;
  }
}

import { Matrix4, Vector3 } from "three";
import type { Mesh } from "../api/types";

/** The piece as a map seen from above: how high it is at every spot. Where there is nothing it says `NOTHING`. */
export interface Relief {
  /** The side of one spot, in mm. */
  spot: number;
  wide: number;
  deep: number;
  /** Where the middle of the first spot is. */
  x: number;
  y: number;
  high: Float32Array;
}

export const NOTHING = -1e6;
/** Around the piece there is this much free ground on the map, in mm. */
const AROUND = 6;

export function reliefOf({ vertices, indices }: Mesh, pose: Matrix4, spot: number): Relief {
  const all = new Float32Array(vertices.length);
  const at = new Vector3();
  let [left, right, front, back] = [Infinity, -Infinity, Infinity, -Infinity];
  for (let from = 0; from < vertices.length; from += 3) {
    at.fromArray(vertices, from).applyMatrix4(pose).toArray(all, from);
    [left, right, front, back] = [Math.min(left, at.x), Math.max(right, at.x), Math.min(front, at.y), Math.max(back, at.y)];
  }
  const [x, y] = [left - AROUND, front - AROUND];
  const [wide, deep] = [Math.ceil((right - left + 2 * AROUND) / spot) + 1, Math.ceil((back - front + 2 * AROUND) / spot) + 1];
  const high = new Float32Array(wide * deep).fill(NOTHING);
  for (let triangle = 0; triangle + 2 < indices.length; triangle += 3) {
    const [a, b, c] = [indices[triangle]! * 3, indices[triangle + 1]! * 3, indices[triangle + 2]! * 3];
    const [ax, ay, bx, by, cx, cy] = [all[a]!, all[a + 1]!, all[b]!, all[b + 1]!, all[c]!, all[c + 1]!];
    const twice = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy);
    if (Math.abs(twice) < 1e-9) continue; // seen from its edge
    const [i0, i1] = [Math.ceil((Math.min(ax, bx, cx) - x) / spot), Math.floor((Math.max(ax, bx, cx) - x) / spot)];
    const [j0, j1] = [Math.ceil((Math.min(ay, by, cy) - y) / spot), Math.floor((Math.max(ay, by, cy) - y) / spot)];
    for (let j = j0; j <= j1; j++) {
      for (let i = i0; i <= i1; i++) {
        const [px, py] = [x + i * spot - cx, y + j * spot - cy];
        const u = ((by - cy) * px + (cx - bx) * py) / twice;
        const v = ((cy - ay) * px + (ax - cx) * py) / twice;
        if (u < -1e-6 || v < -1e-6 || u + v > 1 + 1e-6) continue;
        const z = u * all[a + 2]! + v * all[b + 2]! + (1 - u - v) * all[c + 2]!;
        if (z > high[j * wide + i]!) high[j * wide + i] = z;
      }
    }
  }
  return { spot, wide, deep, x, y, high };
}

export function heightAt({ spot, wide, deep, x, y, high }: Relief, px: number, py: number): number {
  const [i, j] = [Math.round((px - x) / spot), Math.round((py - y) / spot)];
  return i < 0 || j < 0 || i >= wide || j >= deep ? NOTHING : high[j * wide + i]!;
}

/** Joins corners that lie in the same small cube, for searches that look from many sides and need no fine detail. */
export function coarse({ vertices, indices }: Mesh, cube: number): Mesh {
  const known = new Map<string, number>();
  const out: Mesh = { vertices: [], indices: [] };
  const which = new Int32Array(vertices.length / 3);
  for (let from = 0; from < vertices.length; from += 3) {
    const key = `${Math.round(vertices[from]! / cube)},${Math.round(vertices[from + 1]! / cube)},${Math.round(vertices[from + 2]! / cube)}`;
    let index = known.get(key);
    if (index === undefined) {
      index = known.size;
      known.set(key, index);
      out.vertices.push(vertices[from]!, vertices[from + 1]!, vertices[from + 2]!);
    }
    which[from / 3] = index;
  }
  for (let at = 0; at + 2 < indices.length; at += 3) {
    const [a, b, c] = [which[indices[at]!]!, which[indices[at + 1]!]!, which[indices[at + 2]!]!];
    if (a !== b && b !== c && c !== a) out.indices.push(a, b, c);
  }
  return out;
}

/** The highest spot of the map within a rectangle around every spot. */
export function highestAround({ wide, deep, high }: Relief, sideways: number, forward: number): Float32Array {
  const once = sideways ? highestAlong(high, wide, deep, 1, wide, sideways) : high;
  return forward ? highestAlong(once, deep, wide, wide, 1, forward) : once;
}

/** Along rows or along columns. Only what can still be the highest is kept, so a wide window costs no more than a narrow one. */
function highestAlong(from: Float32Array, long: number, many: number, step: number, next: number, reach: number): Float32Array {
  const to = new Float32Array(from.length);
  const kept = new Int32Array(long);
  for (let row = 0; row < many; row++) {
    let [first, last] = [0, 0];
    for (let at = 0; at < long + reach; at++) {
      if (at < long) {
        while (last > first && from[row * next + kept[last - 1]! * step]! <= from[row * next + at * step]!) last--;
        kept[last++] = at;
      }
      const middle = at - reach;
      if (middle < 0) continue;
      while (kept[first]! < middle - reach) first++;
      to[row * next + middle * step] = from[row * next + kept[first]! * step]!;
    }
  }
  return to;
}

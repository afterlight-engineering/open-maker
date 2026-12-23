import type { Mesh } from "../api/types";

/** Where two triangles meet at more than this, an edge is drawn. */
export const EDGE_DEGREES = 28;

/** The triangles of a mesh, and which of them lie side by side. The side `3 * t + i` leads from corner `i` of triangle `t` to its next one. */
export interface Solid {
  indices: ArrayLike<number>;
  /** For each side the one on the other triangle, or -1. */
  across: Int32Array;
}

/** Found in one pass, with a table of our own: a `Map` takes ten times as long, and this happens while a hand is on a slider. */
export function solidOf({ indices, vertices }: Mesh): Solid {
  const sides = indices.length;
  const across = new Int32Array(sides).fill(-1);
  let size = 16;
  while (size < sides * 1.6) size *= 2;
  const slots = new Int32Array(size); // the number of a side and one more; 0 is empty
  const corners = vertices.length / 3;
  for (let side = 0; side < sides; side += 1) {
    const [from, to] = [indices[side]!, indices[side % 3 === 2 ? side - 2 : side + 1]!];
    const [low, high] = from < to ? [from, to] : [to, from];
    let slot = (Math.imul(low, 73856093) ^ Math.imul(high, 19349663) ^ Math.imul(low + corners, 83492791)) & (size - 1);
    for (;;) {
      const kept = slots[slot]! - 1;
      if (kept < 0) {
        slots[slot] = side + 1;
        break;
      }
      const [a, b] = [indices[kept]!, indices[kept % 3 === 2 ? kept - 2 : kept + 1]!];
      if ((a === to && b === from) || (a === from && b === to)) {
        if (across[kept] === -1) {
          across[kept] = side;
          across[side] = kept;
        }
        break;
      }
      slot = (slot + 1) & (size - 1);
    }
  }
  return { indices, across };
}

/** For each triangle its nine coordinates and its normal, three times over. Written into arrays that are there already. */
export function fill(indices: ArrayLike<number>, vertices: ArrayLike<number>, positions: Float32Array, normals: Float32Array): void {
  for (let at = 0; at < indices.length; at += 3) {
    const [a, b, c] = [indices[at]! * 3, indices[at + 1]! * 3, indices[at + 2]! * 3];
    const [ax, ay, az] = [vertices[a]!, vertices[a + 1]!, vertices[a + 2]!];
    const [ux, uy, uz] = [vertices[b]! - ax, vertices[b + 1]! - ay, vertices[b + 2]! - az];
    const [vx, vy, vz] = [vertices[c]! - ax, vertices[c + 1]! - ay, vertices[c + 2]! - az];
    const [nx, ny, nz] = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx];
    const long = Math.sqrt(nx * nx + ny * ny + nz * nz) || 1;
    const to = at * 3;
    positions[to] = ax;
    positions[to + 1] = ay;
    positions[to + 2] = az;
    positions[to + 3] = ax + ux;
    positions[to + 4] = ay + uy;
    positions[to + 5] = az + uz;
    positions[to + 6] = ax + vx;
    positions[to + 7] = ay + vy;
    positions[to + 8] = az + vz;
    for (let corner = 0; corner < 9; corner += 3) {
      normals[to + corner] = nx / long;
      normals[to + corner + 1] = ny / long;
      normals[to + corner + 2] = nz / long;
    }
  }
}

/** The sides that are drawn as lines, each once: where the shape bends sharply, and where it is open. */
export function sharpSides({ across }: Solid, normals: Float32Array, degrees = EDGE_DEGREES): Int32Array {
  const least = Math.cos((degrees * Math.PI) / 180);
  const found: number[] = [];
  for (let side = 0; side < across.length; side += 1) {
    const other = across[side]!;
    if (other >= 0 && other < side) continue;
    if (other >= 0) {
      const [a, b] = [((side / 3) | 0) * 9, ((other / 3) | 0) * 9];
      if (normals[a]! * normals[b]! + normals[a + 1]! * normals[b + 1]! + normals[a + 2]! * normals[b + 2]! > least) continue;
    }
    found.push(side);
  }
  return Int32Array.from(found);
}

/** Both ends of each of these sides. */
export function ends(sides: Int32Array, indices: ArrayLike<number>, vertices: ArrayLike<number>, into: Float32Array<ArrayBuffer> = new Float32Array(sides.length * 6)): Float32Array<ArrayBuffer> {
  sides.forEach((side, at) => {
    const [from, to] = [indices[side]! * 3, indices[side % 3 === 2 ? side - 2 : side + 1]! * 3];
    for (let axis = 0; axis < 3; axis += 1) {
      into[at * 6 + axis] = vertices[from + axis]!;
      into[at * 6 + axis + 3] = vertices[to + axis]!;
    }
  });
  return into;
}

import type { Mesh } from "../api/types";

/** Millimetres, in the design's own frame: x to the right, y away from us, z up. */
export type Point = readonly [number, number, number];

/** What a closed shape is, whatever it is made of. */
export interface Mass {
  /** mm³ */
  volume: number;
  /** mm² */
  area: number;
  /** The middle of all that is inside. */
  centre: Point;
  /** The middle of its surface alone: a print has most of its plastic there. */
  skin: Point;
  /** How far it reaches out from its middle: the mean of x·x, x·y, x·z, y·y, y·z and z·z, in mm². A fall is slow when this is large. */
  spread: readonly [number, number, number, number, number, number];
}

const known = new WeakMap<Mesh, Mass>();

/** Reckoned once for each mesh, by adding up a small pyramid under every triangle. */
export function massOf(mesh: Mesh): Mass {
  const before = known.get(mesh);
  if (before) return before;
  const mass = reckon(mesh);
  known.set(mesh, mass);
  return mass;
}

function reckon({ vertices, indices }: Mesh): Mass {
  // All tips meet in the first corner of the mesh and not in the origin, which may be far away and would cost digits.
  const [ox, oy, oz] = [vertices[0] ?? 0, vertices[1] ?? 0, vertices[2] ?? 0];
  let [volume, area] = [0, 0];
  const [inside, skin, second] = [[0, 0, 0], [0, 0, 0], [0, 0, 0, 0, 0, 0]];
  const [a, b, c] = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for (let at = 0; at + 2 < indices.length; at += 3) {
    [a, b, c].forEach((corner, which) => {
      const from = indices[at + which]! * 3;
      corner[0] = vertices[from]! - ox;
      corner[1] = vertices[from + 1]! - oy;
      corner[2] = vertices[from + 2]! - oz;
    });
    const [ux, uy, uz, vx, vy, vz] = [b[0]! - a[0]!, b[1]! - a[1]!, b[2]! - a[2]!, c[0]! - a[0]!, c[1]! - a[1]!, c[2]! - a[2]!];
    const [nx, ny, nz] = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx];
    const part = (a[0]! * nx + a[1]! * ny + a[2]! * nz) / 6;
    const face = Math.hypot(nx, ny, nz) / 2;
    volume += part;
    area += face;
    const sum = [a[0]! + b[0]! + c[0]!, a[1]! + b[1]! + c[1]!, a[2]! + b[2]! + c[2]!];
    for (let i = 0, slot = 0; i < 3; i++) {
      inside[i]! += (part * sum[i]!) / 4;
      skin[i]! += (face * sum[i]!) / 3;
      for (let j = i; j < 3; j++, slot++) second[slot]! += (part * (sum[i]! * sum[j]! + a[i]! * a[j]! + b[i]! * b[j]! + c[i]! * c[j]!)) / 20;
    }
  }
  if (Math.abs(volume) < 1e-9 || area < 1e-9) return { volume: 0, area, centre: [ox, oy, oz], skin: [ox, oy, oz], spread: [0, 0, 0, 0, 0, 0] };
  // A mesh that is inside out has everything below zero, which cancels here.
  const [mx, my, mz] = [inside[0]! / volume, inside[1]! / volume, inside[2]! / volume];
  const spread = [second[0]! / volume - mx * mx, second[1]! / volume - mx * my, second[2]! / volume - mx * mz, second[3]! / volume - my * my, second[4]! / volume - my * mz, second[5]! / volume - mz * mz] as const;
  return {
    volume: Math.abs(volume),
    area,
    centre: [ox + mx, oy + my, oz + mz],
    skin: [ox + skin[0]! / area, oy + skin[1]! / area, oz + skin[2]! / area],
    spread,
  };
}

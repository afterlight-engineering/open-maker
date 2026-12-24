import { Vector3 } from "three";
import type { Mesh } from "../api/types";
import { beginnings, posesOf } from "../parts/pose";

/** The parts of a design, each for itself, with the joints as somebody left them. A design in one part is one piece. */
export function piecesOf(mesh: Mesh, bent: readonly number[]): Mesh[] {
  const parts = mesh.parts ?? [];
  if (parts.length < 2) return [mesh];
  const poses = posesOf(parts, undefined, 0, [], [...bent]);
  const begins = beginnings(parts);
  return parts.map(({ triangles }, part) => {
    const known = new Map<number, number>();
    const piece: Mesh = { vertices: [], indices: [] };
    for (const corner of mesh.indices.slice(begins[part]! * 3, (begins[part]! + triangles) * 3)) {
      if (!known.has(corner)) {
        known.set(corner, known.size);
        piece.vertices.push(...new Vector3().fromArray(mesh.vertices, corner * 3).applyMatrix4(poses[part]!).toArray());
      }
      piece.indices.push(known.get(corner)!);
    }
    return piece;
  });
}

/** All of them as one, which is how they are pushed. */
export function asOne(pieces: Mesh[]): Mesh {
  if (pieces.length === 1) return pieces[0]!;
  const whole: Mesh = { vertices: [], indices: [] };
  for (const { vertices, indices } of pieces) {
    const from = whole.vertices.length / 3;
    for (const value of vertices) whole.vertices.push(value);
    for (const corner of indices) whole.indices.push(corner + from);
  }
  return whole;
}

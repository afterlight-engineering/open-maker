import { BufferAttribute, BufferGeometry, Color } from "three";
import { lit } from "../filaments/lit";
import type { Paint } from "../filaments/look";
import type { Parts } from "../parts";
import { shade } from "../parts/pose";
import type { PartGeometry } from "./geometry";

/** Only for a row of stationary parts while the count slider is active.
 * Keep the separate meshes for poses, selection, per-part paint and transparency. */
export function plainRow(parts: Pick<Parts, "hidden" | "lit" | "moved" | "walk" | "open" | "apart" | "joints">, paint: Paint) {
  return !parts.hidden.size && parts.lit === null && !parts.moved && !parts.walk && !parts.open.size &&
    !parts.apart && !parts.joints.length && !paint.parts && paint.hexes.length === 1 && paint.finish !== "clear" && paint.finish !== "glow";
}

/** A single draw requires an unindexed flat surface with stationary parts in
 * complete triangle ranges. Bound the temporary colour buffer to 360 kB. */
export function stationary({ surface, parts }: Pick<PartGeometry, "surface" | "parts">) {
  const count = surface.getAttribute("position").count;
  if (surface.index || !count || count > 30_000) return false;
  let end = 0;
  for (const part of parts) {
    if (part.opens || part.bends || part.on || !Number.isSafeInteger(part.triangles) || part.triangles < 1) return false;
    end += part.triangles * 3;
  }
  return end === count;
}

/** In a flat surface each triangle owns its corners. Preserve the individual
 * shades in a single submission without changing any shared mesh attributes. */
export function countSurface({ surface, parts }: Pick<PartGeometry, "surface" | "parts">, hex: string) {
  const colours = new Float32Array(surface.getAttribute("position").count * 3);
  let end = 0;
  for (const [at, part] of parts.entries()) {
    const colour = new Color(lit(shade(hex, at)));
    const next = end + 9 * part.triangles;
    for (; end < next; end += 3) colour.toArray(colours, end);
  }
  const row = new BufferGeometry();
  row.setAttribute("color", new BufferAttribute(colours, 3));
  for (const name of ["position", "normal"]) row.setAttribute(name, surface.getAttribute(name));
  return row;
}

/** A click can arrive between pointer-up and the exact replacement. The
 * temporary batch keeps the original triangle order and part boundaries. */
export function rowPart(parts: PartGeometry["parts"], triangle: number | null | undefined) {
  if (triangle == null || !Number.isSafeInteger(triangle) || triangle < 0) return null;
  let end = 0;
  for (const [at, part] of parts.entries()) {
    end += part.triangles;
    if (triangle < end) return at;
  }
  return null;
}

import { Plane, Vector3, type Box3 } from "three";
import type { PartGeometry } from "./geometry";

export type CutAxis = "x" | "y" | "z";

export interface CutThrough {
  axis: CutAxis;
  /** How far through it, from 0 to 1. */
  at: number;
  /** The other half stays. */
  turned?: boolean;
}

/** Nearly at its end there would be nothing left to see, or nothing cut. */
export const ENDS = [0.02, 0.98] as const;
const inside = (at: number) => Math.min(ENDS[1], Math.max(ENDS[0], at));

/** Where it goes through, in the design's own millimetres. */
export const placeOf = ({ axis, at }: CutThrough, box: Box3) => box.min[axis] + (box.max[axis] - box.min[axis]) * at;
/** How deep that is, from the left, from the front or from below. */
export const deepOf = (cut: CutThrough, box: Box3) => placeOf(cut, box) - box.min[cut.axis];
export const movedTo = (cut: CutThrough, box: Box3, place: number): CutThrough => ({ ...cut, at: inside((place - box.min[cut.axis]) / (box.max[cut.axis] - box.min[cut.axis] || 1)) });

/** The plane between what stays and what is taken away, as the picture needs it: there Z points up as Y, and Y goes away from us. */
export function planeOf(cut: CutThrough, { box, offset }: Pick<PartGeometry, "box" | "offset">): Plane {
  const at = placeOf(cut, box) + offset[cut.axis];
  const facing = { x: new Vector3(-1, 0, 0), y: new Vector3(0, 0, -1), z: new Vector3(0, -1, 0) }[cut.axis];
  const plane = new Plane(facing, cut.axis === "y" ? -at : at);
  return cut.turned ? plane.negate() : plane;
}

/** Where its handle stands: on the frame, where nothing is in the way. And the frame around the design. */
export function frameOf(cut: CutThrough, { min, max }: Box3): { handle: Vector3; corners: Vector3[] } {
  const gap = Math.max(max.x - min.x, max.y - min.y, max.z - min.z) * 0.05 + 1.5;
  const [low, high] = [min.clone().subScalar(gap), max.clone().addScalar(gap)];
  low.z = min.z;
  const place = placeOf(cut, { min, max } as Box3);
  const middle = min.clone().add(max).multiplyScalar(0.5);
  if (cut.axis === "x") return { handle: new Vector3(place, middle.y, high.z), corners: [[low.y, low.z], [high.y, low.z], [high.y, high.z], [low.y, high.z], [low.y, low.z]].map(([y, z]) => new Vector3(place, y, z)) };
  if (cut.axis === "y") return { handle: new Vector3(middle.x, place, high.z), corners: [[low.x, low.z], [high.x, low.z], [high.x, high.z], [low.x, high.z], [low.x, low.z]].map(([x, z]) => new Vector3(x, place, z)) };
  return { handle: new Vector3(high.x, middle.y, place), corners: [[low.x, low.y], [high.x, low.y], [high.x, high.y], [low.x, high.y], [low.x, low.y]].map(([x, y]) => new Vector3(x, y, place)) };
}

/**
 * How many millimetres the hand went along the arrow. `step` is where one millimetre leads on the screen. When one looks along the
 * arrow that is nowhere, and then up and down count.
 */
export function along([dx, dy]: readonly [number, number], [sx, sy]: readonly [number, number], perMm: number): number {
  const square = sx * sx + sy * sy;
  if (square < (perMm * 0.2) ** 2) return -dy / perMm;
  return (dx * sx + dy * sy) / square;
}

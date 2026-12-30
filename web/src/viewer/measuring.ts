import type { Vector3 } from "three";
import { number } from "../lib/words";
import type { Pointed, Screen } from "./pick";

/** One end of a measurement: in the design's own millimetres, and where it was seen in the room, to draw it there. */
export interface End {
  at: Vector3;
  seen: Vector3;
}

/** So near to the end of an edge, in points of the screen, the end is meant. */
const NEAR_END = 12;

/**
 * The point that a press means: the middle of a hole at the depth where it was pressed, the end of an edge when the press is near it,
 * and otherwise the place itself. In the design's own millimetres, like the features.
 */
export function pointOf({ feature, point }: Pointed, screen: Screen | null, x: number, y: number): Vector3 {
  if (feature.kind === "hole" && feature.circle) {
    const { middle, axis } = feature.circle;
    return middle.clone().addScaledVector(axis, point.clone().sub(middle).dot(axis));
  }
  if (feature.kind === "edge" && !feature.closed && screen) {
    let nearest = NEAR_END;
    for (const end of [feature.line[0]!, feature.line.at(-1)!]) {
      const [across, down] = screen(end);
      const distance = Math.hypot(across - x, down - y);
      if (distance < nearest) {
        point = end;
        nearest = distance;
      }
    }
  }
  return point.clone();
}

/** After two ends, the next press begins a new measurement. */
export const added = (ends: End[], end: End): End[] => (ends.length === 1 ? [ends[0]!, end] : [end]);

export interface Apart {
  long: number;
  across: number;
  deep: number;
  high: number;
}

/** How far apart, straight, and along each of the design's directions. */
export function apart(from: Vector3, to: Vector3): Apart {
  return { long: from.distanceTo(to), across: Math.abs(to.x - from.x), deep: Math.abs(to.y - from.y), high: Math.abs(to.z - from.z) };
}

/** 38.25 is 38.3, 12.0 is 12. */
export const mm = (value: number) => number(Number(value.toFixed(1)));

/** What the bar says while somebody measures. */
export function saysOf(ends: End[]): string {
  if (ends.length === 0) return "Press two points on the design. Snap to hole centres or edge ends.";
  if (ends.length === 1) return "And now the second point.";
  const { long, across, deep, high } = apart(ends[0]!.at, ends[1]!.at);
  return `${mm(long)} mm apart: ${mm(across)} across, ${mm(deep)} deep, ${mm(high)} high.`;
}

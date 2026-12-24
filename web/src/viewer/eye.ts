import type { Vector3 } from "three";

/** From where somebody looks at the design: also what stands in its place for a while has to begin there. */
export interface Eye {
  position: Vector3;
  target: Vector3;
  /** How wide it sees, in degrees from top to bottom. */
  field: number;
  /** So far the picture is moved, in points: its middle lies in the middle of what is free. */
  aside: { x: number; y: number };
}

let ask: () => Eye | null = () => null;

/** The view says how one finds out. What comes back takes that away again. */
export function seenBy(one: () => Eye | null) {
  ask = one;
  return () => void (ask = ask === one ? () => null : ask);
}

export const eyeNow = () => ask();

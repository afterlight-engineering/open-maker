import { Vector3 } from "three";

/** How far the parts are spread, for an eye that has to see all of them. */
export interface Spread {
  /** So many times as far away as from the design when it is together. */
  far: number;
  /** Where the middle has gone, in the picture's own directions: Y up. */
  shift: Vector3;
  /** While a part comes in from a side: that side, in the picture's own directions. The eye turns to it when it doesn't see it. */
  faces?: Vector3 | null;
}

export const together = (): Spread => ({ far: 1, shift: new Vector3() });

/** The eye sees a side as long as that side faces it at all: from less than 90° around. Behind it, it doesn't. */
const SEES = 0;
/** Then it turns until it looks at it from this far around, so that the side and the front are both seen: 35°. */
const TURNS_TO = (35 * Math.PI) / 180;
/** About how long a turn takes, in seconds. */
const TURN_SECONDS = 0.35;

/**
 * Turns the eye about the upright through `at` a little further towards the side that `faces`, when it doesn't see that side.
 * True while it turns. `still`: at once. It turns back by itself never: where somebody is brought, they stay.
 */
export function turned(at: Vector3, eye: Vector3, faces: Vector3, passed: number, still = false): boolean {
  const looks = new Vector3(eye.x - at.x, 0, eye.z - at.z);
  const side = new Vector3(faces.x, 0, faces.z);
  if (looks.lengthSq() < 1e-9 || side.lengthSq() < 1e-9) return false;
  looks.normalize();
  side.normalize();
  const angle = Math.acos(Math.min(1, Math.max(-1, looks.dot(side))));
  if (looks.dot(side) >= SEES && !turning.has(eye)) return false;
  const left = angle - TURNS_TO;
  if (left <= 0.005) {
    turning.delete(eye);
    return false;
  }
  turning.add(eye);
  const way = Math.sign(looks.x * side.z - looks.z * side.x) || 1; // which way round is shorter: the upright part of looks × side
  const by = still ? left : Math.max(Math.min(left, 0.01), left * (1 - Math.exp(-Math.min(passed, 0.05) / TURN_SECONDS)));
  eye.sub(at).applyAxisAngle(UP, -way * by).add(at);
  return true;
}

const UP = new Vector3(0, 1, 0);
/** The eyes that have begun to turn, and go on until they look from TURNS_TO. */
const turning = new WeakSet<Vector3>();

/**
 * The eye steps back as far as the parts spread, and forward again. Whoever looks from the side or from close by goes on looking
 * from there. `looks` are pairs of what is looked at and from where: the camera now, and where it may be flying to.
 */
export function follow(done: { current: Spread }, spread: Spread, looks: [Vector3, Vector3][]): boolean {
  const before = done.current;
  if (before === spread) return false;
  for (const [at, eye] of looks) {
    eye.sub(at).multiplyScalar(spread.far / before.far);
    at.add(spread.shift).sub(before.shift);
    eye.add(at);
  }
  done.current = spread;
  return true;
}

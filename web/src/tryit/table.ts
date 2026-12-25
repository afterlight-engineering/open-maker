import { Matrix3, Matrix4, Quaternion, Vector3 } from "three";
import { stands, type Body, type Flat, type Ground } from "./tip";

/**
 * What happens on the table when a hand takes the piece and pushes. It is one stiff body on a level ground. Only its outermost corners can
 * touch that ground, so no physics package is needed: each corner that does is held up, and holds on by friction, as strongly as it takes
 * and no more. All of it is reckoned for one gram, because weight changes nothing in how a thing falls.
 *
 * Millimetres, seconds, z up, the ground at z = 0. Forces are counted in weights of the piece.
 */

/** Slower than in life, where a fall takes a third of a second and nobody sees how. */
export const PACE = 0.6;
const GRAVITY = 9810;
const STEP = 1 / 500;
/** So often the corners agree with each other in each step, and so many of them are asked: those that lie furthest out. */
const ROUNDS = 12;
const ASKED = 24;
/** A hand holds softly: it pulls with the whole weight when it is so far ahead, in shares of the size of the piece, and never more than `STRONG`. */
const SOFT = 0.15;
const STRONG = 3;
/** Air slows it, per second, and small bumps end what only rolls, in radians per second². */
const AIR = 1.2;
const BUMPS = 2.5;
/** Nobody sees it move any more, in mm per second at its outermost corner. */
const STILL = 4;
/** What is round trembles for ever on its many small sides, faster than that and without getting anywhere: so far at most, in shares of its size, and for so many seconds. */
const TREMBLES = 0.05;
const ON_THE_SPOT = 0.6;
/** So long after the hand let go everything lies, in seconds. What still moves then does so only in these sums, and to draw it wears the battery. */
const ENOUGH = 5;

/** `on` is the spot that it holds, on the piece as it stood at first. `to` is where it wants to have it. It only pulls level. */
export interface Hand {
  on: Vector3;
  to: Flat;
  strong?: number;
}

interface Touching {
  at: number;
  gap: number;
  /** For up, right and away: how a push there turns the piece, how much that changes its turning, and how heavy it feels. */
  ways: { arm: Vector3; turns: Vector3; mass: number }[];
}

const AXES = [new Vector3(0, 0, 1), new Vector3(1, 0, 0), new Vector3(0, 1, 0)] as const;

export function onTable(body: Body, { friction }: Ground) {
  const middle = new Vector3(...body.centre);
  const corners = body.corners.map((corner) => new Vector3(...corner).sub(middle));
  const reach = Math.max(1, ...corners.map((corner) => corner.length()));
  const [xx, xy, xz, yy, yz, zz] = body.spread as [number, number, number, number, number, number];
  const light = new Matrix3().set(yy + zz + 1, -xy, -xz, -xy, xx + zz + 1, -yz, -xz, -yz, xx + yy + 1).invert();
  const stiff = GRAVITY / (SOFT * reach);
  /** Half as wide as it is where it is narrowest, seen from above. */
  const narrow = Math.min(...Array.from({ length: 12 }, (_, way) => Math.max(...corners.map(({ x, y }) => Math.abs(x * Math.cos((way * Math.PI) / 12) + y * Math.sin((way * Math.PI) / 12))))));

  const at = middle.clone();
  const turn = new Quaternion();
  const [speed, spin, pull] = [new Vector3(), new Vector3(), new Vector3()];
  /** How strongly each corner was held in the last step: up, right and away. From there the next one begins. */
  let held = new Float64Array(corners.length * 3);
  let quiet = stands(body) ? 1 : 0; // seconds without any movement
  let alone = 0; // seconds without a hand
  const spot = { at: at.clone(), turn: turn.clone(), for: 0 }; // where it has been for so many seconds
  const comeHere = () => void (spot.at.copy(at), spot.turn.copy(turn), (spot.for = 0));

  function step(hand: Hand | null) {
    const turned = new Matrix3().setFromMatrix4(new Matrix4().makeRotationFromQuaternion(turn));
    const eased = turned.clone().multiply(light).multiply(turned.clone().transpose());
    speed.z -= GRAVITY * STEP;
    pull.set(0, 0, 0);
    if (hand) {
      const from = hand.on.clone().sub(middle).applyQuaternion(turn);
      const moves = spin.clone().cross(from).add(speed);
      pull.set(hand.to[0] - at.x - from.x, hand.to[1] - at.y - from.y, 0).multiplyScalar(stiff).addScaledVector(moves, -2 * Math.sqrt(stiff)).setZ(0).clampLength(0, (hand.strong ?? STRONG) * GRAVITY);
      speed.addScaledVector(pull, STEP);
      // In the picture one takes it by the side that one sees. Pushed from there it doesn't twist, as if the hand came from behind it, but a long one that is taken near its end does.
      const twists = from.cross(pull);
      const beside = Math.abs(twists.z) / (pull.length() || 1);
      twists.z *= Math.min(1, Math.max(0, beside / narrow - 1));
      spin.add(twists.multiplyScalar(STEP).applyMatrix3(eased));
    }
    const near = touching(turned, eased);
    const before = held;
    held = new Float64Array(before.length);
    const give = ({ ways }: Touching, axis: 0 | 1 | 2, much: number) => {
      speed.addScaledVector(AXES[axis], much);
      spin.addScaledVector(ways[axis]!.turns, much);
    };
    const wants = ({ at, ways }: Touching, axis: 0 | 1 | 2, may = 0) => held[at * 3 + axis]! - (speed.dot(AXES[axis]) + spin.dot(ways[axis]!.arm) + may) * ways[axis]!.mass;
    for (const one of near) for (const axis of [0, 1, 2] as const) give(one, axis, (held[one.at * 3 + axis] = before[one.at * 3 + axis]!));
    for (let round = 0; round < ROUNDS; round++) {
      for (const one of near) {
        const slot = one.at * 3;
        const up = Math.max(0, wants(one, 0, one.gap / STEP));
        give(one, 0, up - held[slot]!);
        held[slot] = up;
        const [x, y] = [wants(one, 1), wants(one, 2)];
        const share = up > 0 ? Math.min(1, (friction * up) / (Math.hypot(x, y) || 1e-9)) : 0;
        give(one, 1, x * share - held[slot + 1]!);
        give(one, 2, y * share - held[slot + 2]!);
        [held[slot + 1], held[slot + 2]] = [x * share, y * share];
      }
    }
    if (!hand) {
      speed.multiplyScalar(1 - AIR * STEP);
      spin.multiplyScalar(Math.max(0, 1 - (AIR + BUMPS / (spin.length() || 1)) * STEP));
    }
    at.addScaledVector(speed, STEP);
    const angle = spin.length() * STEP;
    if (angle > 0) turn.premultiply(new Quaternion().setFromAxisAngle(spin.clone().normalize(), angle)).normalize();
    at.z -= Math.min(0, lowest());
    const moves = Math.max(speed.length(), spin.length() * reach);
    quiet = hand || moves > STILL ? 0 : quiet + STEP;
    alone = hand ? 0 : alone + STEP;
    spot.for += STEP;
    if (hand || at.distanceTo(spot.at) + turn.angleTo(spot.turn) * reach > TREMBLES * reach) comeHere();
  }

  /** The corners that can reach the ground within this step. Of many, those that lie furthest out: the others would only say the same. */
  function touching(turned: Matrix3, eased: Matrix3): Touching[] {
    const within = 1 + (Math.abs(speed.z) + spin.length() * reach) * STEP;
    const high = highOf();
    let near: { index: number; gap: number; from: Vector3 }[] = [];
    corners.forEach((corner, index) => {
      const gap = high(corner);
      if (gap < within) near.push({ index, gap: Math.max(0, gap), from: corner.clone().applyMatrix3(turned) });
    });
    if (near.length > ASKED) {
      const furthest = new Set<(typeof near)[number]>();
      for (let way = 0; way < ASKED; way++) {
        const [x, y] = [Math.cos((2 * Math.PI * way) / ASKED), Math.sin((2 * Math.PI * way) / ASKED)];
        const out = ({ from, gap }: (typeof near)[number]) => from.x * x + from.y * y - 100 * gap;
        furthest.add(near.reduce((best, one) => (out(one) > out(best) ? one : best)));
      }
      near = [...furthest];
    }
    return near.map(({ index, gap, from }) => ({
      at: index,
      gap,
      ways: AXES.map((axis) => {
        const arm = from.clone().cross(axis);
        const turns = arm.clone().applyMatrix3(eased);
        return { arm, turns, mass: 1 / (1 + arm.dot(turns)) };
      }),
    }));
  }

  /** How high a corner is now. Only this is asked of all of them, so it is written out: the last row of the rotation. */
  function highOf() {
    const { x, y, z, w } = turn;
    const [a, b, c, high] = [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), at.z];
    return (corner: Vector3) => corner.x * a + corner.y * b + corner.z * c + high;
  }
  const lowest = () => {
    const high = highOf();
    return corners.reduce((least, corner) => Math.min(least, high(corner)), Infinity);
  };

  let left = 0;
  return {
    /** From its middle to its outermost corner, in mm. */
    reach,
    /** So far ahead is a hand that pulls with so many times the weight. */
    ahead: (times: number) => times * SOFT * reach,
    /** The next `seconds`. */
    go(seconds: number, hand: Hand | null) {
      for (left += seconds; left >= STEP; left -= STEP) step(hand);
    },
    /** Nothing moves any more. */
    get rests() {
      return quiet > 0.2 || spot.for > ON_THE_SPOT || alone > ENOUGH;
    },
    /** With so many times its weight the hand pulls right now, and which way. */
    get pull(): Flat {
      return [pull.x / GRAVITY, pull.y / GRAVITY];
    },
    /** How far it leans, how far it has turned on the spot, and how far away it is, in radians and mm. */
    get moved() {
      const up = new Vector3(0, 0, 1).applyQuaternion(turn);
      const right = new Vector3(1, 0, 0).applyQuaternion(turn);
      return { leans: Math.acos(Math.min(1, up.z)), turned: Math.atan2(right.y, right.x), way: [at.x - middle.x, at.y - middle.y] as Flat };
    },
    /** From how it stood at first to how it is now. */
    pose: () => new Matrix4().makeRotationFromQuaternion(turn).setPosition(at).multiply(new Matrix4().makeTranslation(-middle.x, -middle.y, -middle.z)),
    /** On the way back to how it stood: all of it at 0, and nothing left at 1. It never goes through the ground. */
    back(share: number, from: { at: Vector3; turn: Quaternion }) {
      turn.copy(from.turn).slerp(new Quaternion(), share);
      at.copy(from.at).lerp(middle, share);
      at.z -= Math.min(0, lowest());
      for (const one of [speed, spin, pull]) one.set(0, 0, 0);
      held.fill(0);
      [quiet, alone] = [stands(body) ? 1 : 0, 0];
      comeHere();
    },
    here: () => ({ at: at.clone(), turn: turn.clone() }),
  };
}

export type Table = ReturnType<typeof onTable>;

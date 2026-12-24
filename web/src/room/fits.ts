import { Matrix4, Quaternion, Vector3 } from "three";
import { feel, highAt, middleOf, pocketsIn, widened, type Field, type Pocket } from "./feel";

/**
 * Where a thing goes in a design, or on it, so that it rests there and nothing runs through anything. All of it is measured on
 * the design's own triangles; whatever does not fit is left out.
 */

/** Where a thing stands, and how it is turned. Its own foot is at 0, and it stands along Y. */
export interface Pose {
  at: Vector3;
  turn: Quaternion;
}

const UP = new Vector3(0, 1, 0);
const FRONT = new Vector3(0, 0, 1);
const degrees = (many: number) => (many * Math.PI) / 180;

/** Seen from above. Nearly everything begins with this one, so it is measured once for each design. */
const seen = new WeakMap<Float32Array, Field>();
export function above(spots: Float32Array): Field {
  const field = seen.get(spots) ?? feel(spots, UP, FRONT);
  seen.set(spots, field);
  return field;
}

/* Sticks: pens, pencils, a toothbrush */

export interface Stick {
  radius: number;
  long: number;
}
/** A stick is held by a hollow at least this deep. */
const HOLDS = 24;
/** And stands at most this far from upright. */
const LEANS = 38;

/**
 * Puts sticks into the hollows of a design: upright where it is narrow, and leaning on the rim in a cup. As many as there is
 * place for, and never one through another.
 */
export function standSticks(spots: Float32Array, sticks: Stick[]): (Pose | null)[] {
  const field = above(spots);
  const taken: { foot: Vector3; top: Vector3; radius: number; pocket: string }[] = [];
  return sticks.map((stick, number) => {
    const wide = widened(field, stick.radius + 0.4);
    const pockets = pocketsIn(wide, HOLDS);
    // each narrow hole gets one, and a cup gets the rest
    const used = (pocket: Pocket) => taken.filter((one) => one.pocket === name(pocket)).length;
    const free = pockets.filter((pocket) => used(pocket) === 0 || pocket.area > 120).sort((one, other) => used(one) * 900 - one.area - (used(other) * 900 - other.area));
    for (const pocket of free) {
      const pose = stands(wide, pocket, stick, number, taken);
      if (!pose) continue;
      taken.push({ foot: pose.at, top: new Vector3(0, stick.long, 0).applyQuaternion(pose.turn).add(pose.at), radius: stick.radius, pocket: name(pocket) });
      return pose;
    }
    return null;
  });
}
const name = ({ middle }: Pocket) => `${Math.round(middle[0] / 6)}|${Math.round(middle[1] / 6)}`;

function stands(field: Field, pocket: Pocket, stick: Stick, number: number, taken: { foot: Vector3; top: Vector3; radius: number }[]): Pose | null {
  const [x, z] = pocket.middle;
  const low = pocket.cells.filter((cell) => field.high[cell]! < pocket.floor + 2);
  const wide = Math.sqrt(pocket.area);
  let best: { pose: Pose; held: number } | null = null;
  // each looks for its own side first, a third of a turn on from the one before
  for (let turned = 0; turned < 9; turned++) {
    const way = degrees(-62 + number * 137 + turned * 40);
    const lean = new Vector3(Math.cos(way), 0, Math.sin(way));
    // its foot stands on the far side, or nearer, and it leans over to this one
    for (const back of [-0.6, -0.25, 0.1]) {
      let foot = low[0]!;
      let least = Infinity;
      for (const cell of low) {
        const [a, b] = middleOf(field, cell);
        const far = Math.hypot(a - x - lean.x * back * wide, b - z - lean.z * back * wide);
        if (far < least) [least, foot] = [far, cell];
      }
      const leaning = fallsOn(field, foot, lean, stick);
      if (!leaning || leaning.held < 0.28) continue;
      const top = new Vector3(0, stick.long, 0).applyQuaternion(leaning.pose.turn).add(leaning.pose.at);
      if (taken.some((one) => between(one.foot, one.top, leaning.pose.at, top) < one.radius + stick.radius + 0.6)) continue;
      const held = leaning.held - turned * 0.05;
      if (!best || held > best.held) best = { pose: leaning.pose, held };
    }
  }
  return best?.pose ?? null;
}

/** How a stick with its foot here leans this way, once something holds it: and at which part of its length that is. */
function fallsOn(field: Field, foot: number, lean: Vector3, { radius, long }: Stick): { pose: Pose; held: number } | null {
  const [a, b] = middleOf(field, foot);
  let pose: Pose | null = null;
  for (let angle = 0; angle <= LEANS; angle += 0.75) {
    const [sin, cos] = [Math.sin(degrees(angle)), Math.cos(degrees(angle))];
    const at = new Vector3(a, field.high[foot]! + radius * sin + 0.1, b);
    const along = lean.clone().multiplyScalar(sin).setY(cos);
    for (let far = 1; far < long; far += 1.5)
      if (highAt(field, a + along.x * far, b + along.z * far) > at.y + along.y * far - radius * sin) return pose && { pose, held: far / long };
    pose = { at, turn: new Quaternion().setFromUnitVectors(UP, along) };
  }
  return null; // nothing holds it
}

/** The least distance between two straight lines from a to b and from c to d. */
export function between(a: Vector3, b: Vector3, c: Vector3, d: Vector3): number {
  const [u, v, w] = [b.clone().sub(a), d.clone().sub(c), a.clone().sub(c)];
  const [uu, uv, vv, uw, vw] = [u.dot(u), u.dot(v), v.dot(v), u.dot(w), v.dot(w)];
  const under = uu * vv - uv * uv;
  const part = (n: number) => Math.min(1, Math.max(0, n));
  let s = under < 1e-6 ? 0 : part((uv * vw - vv * uw) / under);
  const t = part((uv * s + vw) / vv);
  s = part((uv * t - uw) / uu);
  return w.addScaledVector(u, s).addScaledVector(v, -t).length();
}

/* A phone, and whatever else is flat and leans back */

export interface Slab {
  wide: number;
  high: number;
  deep: number;
}

/**
 * Leans a phone in a stand: its foot in the slot, its back against what is behind it. It is felt along the phone itself, from
 * several sides and at every angle, so a slot that leans back is found too. `turned`: by how much the design has to turn to
 * show the phone's face.
 */
export function leanSlab(spots: Float32Array, slab: Slab): (Pose & { turned: number }) | null {
  let best: { score: number; way: number; found: Leaning } | null = null;
  for (const way of [0, 2, 1, 3]) {
    for (const angle of [12, 20, 28, 36]) {
      const found = leaning(spots, slab, way, angle, COARSE);
      if (!found) continue;
      const score = found.back * Math.min(1, found.rest / 60) + 0.3 * found.lip - found.foot / 220 - Math.abs(found.aside) / 200 - (way ? 0.06 : 0);
      if (!best || score > best.score) best = { score, way, found };
    }
    if (best && best.score > 0.75) break; // it could hardly be better
  }
  if (!best) return null;
  const { way, found } = best;
  // now closer, and it falls back until something holds it
  let last: Leaning | null = null;
  for (let angle = Math.max(4, found.angle - 7); angle < found.angle + 12; angle++) {
    const next = leaning(spots, slab, way, angle, FINE);
    if (!next || next.foot > found.foot + 4 || Math.abs(next.aside - found.aside) > 8) {
      if (last && last.angle >= found.angle) break;
      continue;
    }
    last = next;
  }
  last ??= leaning(spots, slab, way, found.angle, FINE);
  return last && { ...last.pose, turned: (-way * Math.PI) / 2 };
}
/** The squares it is felt with, across the phone and through it. */
const COARSE: [number, number] = [4, 1];
const FINE: [number, number] = [2, 0.4];

interface Leaning {
  angle: number;
  pose: Pose;
  /** How much of its width is held behind and in front, how far up it is held, how high its foot is, and how far from the middle. */
  back: number;
  lip: number;
  rest: number;
  foot: number;
  aside: number;
}

function leaning(spots: Float32Array, { wide, deep, high }: Slab, way: number, angle: number, squares: [number, number]): Leaning | null {
  const face = FRONT.clone().applyAxisAngle(UP, (way * Math.PI) / 2);
  const [sin, cos] = [Math.sin(degrees(angle)), Math.cos(degrees(angle))];
  const up = UP.clone().multiplyScalar(cos).addScaledVector(face, -sin);
  const out = face.clone().multiplyScalar(cos).addScaledVector(UP, sin);
  const field = feel(spots, up, out, squares);
  const { many, from, cell } = field;
  // its corners are round, so its sides may stand a little closer than it is wide
  const [across, thick] = [Math.floor((wide - 4) / cell[0]), Math.ceil(deep / cell[1])];
  const [behindIt, before] = [Math.ceil(1.6 / cell[1]), Math.ceil(4.5 / cell[1])];
  // the ground, felt along the phone, rises towards the back
  const ground = (j: number) => -((from[1] + (j + 0.5) * cell[1]) * sin) / cos;
  const at = (i: number, j: number) => (i < 0 || i >= many[0] || j < 0 || j >= many[1] ? ground(j) : Math.max(ground(j), field.high[j * many[0] + i]!));
  let best: Leaning | null = null;
  let most = -Infinity;
  const middle = (many[0] - across) / 2;
  const starts = many[0] <= across ? [Math.round(middle)] : Array.from({ length: many[0] - across + 1 }, (_, i) => i);
  const line = new Float32Array(many[1]);
  for (const start of starts) {
    for (let j = 0; j < many[1]; j++) {
      let top = ground(j);
      for (let i = Math.max(0, start); i < Math.min(many[0], start + across); i++) top = Math.max(top, field.high[j * many[0] + i]!);
      line[j] = top;
    }
    for (let j = behindIt; j + thick + 1 < many[1]; j++) {
      let rests = -Infinity;
      for (let k = j; k < j + thick; k++) rests = Math.max(rests, line[k]!);
      let behind = -Infinity;
      for (let k = j - behindIt; k < j; k++) behind = Math.max(behind, line[k]!);
      if (behind < rests + HELD) continue;
      let [back, lip, rest] = [0, 0, 0];
      for (let i = start; i < start + across; i++) {
        let there = -Infinity;
        for (let k = j - behindIt; k < j; k++) there = Math.max(there, at(i, k));
        if (there > rests + HELD) back++;
        rest = Math.max(rest, there - rests);
        for (let k = j + thick; k < j + thick + before; k++)
          if (at(i, k) > Math.max(rests + 1.2, ground(k) + 1)) {
            lip++;
            break;
          }
      }
      back /= across;
      lip /= across;
      if (back < 0.22 || lip < 0.12) continue;
      const side = from[0] + (start + across / 2) * cell[0];
      const depth = from[1] + j * cell[1] + 0.1;
      const foot = rests * cos + depth * sin;
      const value = back + 0.4 * lip + Math.min(rest, high) / 200 - foot / 100 - Math.abs(side) / 300;
      if (value <= most) continue;
      most = value;
      const spot = field.right.clone().multiplyScalar(side).addScaledVector(out, depth).addScaledVector(up, rests + 0.1);
      best = { angle, back, lip, rest, foot, aside: side, pose: { at: spot, turn: new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(field.right, up, out)) } };
    }
  }
  return best;
}
/** What is behind a phone holds it from this far up. */
const HELD = 12;

/* An LED light */

/** A little light of this size under a design that is open below, or in its hollow. */
export function placeLight(spots: Float32Array, { wide, high }: { wide: number; high: number }): Vector3 | null {
  const below = widened(feel(spots, UP.clone().negate(), FRONT, [2, 2]), wide / 2, -1e4);
  let [best, most, near] = [-1, 0, Infinity];
  for (let at = 0; at < below.high.length; at++) {
    const [a, b] = middleOf(below, at);
    if (below.high[at]! === -1e4) continue; // it would stand beside it
    const free = -below.high[at]!;
    const far = Math.hypot(a, b);
    if (free < high || (free <= most + 1 && far >= near)) continue;
    [best, most, near] = [at, Math.max(most, free), far];
  }
  if (best >= 0) {
    const [across, along] = middleOf(below, best);
    return new Vector3(-across, 0, along);
  }
  const pocket = pocketsIn(widened(feel(spots, UP, FRONT, [2, 2]), wide / 2), high * 0.6)[0];
  return pocket ? new Vector3(pocket.middle[0], pocket.floor, pocket.middle[1]) : null;
}

/* What lies in a dish */

/** Something that lies flat: this wide and long, and turned by this much. */
export interface Lying {
  wide: number;
  long: number;
  turn: number;
}

/** Flat places in the hollow of a dish. Veins and grooves in its ground may be a little higher or lower. */
export function layFlat(spots: Float32Array, things: Lying[]): (Pose | null)[] {
  const field = above(spots);
  const pocket = pocketsIn(field, 4)[0];
  if (!pocket) return things.map(() => null);
  const inside = new Uint8Array(field.high.length);
  for (const cell of pocket.cells) inside[cell] = 1;
  const free = Uint8Array.from(inside);
  return things.map(({ wide, long, turn }) => {
    const [cos, sin] = [Math.cos(turn), Math.sin(turn)];
    const under: [number, number][] = [];
    for (let b = -long / 2; b <= long / 2; b += 1) for (let a = -wide / 2; a <= wide / 2; a += 1) under.push([a * cos + b * sin, b * cos - a * sin]);
    let best: { spot: Vector3; far: number } | null = null;
    const squares = ([a, b]: [number, number]) => under.map(([i, j]) => Math.floor((b + j - field.from[1]) / field.cell[1]) * field.many[0] + Math.floor((a + i - field.from[0]) / field.cell[0]));
    for (const [at, cell] of pocket.cells.entries()) {
      if (at % 7) continue;
      const middle = middleOf(field, cell);
      const far = Math.hypot(middle[0] - pocket.middle[0], middle[1] - pocket.middle[1]);
      if (best && best.far <= far) continue;
      let [low, high] = [Infinity, -Infinity];
      for (const square of squares(middle)) {
        if (!free[square]) {
          high = Infinity;
          break;
        }
        low = Math.min(low, field.high[square]!);
        high = Math.max(high, field.high[square]!);
      }
      if (high - low <= 1.7) best = { spot: new Vector3(middle[0], high + 0.1, middle[1]), far };
    }
    if (!best) return null;
    for (const square of squares([best.spot.x, best.spot.z])) free[square] = 0;
    return { at: best.spot, turn: new Quaternion().setFromAxisAngle(UP, turn) };
  });
}

/** Where a small ball comes to rest in the lowest hollow of a design. Its middle. */
export function restBall(spots: Float32Array, radius: number): Vector3 | null {
  const field = above(spots);
  const pocket = pocketsIn(widened(field, radius), 3).sort((one, other) => one.floor - other.floor)[0];
  if (!pocket) return null;
  const round = (at: number) => {
    const [a, b] = middleOf(field, at);
    let top = radius;
    for (let j = -radius; j <= radius; j++)
      for (let i = -radius; i <= radius; i++) {
        const left = radius * radius - i * i - j * j;
        if (left >= 0) top = Math.max(top, highAt(field, a + i, b + j) + Math.sqrt(left));
      }
    return new Vector3(a, top + 0.1, b);
  };
  return pocket.cells.map(round).reduce((least, one) => (one.y < least.y ? one : least));
}

/* Earth in a pot */

export interface Earth {
  field: Field;
  /** The squares that it fills, and how high. */
  cells: number[];
  level: number;
  middle: [number, number];
  /** How wide a round thing in the middle may be. */
  wide: number;
}

export function fillWithEarth(spots: Float32Array): Earth | null {
  const field = above(spots);
  const pocket = pocketsIn(field, 14).find(({ area }) => area > 260);
  if (!pocket) return null;
  const deep = pocket.rim - pocket.floor;
  const level = pocket.rim - Math.min(12, Math.max(3.5, deep * 0.16));
  const [across] = field.many;
  const filled = new Set(pocket.cells.filter((cell) => field.high[cell]! < level));
  // up to the walls, where the hollow is not deep enough to have been counted
  const waiting = [...filled];
  while (waiting.length) {
    const at = waiting.pop()!;
    for (const next of [at - 1, at + 1, at - across, at + across]) {
      if (filled.has(next) || next < 0 || next >= field.high.length || Math.max(0, field.high[next]!) >= level) continue;
      filled.add(next);
      waiting.push(next);
    }
    if (filled.size > field.high.length * 0.9) return null; // it would run out
  }
  let [middle, wide] = [pocket.middle, 0];
  // the widest free place in it
  for (const cell of pocket.cells) {
    if (cell % 3) continue;
    const [a, b] = middleOf(field, cell);
    let free = 60;
    for (let turn = 0; turn < 12; turn++) {
      const [dx, dz] = [Math.cos((turn / 12) * 2 * Math.PI), Math.sin((turn / 12) * 2 * Math.PI)];
      let far = 0;
      while (far < free && highAt(field, a + dx * far, b + dz * far) < level) far++;
      free = Math.min(free, far);
    }
    const nearer = Math.hypot(a - pocket.middle[0], b - pocket.middle[1]) < Math.hypot(middle[0] - pocket.middle[0], middle[1] - pocket.middle[1]);
    if (free > wide || (free === wide && nearer)) [middle, wide] = [[a, b], free];
  }
  return { field, cells: [...filled], level, middle, wide: wide * 2 };
}

/**
 * What the lamp sketches while the AI thinks. Every sheet comes from a few rules and some chance, the way a drawing on squared
 * paper comes about: a centre, an outline, its wall, holes or fins, a size with its two arrows, and now and then something is
 * wiped away and drawn again. A sketch means nothing: it is no preview of the design, and it carries no numbers.
 *
 * All in millimetres on the ground, x to the right and z towards us. Times in seconds from the sheet's beginning.
 */

export type Spot = [x: number, z: number];

export interface Stroke {
  points: Spot[];
  /** How long it is up to each of its points. */
  along: number[];
  begins: number;
  takes: number;
  /** When it is wiped away again, or never. */
  wiped: number;
  /** Dashed and dotted, as a centre line is. */
  centre: boolean;
  /** How strong it is, 0 to 1. */
  strong: number;
  /** How high its two ends go when the sketch rises. */
  lift: [number, number];
  /** It belongs to the body and is only seen once that has risen. */
  hidden: boolean;
}

/** What the lamp does at a time: follow a line, go to the next one, or look at what it has. */
export interface Act {
  from: number;
  to: number;
  stroke: Stroke | null;
  at: Spot;
  /** 0 a point of light that draws, 1 a wide light that looks. */
  wide: number;
}

export interface Sheet {
  strokes: Stroke[];
  acts: Act[];
  ends: number;
  /** How high the body is once it has risen. */
  high: number;
}

export type Chance = () => number;

/** Small, quick, and the same again for the same seed. */
export function chance(seed: number): Chance {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const TURN = Math.PI * 2;
const SPEED = 105; // millimetres in a second along a line
const FAST = 190; // from one line to the next
const between = (is: Chance, low: number, high: number) => low + (high - low) * is();
const whole = (is: Chance, low: number, high: number) => Math.floor(between(is, low, high + 1));
const one = <T>(is: Chance, of: readonly T[]): T => of[Math.min(of.length - 1, Math.floor(is() * of.length))]!;

/** Quick in the middle of a line and careful at its ends. The shader has the same curve (ink.ts). */
export const eased = (t: number) => 0.35 * t + 0.65 * t * t * (3 - 2 * t);

function measure(points: Spot[]): number[] {
  const along = [0];
  for (let i = 1; i < points.length; i += 1) along.push(along[i - 1]! + Math.hypot(points[i]![0] - points[i - 1]![0], points[i]![1] - points[i - 1]![1]));
  return along;
}

/** A closed outline whose distance from the middle is given for each direction. */
function around(middle: Spot, far: (turn: number) => number, begin: number, pieces = 72): Spot[] {
  return Array.from({ length: pieces + 1 }, (_, i) => {
    const turn = begin + (i / pieces) * TURN;
    const r = far(turn);
    return [middle[0] + Math.cos(turn) * r, middle[1] + Math.sin(turn) * r];
  });
}

/** An outline with straight sides and round corners. */
function box(middle: Spot, wide: number, deep: number, round: number, turned = 0): Spot[] {
  const r = Math.min(round, wide / 2 - 0.5, deep / 2 - 0.5);
  const out: Spot[] = [];
  const corners: [number, number, number][] = [[wide / 2 - r, deep / 2 - r, 0], [-wide / 2 + r, deep / 2 - r, 1], [-wide / 2 + r, -deep / 2 + r, 2], [wide / 2 - r, -deep / 2 + r, 3]];
  for (const [x, z, quarter] of corners) for (let i = 0; i <= 8; i += 1) {
    const turn = ((quarter + i / 8) * Math.PI) / 2;
    out.push([x + Math.cos(turn) * r, z + Math.sin(turn) * r]);
  }
  out.push(out[0]!);
  const [cos, sin] = [Math.cos(turned), Math.sin(turned)];
  return out.map(([x, z]) => [middle[0] + x * cos - z * sin, middle[1] + x * sin + z * cos]);
}

/** Puts lines one after the other, with the way between them, and remembers what the lamp does meanwhile. */
class Drafting {
  strokes: Stroke[] = [];
  acts: Act[] = [];
  now = 0;
  private at: Spot;
  constructor(begin: Spot) {
    this.at = begin;
  }

  line(points: Spot[], more: Partial<Stroke> = {}, speed = SPEED): Stroke {
    const along = measure(points);
    const far = Math.hypot(points[0]![0] - this.at[0], points[0]![1] - this.at[1]);
    if (far > 0.5) this.act(Math.max(0.1, far / FAST), points[0]!, 0.14);
    const takes = Math.max(0.12, along.at(-1)! / speed);
    const stroke: Stroke = { points, along, begins: this.now, takes, wiped: Infinity, centre: false, strong: 1, lift: [0, 0], hidden: false, ...more };
    this.strokes.push(stroke);
    this.acts.push({ from: this.now, to: this.now + takes, stroke, at: points.at(-1)!, wide: 0 });
    this.now += takes;
    this.at = points.at(-1)!;
    return stroke;
  }

  act(takes: number, at: Spot, wide: number) {
    this.acts.push({ from: this.now, to: this.now + takes, stroke: null, at, wide });
    this.now += takes;
    this.at = at;
  }

  /** Looks at it, wipes some of it away, and leaves room for something better. */
  wipe(strokes: Stroke[], at: Spot) {
    this.act(0.75, at, 0.75);
    strokes.forEach((stroke) => (stroke.wiped = this.now));
    this.act(0.55, at, 0.6);
  }

  /** Lines that nobody draws: they are there once the body has risen. */
  only(points: Spot[], lift: [number, number], strong = 0.7) {
    this.strokes.push({ points, along: measure(points), begins: 0, takes: 0.01, wiped: Infinity, centre: false, strong, lift, hidden: true });
  }
}

/** Edges that go straight up, at a few places of an outline. */
function posts(on: Drafting, outline: Spot[], high: number, many: number, low = 0) {
  for (let i = 0; i < many; i += 1) {
    const at = outline[Math.round((i / many) * (outline.length - 1))]!;
    on.only([at, at], [low, high], 0.45);
  }
}

/** A size: two thin lines out of the part, and between them the line with its arrows. */
function size(on: Drafting, is: Chance, middle: Spot, halfWide: number, halfDeep: number) {
  const out = halfDeep + between(is, 13, 17);
  const across = is() < 0.62;
  const put = (a: number, b: number): Spot => (across ? [middle[0] + a, middle[1] + b] : [middle[0] + b, middle[1] + a]);
  const half = across ? halfWide : halfDeep;
  const far = across ? out : halfWide + (out - halfDeep);
  const thin = { strong: 0.6 };
  on.line([put(-half, far - 11), put(-half, far + 3)], thin, 160);
  on.line([put(half, far + 3), put(half, far - 11)], thin, 160);
  on.line([put(half, far), put(-half, far)], thin, 130);
  for (const side of [-1, 1]) on.line([put(side * (half - 4.4), far - 1.7), put(side * half, far), put(side * (half - 4.4), far + 1.7)], thin, 60);
}

function cross(on: Drafting, middle: Spot, wide: number, deep: number) {
  on.line([[middle[0] - wide, middle[1]], [middle[0] + wide, middle[1]]], { centre: true, strong: 0.5 }, 260);
  on.line([[middle[0], middle[1] - deep], [middle[0], middle[1] + deep]], { centre: true, strong: 0.5 }, 260);
}

// Four kinds of parts. Each is a rule, and chance fills it in.

/** Turned: circles in circles. When they rise, each to its own height, they are a cup, a bell or a vase. */
function turned(on: Drafting, is: Chance, middle: Spot): number {
  const rings = whole(is, 3, 5);
  const high = between(is, 44, 74);
  const slim = is() < 0.5; // a neck, or a belly
  const [foot, belly, mouth] = slim ? [between(is, 24, 31), between(is, 4, 14), between(is, 22, 36)] : [between(is, 13, 20), between(is, 34, 46), between(is, 11, 20)];
  const far = (h: number) => foot * (1 - h) ** 2 + 2 * belly * h * (1 - h) * 1.15 + mouth * h ** 2;
  cross(on, middle, 45, 45);
  const levels = Array.from({ length: rings }, (_, i) => i / (rings - 1));
  // From the largest inwards, as one does with a compass.
  const order = [...levels].sort((a, b) => far(b) - far(a));
  let begin = between(is, 0, TURN);
  for (const h of order) {
    on.line(around(middle, () => far(h), begin), { lift: [h * high, h * high], strong: h === 0 || h === 1 ? 1 : 0.62 });
    begin += between(is, 0.6, 2.4);
  }
  for (let i = 0; i < 8; i += 1) {
    const turn = (i / 8) * TURN;
    for (let s = 0; s < 10; s += 1) {
      const [a, b] = [s / 10, (s + 1) / 10];
      on.only([[middle[0] + Math.cos(turn) * far(a), middle[1] + Math.sin(turn) * far(a)], [middle[0] + Math.cos(turn) * far(b), middle[1] + Math.sin(turn) * far(b)]], [a * high, b * high], 0.4);
    }
  }
  const widest = Math.max(...levels.map(far));
  size(on, is, middle, widest, widest);
  return high;
}

/** Cut out: one outline, its wall, and holes in a ring. */
function cut(on: Drafting, is: Chance, middle: Spot): number {
  const lobes = whole(is, 3, 9);
  const r = between(is, 27, 36);
  const wave = one(is, [0, between(is, 2, 6), between(is, 3, 7)]);
  const turn0 = between(is, 0, TURN);
  const outline = (r: number, wave: number) => (turn: number) => r + wave * Math.cos(lobes * (turn - turn0));
  const high = between(is, 10, 34);
  cross(on, middle, r + 9, r + 9);
  const outer = around(middle, outline(r, wave), turn0, 108);
  on.line(outer, { lift: [high, high] });
  on.only(outer, [0, 0], 0.8);
  posts(on, outer, high, Math.max(6, lobes * 2));
  const inside = r - wave - between(is, 6, 10);
  const holes = whole(is, 3, 8);
  const small = Math.min(between(is, 2.4, 5.4), (inside * Math.PI) / holes / 1.5);
  const ring = (many: number, radius: number, on_: number) => Array.from({ length: many }, (_, i) => {
    const turn = turn0 + (i / many) * TURN;
    const at: Spot = [middle[0] + Math.cos(turn) * on_, middle[1] + Math.sin(turn) * on_];
    return on.line(around(at, () => radius, turn, 26), { lift: [high, high], strong: 0.85 }, 90);
  });
  const path = on.line(around(middle, () => inside, turn0 + 1), { centre: true, strong: 0.42 }, 190);
  const first = ring(holes, small, inside);
  if (is() < 0.6) {
    on.wipe([...first, path], middle);
    const other = holes > 5 ? holes - 2 : holes + 2;
    ring(other, Math.min(small * 1.25, (inside * Math.PI) / other / 1.5), inside * 0.96);
  }
  const bore = between(is, 7, 11);
  if (is() < 0.7 && bore < inside - small - 3) on.line(around(middle, () => bore, turn0, 40), { lift: [high, high] });
  size(on, is, middle, r + wave, r + wave);
  return high;
}

/** Twisted: the same outline again and again, each a little further round. */
function twisted(on: Drafting, is: Chance, middle: Spot): number {
  const sides = one(is, [3, 4, 4, 5, 6]);
  const levels = whole(is, 5, 7);
  const wide = between(is, 28, 35);
  const [foot, top] = is() < 0.65 ? [wide, wide * between(is, 0.45, 0.8)] : [wide * between(is, 0.55, 0.75), wide];
  const twist = one(is, [-1, 1]) * between(is, 0.5, 1.25) * (TURN / sides);
  const high = between(is, 46, 76);
  const begin = between(is, 0, TURN);
  const soft = between(is, 0.1, 0.32);
  const at = (h: number) => (turn: number) => {
    const part = TURN / sides;
    const t = ((((turn - begin - twist * h) % part) + part) % part) - part / 2;
    const flat = Math.cos(part / 2) / Math.cos(t);
    return (foot + (top - foot) * h) * (flat * (1 - soft) + soft);
  };
  cross(on, middle, 42, 42);
  for (let i = 0; i < levels; i += 1) {
    const h = i / (levels - 1);
    on.line(around(middle, at(h), begin + twist * h, 84), { lift: [h * high, h * high], strong: i === 0 || i === levels - 1 ? 1 : 0.6 }, 150);
  }
  for (let side = 0; side < sides; side += 1) for (let s = 0; s < 12; s += 1) {
    const place = (h: number): Spot => {
      const turn = begin + twist * h + ((side + 0.5) * TURN) / sides;
      const r = at(h)(turn + TURN / sides / 2);
      return [middle[0] + Math.cos(turn + TURN / sides / 2) * r, middle[1] + Math.sin(turn + TURN / sides / 2) * r];
    };
    on.only([place(s / 12), place((s + 1) / 12)], [(s / 12) * high, ((s + 1) / 12) * high], 0.55);
  }
  size(on, is, middle, Math.max(foot, top), Math.max(foot, top));
  return high;
}

/** Boxes in boxes: a tray with its places, or steps that go down. */
function boxed(on: Drafting, is: Chance, middle: Spot): number {
  const [wide, deep] = [between(is, 58, 78), between(is, 40, 58)];
  const round = between(is, 2, 11);
  const high = between(is, 18, 46);
  cross(on, middle, wide / 2 + 8, deep / 2 + 8);
  const outer = box(middle, wide, deep, round);
  on.line(outer, { lift: [high, high] });
  on.only(outer, [0, 0], 0.8);
  posts(on, outer, high, 4);
  if (is() < 0.45) {
    const steps = whole(is, 3, 4);
    for (let i = 1; i <= steps; i += 1) on.line(box(middle, wide * (1 - i / (steps + 1.4)), deep * (1 - i / (steps + 1.4)), round * (1 - i / (steps + 2))), { lift: [high * (1 - i / (steps + 1)), high * (1 - i / (steps + 1))], strong: 0.8 }, 140);
  } else {
    const wall = between(is, 3, 5);
    on.line(box(middle, wide - 2 * wall, deep - 2 * wall, Math.max(1, round - wall)), { lift: [high, high], strong: 0.8 }, 150);
    const [left, right, back, front] = [middle[0] - wide / 2 + wall, middle[0] + wide / 2 - wall, middle[1] - deep / 2 + wall, middle[1] + deep / 2 - wall];
    const places = whole(is, 2, 4);
    const fences = (many: number) => Array.from({ length: many - 1 }, (_, i) => {
      const x = left + ((right - left) * (i + 1)) / many;
      return on.line(i % 2 ? [[x, front], [x, back]] : [[x, back], [x, front]], { lift: [high, high], strong: 0.8 }, 150);
    });
    const first = fences(places);
    if (is() < 0.55) {
      on.wipe(first, middle);
      fences(places === 4 ? 3 : places + 1);
      const z = back + (front - back) * between(is, 0.35, 0.65);
      on.line([[left, z], [right, z]], { lift: [high * 0.7, high * 0.7], strong: 0.7 }, 150);
    } else if (places > 2) {
      const at: Spot = [middle[0], middle[1]];
      on.line(around(at, () => Math.min(9, (right - left) / places / 2 - 3), 0, 32), { lift: [high, high], strong: 0.8 }, 90);
    }
  }
  size(on, is, middle, wide / 2, deep / 2);
  return high;
}

const KINDS = [turned, cut, twisted, boxed] as const;
export const HOW_MANY = KINDS.length;

/** One sheet. `not` is the kind of the sheet before: nobody draws the same thing twice in a row. */
export function draft(is: Chance, begin: Spot = [0, 0], not = -1): Sheet & { kind: number } {
  let kind = Math.floor(is() * (KINDS.length - (not >= 0 ? 1 : 0)));
  if (not >= 0 && kind >= not) kind += 1;
  const middle: Spot = [between(is, -4, 8), between(is, -6, 6)];
  const on = new Drafting(begin);
  const high = KINDS[kind]!(on, is, middle);
  on.act(between(is, 1.6, 2.8), middle, 1); // and then one looks at it
  return { kind, strokes: on.strokes, acts: on.acts, ends: on.now, high };
}

/** Where the light is, and how wide. */
export function lampAt(sheet: Sheet, time: number): { at: Spot; wide: number; draws: boolean } {
  let act = sheet.acts[0]!;
  let before = act;
  for (const one of sheet.acts) {
    if (one.from > time) break;
    before = act;
    act = one;
  }
  const t = Math.min(1, Math.max(0, (time - act.from) / Math.max(0.001, act.to - act.from)));
  if (!act.stroke) {
    const from = before === act ? act.at : (before.stroke?.points.at(-1) ?? before.at);
    const soft = t * t * (3 - 2 * t);
    return { at: [from[0] + (act.at[0] - from[0]) * soft, from[1] + (act.at[1] - from[1]) * soft], wide: act.wide, draws: false };
  }
  const { points, along } = act.stroke;
  const far = eased(t) * along.at(-1)!;
  let i = 1;
  while (i < along.length - 1 && along[i]! < far) i += 1;
  const [a, b] = [points[i - 1]!, points[i]!];
  const part = (far - along[i - 1]!) / Math.max(0.0001, along[i]! - along[i - 1]!);
  return { at: [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part], wide: 0, draws: true };
}

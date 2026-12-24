import { Matrix4, Vector3 } from "three";
import type { Point } from "./mass";
import { together, type Weight } from "./weight";

/**
 * When does it tip? Everything here is reckoned with the design as it stands: millimetres, z up, the ground at z = 0.
 *
 * A push leans the weight over. Somebody who pushes level with F at the height h moves the spot where the weight W presses on the ground
 * by F · h / W. As long as that spot lies inside the foot, it stands. At the edge it begins to turn over that edge. Pushed low down it
 * slides away first: then F is more than the ground holds. What one sees when one really pushes it is reckoned in table.ts, by other
 * means, and a test compares both.
 */

export type Flat = readonly [number, number];

/** What it stands on. The room can bring its own. */
export interface Ground {
  /** How well plastic holds on to it: 0.4 means that it slides once one pushes with four tenths of its weight. */
  friction: number;
}

/** Hard plastic on dry wood, from a table of the University of Florida: https://web.mae.ufl.edu/designlab/Class%20Projects/Background%20Information/Friction%20coefficients.htm */
export const DESK: Ground = { friction: 0.4 };

/** Something that stands on the piece or in it. Its weight counts, and it falls along. */
export interface Thing {
  id: string;
  /** As in "with a phone on it". */
  says: string;
  grams: number;
  /** Its middle, where the design stands with the middle of its outline at 0, 0 and its foot at z = 0. */
  centre: Point;
  /** Its outermost corners, which reach the ground before the piece does. */
  corners: readonly Point[];
  /** One can push against it, as against a phone, and not only against the piece. */
  firm?: boolean;
}

/** All that falls together. */
export interface Body extends Pick<Weight, "grams" | "centre" | "spread"> {
  /** The outermost corners of everything. */
  corners: readonly Point[];
  /** The outline of what touches the ground, against the clock. */
  foot: readonly Flat[];
  /** So high one can push it. */
  top: number;
}

/** So close to the ground counts as touching it: a layer of a print is thicker. */
export const TOUCH = 0.1;

export function bodyOf(piece: Pick<Body, "corners" | "grams" | "centre" | "spread">, things: readonly Thing[] = []): Body {
  const firm = [piece.corners, ...things.filter((one) => one.firm).map((one) => one.corners)].flat();
  return {
    ...together([piece, ...things.map(({ grams, centre }) => ({ grams, centre, spread: [0, 0, 0, 0, 0, 0] }))]),
    corners: [...piece.corners, ...things.flatMap((thing) => thing.corners)],
    foot: footOf(piece.corners),
    top: firm.reduce((most, [, , z]) => Math.max(most, z), 0),
  };
}

/** What touches the ground, and everything between: a table stands on the square between its four legs. */
export const footOf = (corners: readonly Point[]): Flat[] => outline(corners.filter(([, , z]) => z < TOUCH).map(([x, y]) => [x, y] as const));

/** The tightest outline around some points, against the clock and without points on a straight side. */
export function outline(points: readonly Flat[]): Flat[] {
  const sorted = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (sorted.length < 3) return sorted;
  const half = (row: Flat[]) => {
    const kept: Flat[] = [];
    for (const point of row) {
      while (kept.length > 1 && turn(kept.at(-2)!, kept.at(-1)!, point) <= 1e-9) kept.pop();
      kept.push(point);
    }
    return kept.slice(0, -1);
  };
  return [...half(sorted), ...half(sorted.reverse())];
}

const turn = (a: Flat, b: Flat, c: Flat) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);

/** A side of the foot: a point of it, which way is out, and how far inside of it the weight presses. */
export interface Side {
  on: Flat;
  out: Flat;
  inside: number;
}

export function sides(foot: readonly Flat[], [x, y]: Flat | Point): Side[] {
  if (foot.length < 3) return [];
  return foot.map((from, at) => {
    const to = foot[(at + 1) % foot.length]!;
    const long = Math.hypot(to[0] - from[0], to[1] - from[1]);
    const out: Flat = [(to[1] - from[1]) / long, (from[0] - to[0]) / long];
    return { on: from, out, inside: (from[0] - x) * out[0] + (from[1] - y) * out[1] };
  });
}

/** It stays where one puts it. */
export const stands = ({ foot, centre }: Pick<Body, "foot" | "centre">): boolean => foot.length > 2 && sides(foot, centre).every((side) => side.inside > 0);

/** The side over which it turns when it is pushed that way. */
export function reached({ foot, centre }: Body, towards: number): Side & { straight: number } {
  const [dx, dy] = [Math.cos(towards), Math.sin(towards)];
  return sides(foot, centre)
    .map((side) => ({ ...side, straight: side.out[0] * dx + side.out[1] * dy }))
    .filter(({ straight }) => straight > 1e-9)
    .reduce((first, side) => (side.inside / side.straight < first.inside / first.straight ? side : first));
}

/** Which way it tips most easily, in radians: 0 is to the right, a quarter turn is away from us. `any`: across that it is nearly as easy, as with a round or a square foot. */
export function easiest({ foot, centre }: Body): { towards: number; any: boolean } {
  const all = sides(foot, centre).sort((a, b) => a.inside - b.inside);
  const [x, y] = all[0]?.out ?? [1, 0];
  return { towards: Math.atan2(y, x), any: all.some(({ inside, out }) => inside <= all[0]!.inside * 1.08 + 0.1 && Math.abs(out[0] * x + out[1] * y) < 0.6) };
}

/** What a level push at one spot does. All pushes in grams, as a kitchen scale would show them. */
export interface Answer {
  /** It falls without any push. */
  alone: boolean;
  /** So much makes it slide on this ground, wherever one pushes. */
  slides: number;
  /** So much lifts its foot. */
  lifts: number;
  /** And so much brings it right over. That is more where it comes to lean on something wide first. */
  over: number;
  /** The side over which it goes. */
  side: Side;
}

export function answer(body: Body, { friction }: Ground, at: Point, towards: number): Answer {
  const slides = body.grams * friction;
  if (!stands(body)) {
    const side = sides(body.foot, body.centre).sort((a, b) => a.inside - b.inside)[0] ?? nearest(body);
    return { alone: true, slides, lifts: 0, over: 0, side };
  }
  const side = reached(body, towards);
  const needs = turningOver(body, side, at);
  return { alone: false, slides, lifts: body.grams * needs[0]!, over: body.grams * Math.max(...needs), side };
}

/** It stands on a line or on a tip only. */
function nearest({ foot, centre: [x, y] }: Body): Side {
  const [ox, oy] = foot[0] ?? [0, 0];
  const far = Math.hypot(x - ox, y - oy) || 1;
  return { on: [ox, oy], out: [(x - ox) / far, (y - oy) / far], inside: -far };
}

/**
 * It turns over one side of its foot until something else of it reaches the ground, then over that, until its weight is on the other
 * side. For each of these turns: a push of how many times its weight begins it.
 */
function turningOver(body: Body, { on, out, straight }: Side & { straight: number }, at: Point): number[] {
  const needs: number[] = [];
  const corners = body.corners.map((corner) => new Vector3(...corner));
  const [centre, hand] = [new Vector3(...body.centre), new Vector3(...at)];
  let line = on;
  for (let all = 0; all < 2 * Math.PI && needs.length < 80; ) {
    const beyond = ({ x, y }: { x: number; y: number }) => (x - line[0]) * out[0] + (y - line[1]) * out[1];
    needs.push(Math.max(0, -beyond(centre)) / Math.max(1e-6, hand.z * straight));
    // A corner that is `u` beyond the line and `z` high reaches the ground after turning by atan2(z, u).
    const angle = Math.min(...corners.filter((corner) => corner.z >= TOUCH || beyond(corner) >= 1).map((corner) => Math.atan2(corner.z, beyond(corner))));
    if (Math.atan2(-beyond(centre), centre.z) < angle) return needs; // here its weight is right over the line
    all += angle;
    const step = new Matrix4().makeTranslation(line[0], line[1], 0).multiply(new Matrix4().makeRotationAxis(new Vector3(-out[1], out[0], 0), angle)).multiply(new Matrix4().makeTranslation(-line[0], -line[1], 0));
    for (const spot of [...corners, centre, hand]) spot.applyMatrix4(step);
    const next = corners.filter((corner) => corner.z < TOUCH * 1.5).reduce((far, one) => (beyond(one) > beyond(far) ? one : far));
    line = [next.x, next.y];
  }
  return needs;
}

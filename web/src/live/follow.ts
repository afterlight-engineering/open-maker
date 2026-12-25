import type { Mesh, Size, SizeValue } from "../api/types";
import type { Three } from "../viewer/geometry";

/** A shape that was really drawn, and the sizes it was drawn with. */
export type Sizes = Record<string, SizeValue>;

/** A number, or nothing to reckon with: the words of a text. */
const num = (value: SizeValue | undefined) => (typeof value === "number" ? value : 0);

export interface Drawn {
  sizes: Sizes;
  mesh: Mesh;
  size_mm: readonly number[];
  /** Drawn soon rather than finely. */
  rough?: boolean;
}

/** What stands for a size until it is drawn: a real shape as it is, one that is stretched, or one between two others. */
export type Stand = { size_mm: number[] } & ({ mesh: Mesh; stretch: Three } | { from: Mesh; to: Mesh; share: number });

const NAMED: [RegExp, readonly number[]][] = [
  [/height|high|tall/i, [2]],
  [/width|wide/i, [0]],
  [/depth|deep|length|long/i, [1]],
  [/diameter|across/i, [0, 1]],
];
const WHOLE: Three = [1, 1, 1];
/** Beyond two shapes that are known one can only guess. A little is right for nearly every shape, much is not. */
const BEYOND = 4;

export const same = (a: Sizes, b: Sizes) => Object.keys(a).every((name) => a[name] === b[name]);

/** By how much the design grows along each axis when a size grows by 1. */
export type Slopes = Record<string, readonly number[]>;

/** What this drawing says about one size, beside another drawing that differs in nothing else. */
export function slopesFrom(one: Drawn, others: readonly Drawn[]): Slopes {
  for (const other of others) {
    const [name, second] = Object.keys(one.sizes).filter((size) => one.sizes[size] !== other.sizes[size]);
    if (!name || second || typeof one.sizes[name] !== "number") continue;
    const apart = num(one.sizes[name]) - num(other.sizes[name]);
    return { [name]: one.size_mm.map((side, axis) => (side - other.size_mm[axis]!) / apart) };
  }
  return {};
}

/** Of what was drawn, whatever comes closest to these sizes. The newest stands first. */
export function follow(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Sizes, slopes: Slopes = {}): Stand {
  const right = drawn.filter((one) => same(wanted, one.sizes));
  const real = right.find((one) => !one.rough) ?? right[0];
  if (real) return { mesh: real.mesh, stretch: WHOLE, size_mm: [...real.size_mm] };
  return blended(drawn, schema, wanted) ?? drawnOut(drawn, schema, wanted, slopes);
}

/** Two shapes that differ from it in nothing but this one size, and have the same corners: each corner goes on along its way. */
function blended(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Sizes): Stand | null {
  const apart = (one: Drawn) => Object.keys(wanted).filter((name) => one.sizes[name] !== wanted[name]);
  for (const name of new Set(drawn.flatMap(apart))) {
    if (schema[name]?.choices || schema[name]?.text) continue; // another choice or other words are another thing, and nothing lies between two of them
    const goal = num(wanted[name]);
    const [near, next] = drawn
      .filter((one) => apart(one).join() === name)
      .sort((a, b) => Math.abs(num(a.sizes[name]) - goal) - Math.abs(num(b.sizes[name]) - goal));
    if (!near || !next || !alike(near.mesh, next.mesh)) continue;
    const share = (goal - num(near.sizes[name])) / (num(next.sizes[name]) - num(near.sizes[name]));
    if (Math.abs(share) <= BEYOND) return { from: near.mesh, to: next.mesh, share, size_mm: near.size_mm.map((side, axis) => side + (next.size_mm[axis]! - side) * share) };
  }
  return null;
}

const compared = new WeakMap<Mesh, WeakMap<Mesh, boolean>>();

function alike(a: Mesh, b: Mesh): boolean {
  let known = compared.get(a);
  if (!known) compared.set(a, (known = new WeakMap()));
  let same = known.get(b);
  if (same === undefined) known.set(b, (same = a.vertices.length === b.vertices.length && a.indices.length === b.indices.length && a.indices.every((corner, at) => corner === b.indices[at])));
  return same;
}

function drawnOut(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Sizes, slopes: Slopes): Stand {
  const apart = (name: string, one: Drawn) => (schema[name]?.text ? Number(wanted[name] !== one.sizes[name]) : Math.abs(num(wanted[name]) - num(one.sizes[name])));
  const far = (one: Drawn) => Object.keys(wanted).reduce((all, name) => all + apart(name, one) / (schema[name] && !schema[name].text ? schema[name].max - schema[name].min || 1 : 1), 0);
  const nearest = drawn.reduce((best, one) => (far(one) < far(best) ? one : best));
  const stretch = [1, 1, 1];
  for (const name of Object.keys(wanted)) {
    if (schema[name]?.choices || schema[name]?.text) continue; // until the other choice or the words are drawn, the one there is stays as it is
    const more = num(wanted[name]) - num(nearest.sizes[name]);
    if (!more) continue;
    const grows = slopes[name] ?? slopesByName(name, schema, nearest);
    for (const axis of [0, 1, 2]) stretch[axis]! *= Math.min(6, Math.max(0.15, 1 + (more * grows[axis]!) / nearest.size_mm[axis]!));
  }
  return { mesh: nearest.mesh, stretch: stretch as unknown as Three, size_mm: nearest.size_mm.map((side, axis) => side * stretch[axis]!) };
}

const slopesByName = (name: string, schema: Record<string, Size>, drawn: Drawn) => {
  const axes = axesOf(name, schema, drawn);
  return [0, 1, 2].map((axis) => (axes.includes(axis) ? 1 : 0));
};

/**
 * Which outer sizes grow with this one. A design says it only by its numbers and labels: "Height 95" is the height when the design is
 * 95 high, and "Wall 2.4" is none of them. This is only for the first moment: two drawings say it better ({@link slopesFrom}).
 */
export function axesOf(name: string, schema: Record<string, Size>, { sizes, size_mm }: Drawn): number[] {
  const says = (one: string) => NAMED.find(([words]) => words.test(schema[one]?.label ?? ""))?.[1] ?? [];
  const is = (one: string, axis: number) => typeof sizes[one] === "number" && Math.abs(size_mm[axis]! - sizes[one]) <= Math.max(0.5, sizes[one] * 0.02);
  const mine = says(name);
  const equal = [0, 1, 2].filter((axis) => is(name, axis));
  // A cup 78 wide is also 78 deep. But when there is a size called depth as well, that one is for the depth.
  const taken = (axis: number) => Object.keys(sizes).some((other) => other !== name && says(other).includes(axis) && is(other, axis));
  const good = equal.filter((axis) => mine.includes(axis) || (!taken(axis) && mine[0] !== 2));
  if (good.length) return good;
  // A lid or a foot comes on top of it: it grows by as much all the same.
  const at = num(sizes[name]);
  return mine.filter((axis) => size_mm[axis]! >= at && at >= size_mm[axis]! * 0.6);
}

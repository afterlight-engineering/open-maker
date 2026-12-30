import type { Mesh, Size } from "../api/types";
import type { Three } from "../viewer/geometry";
import { axialEstimate, type Axial } from "./axial";
import { countEstimate } from "./count";

/** A shape that was really drawn, and the sizes it was drawn with. */
export interface Drawn {
  sizes: Record<string, number>;
  mesh: Mesh;
  /** As its program says, so before *Size* made all of it larger or smaller. */
  size_mm: readonly number[];
  /** How large *Size* made the mesh. 100 when nothing is said. */
  percent?: number;
  /** Drawn soon rather than finely. */
  rough?: boolean;
}

/** What stands for a size until it is drawn: a real shape as it is, one that is stretched, or one between two others. */
export type Stand = { size_mm: number[]; stretch: Three; percent: number; axial?: Axial } & ({ mesh: Mesh; parts?: Mesh["parts"] } | { from: Mesh; to: Mesh; share: number });

const NAMED: [RegExp, readonly number[]][] = [
  [/height|high|tall/i, [2]],
  [/width|wide/i, [0]],
  [/depth|deep|length|long/i, [1]],
  [/diameter|across/i, [0, 1]],
];
const WHOLE: Three = [1, 1, 1];
/** Beyond two shapes that are known one can only guess. A little is right for nearly every shape, much is not. */
const BEYOND = 4;

export const percentIn = ({ percent = 100 }: Pick<Drawn, "percent">) => percent;
/** What the server drew and measured with this percentage. */
export const drawnAt = (percent: number, one: Drawn): Drawn => ({ ...one, percent, size_mm: percent === 100 ? one.size_mm : one.size_mm.map((side) => (side * 100) / percent) });

export const same = (a: Record<string, number>, b: Record<string, number>) => Object.keys(a).every((name) => a[name] === b[name]);

/** By how much the design grows along each axis when a size grows by 1. */
export type Slopes = Record<string, readonly number[]>;

/** What this drawing says about one size, beside another drawing that differs in nothing else. */
export function slopesFrom(one: Drawn, others: readonly Drawn[]): Slopes {
  for (const other of others) {
    const [name, second] = Object.keys(one.sizes).filter((size) => one.sizes[size] !== other.sizes[size]);
    if (!name || second) continue;
    const apart = one.sizes[name]! - other.sizes[name]!;
    return { [name]: one.size_mm.map((side, axis) => (side - other.size_mm[axis]!) / apart) };
  }
  return {};
}

/** Of what was drawn, whatever comes closest to these sizes. The newest stands first. */
export function follow(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>, slopes: Slopes = {}, percent = 100): Stand {
  const right = drawn.filter((one) => same(wanted, one.sizes));
  const fine = right.filter((one) => !one.rough);
  const real = fine.find((one) => percentIn(one) === percent) ?? fine[0] ?? right[0];
  const stand = real ? { mesh: real.mesh, stretch: WHOLE, size_mm: [...real.size_mm], percent: percentIn(real) }
    : (countEstimate(drawn, schema, wanted) ?? axialEstimate(drawn, schema, wanted) ?? blended(drawn, schema, wanted) ?? drawnOut(drawn, schema, wanted, slopes));
  // All of it larger or smaller is no guess: every shape there is only has to be stretched the same way along each axis.
  const by = percent / stand.percent;
  return { ...stand, stretch: by === 1 ? stand.stretch : (stand.stretch.map((one) => one * by) as unknown as Three), size_mm: stand.size_mm.map((side) => side * (percent / 100)) };
}

/** Two shapes that differ from it in nothing but this one size, and have the same corners: each corner goes on along its way. */
function blended(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>): Stand | null {
  const apart = (one: Drawn) => Object.keys(wanted).filter((name) => one.sizes[name] !== wanted[name]);
  for (const name of new Set(drawn.flatMap(apart))) {
    if (schema[name]?.kind === "count") continue;
    const goal = wanted[name]!;
    const [near, ...others] = drawn
      .filter((one) => apart(one).join() === name)
      .sort((a, b) => Math.abs(a.sizes[name]! - goal) - Math.abs(b.sizes[name]! - goal));
    const next = others.find((one) => near && percentIn(one) === percentIn(near));
    if (!near || !next || !alike(near.mesh, next.mesh)) continue;
    const share = (goal - near.sizes[name]!) / (next.sizes[name]! - near.sizes[name]!);
    if (Math.abs(share) <= BEYOND) return { from: near.mesh, to: next.mesh, share, stretch: WHOLE, percent: percentIn(near), size_mm: near.size_mm.map((side, axis) => side + (next.size_mm[axis]! - side) * share) };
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

function drawnOut(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>, slopes: Slopes): Stand {
  const far = (one: Drawn) => Object.keys(wanted).reduce((all, name) => all + Math.abs(wanted[name]! - one.sizes[name]!) / (schema[name] ? schema[name].max - schema[name].min || 1 : 1), 0);
  const nearest = drawn.reduce((best, one) => (far(one) < far(best) ? one : best));
  const stretch = [1, 1, 1];
  const slide = slideOf(nearest, schema);
  let parts: Mesh["parts"];
  for (const name of Object.keys(wanted)) {
    const more = wanted[name]! - nearest.sizes[name]!;
    if (!more || schema[name]?.kind === "count") continue;
    if (name === slide?.name && wanted[name]! > 0) {
      const opens = { to: slide.to, by: wanted[name]! * (percentIn(nearest) / 100) };
      parts = nearest.mesh.parts?.map((part) => part === slide.part ? { ...part, opens } : part);
      continue;
    }
    const grows = slopes[name] ?? slopesByName(name, schema, nearest);
    for (const axis of [0, 1, 2]) stretch[axis]! *= Math.min(6, Math.max(0.15, 1 + (more * grows[axis]!) / nearest.size_mm[axis]!));
  }
  return { mesh: nearest.mesh, ...(parts && { parts }), stretch: stretch as unknown as Three, percent: percentIn(nearest), size_mm: nearest.size_mm.map((side, axis) => side * stretch[axis]!) };
}

const couldBeLength = (size?: Size) => size?.kind === undefined || size.kind === "length";

/** Until a second drawing arrives, only predict travel for one slide with one matching size and label. */
function slideOf(drawn: Drawn, schema: Record<string, Size>) {
  const [part, other] = drawn.mesh.parts?.filter(({ opens }) => opens && "by" in opens) ?? [];
  if (other || !part?.opens || !("by" in part.opens)) return;
  const { by, to } = part.opens;
  const [name, second] = Object.keys(drawn.sizes).filter((key) =>
    couldBeLength(schema[key]) &&
    /\b(?:opening distance|slide distance|travel)\b/i.test(schema[key]?.label ?? "") &&
    Math.abs(by - drawn.sizes[key]! * (percentIn(drawn) / 100)) <= Number.EPSILON * by);
  if (name && !second) return { name, part, to };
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
  if (!couldBeLength(schema[name])) return [];
  const says = (one: string) => couldBeLength(schema[one]) ? NAMED.find(([words]) => words.test(schema[one]?.label ?? ""))?.[1] ?? [] : [];
  const is = (one: string, axis: number) => Math.abs(size_mm[axis]! - sizes[one]!) <= Math.max(0.5, sizes[one]! * 0.02);
  const mine = says(name);
  const equal = [0, 1, 2].filter((axis) => is(name, axis));
  // A cup 78 wide is also 78 deep. But when there is a size called depth as well, that one is for the depth.
  const taken = (axis: number) => Object.keys(sizes).some((other) => other !== name && says(other).includes(axis) && is(other, axis));
  const good = equal.filter((axis) => mine.includes(axis) || (!taken(axis) && mine[0] !== 2));
  if (good.length) return good;
  // A lid or a foot comes on top of it: it grows by as much all the same.
  return mine.filter((axis) => size_mm[axis]! >= sizes[name]! && sizes[name]! >= size_mm[axis]! * 0.6);
}

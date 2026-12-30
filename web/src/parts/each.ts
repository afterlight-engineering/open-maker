import { Box3, BufferAttribute, BufferGeometry, Sphere, Triangle, Vector3 } from "three";
import type { AreaSelection } from "../api/types";
import type { PartGeometry } from "../viewer/geometry";
import { beginnings, posesOf } from "./pose";

/** One part of a design: the same corners on the graphics card, and only its own of them are drawn. So nothing is copied while a hand is on a slider. */
export interface OfPart extends PartGeometry {
  /** Around the part alone. `box` is the one of the whole design, so that a cut goes through all of them at one place. */
  own: Box3;
}

const windows = new WeakMap<BufferGeometry, BufferGeometry[]>();
// Stretching creates a new whole each time, but leaves the local vertices
// alone. Retain only the last set of local bounds per surface.
const known = new WeakMap<BufferGeometry, {
  whole: PartGeometry; position: BufferAttribute; version: number; counts: number[]; each: OfPart[];
}>();
const AS_IT_IS = [1, 1, 1] as const;

export function eachOf(whole: PartGeometry): OfPart[] {
  const before = known.get(whole.surface);
  const position = whole.surface.getAttribute("position") as BufferAttribute;
  const reusable = before && before.position === position && before.version === position.version &&
    before.counts.length === whole.parts.length && whole.parts.every((part, i) => part.triangles === before.counts[i]);
  if (reusable && before.whole === whole) return before.each;
  const begins = beginnings(whole.parts);
  const until = whole.parts.map((part, at) => begins[at]! + part.triangles);
  const surfaces = windowsOn(whole.surface, begins.map((from, at) => [from * 3, (until[at]! - from) * 3]));
  const edge = (triangle: number) => firstFrom(whole.sides, triangle * 3);
  const edges = windowsOn(whole.edges, begins.map((from, at) => [edge(from) * 2, (edge(until[at]!) - edge(from)) * 2]));
  const each = begins.map((from, at): OfPart => {
    const own = reusable ? before.each[at]!.own : around(position.array, from * 9, until[at]! * 9);
    for (const one of [surfaces[at]!, edges[at]!]) [one.boundingBox, one.boundingSphere] = [own, own.getBoundingSphere(new Sphere())];
    return { ...whole, surface: surfaces[at]!, edges: edges[at]!, stretch: AS_IT_IS, own };
  });
  const counts = reusable ? before.counts : whole.parts.map((part) => part.triangles);
  known.set(whole.surface, { whole, position, version: position.version, counts, each });
  return each;
}

/** They share their corners with the whole, so they are given back together with it. */
function windowsOn(whole: BufferGeometry, ranges: [number, number][]): BufferGeometry[] {
  const before = windows.get(whole);
  if (before?.length === ranges.length && before.every((one, i) =>
    one.drawRange.start === ranges[i]![0] && one.drawRange.count === ranges[i]![1] &&
    one.getAttribute("position") === whole.getAttribute("position") && one.index === whole.index)) return before;
  if (before) before.forEach((one) => one.dispose());
  else whole.addEventListener("dispose", () => windows.get(whole)?.forEach((one) => one.dispose()));
  const some = ranges.map(([from, many]) => {
    const one = new BufferGeometry();
    for (const [name, corners] of Object.entries(whole.attributes)) one.setAttribute(name, corners as BufferAttribute);
    one.setIndex(whole.index);
    one.setDrawRange(from, many);
    return one;
  });
  windows.set(whole, some);
  return some;
}

/** The first place in a rising list with this number or a larger one. */
function firstFrom(rising: Int32Array, number: number): number {
  let [low, high] = [0, rising.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if (rising[middle]! < number) low = middle + 1;
    else high = middle;
  }
  return low;
}

function around(corners: ArrayLike<number>, from: number, until: number): Box3 {
  const box = new Box3();
  const { min, max } = box;
  for (let at = from; at < until; at += 3) {
    const [x, y, z] = [corners[at]!, corners[at + 1]!, corners[at + 2]!];
    if (x < min.x) min.x = x;
    if (y < min.y) min.y = y;
    if (z < min.z) min.z = z;
    if (x > max.x) max.x = x;
    if (y > max.y) max.y = y;
    if (z > max.z) max.z = z;
  }
  return box;
}

/** The part that a spot was drawn on. */
export function nearest(whole: PartGeometry, area: AreaSelection): number {
  const middle = new Vector3(...(area.min.map((low, at) => (low + area.max[at]!) / 2) as [number, number, number]));
  const [face, on] = [new Triangle(), new Vector3()];
  const corners = whole.surface.getAttribute("position");
  const begins = beginnings(whole.parts);
  const far = eachOf(whole).map(({ own }, part) => {
    let least = Infinity;
    if (own.distanceToPoint(middle) > 1) return least;
    for (let at = begins[part]! * 3; at < (begins[part]! + whole.parts[part]!.triangles) * 3; at += 3) {
      face.setFromAttributeAndIndices(corners, at, at + 1, at + 2);
      least = Math.min(least, face.closestPointToPoint(middle, on).distanceToSquared(middle));
    }
    return least;
  });
  return far.indexOf(Math.min(...far));
}

const standing = new WeakMap<PartGeometry, PartGeometry>();

/** Its edges and its box with every joint as it stands at first. What a design without joints is anyway. */
export function asItStands(whole: PartGeometry): PartGeometry {
  if (!whole.parts.some((part) => part.bends?.at)) return whole;
  const before = standing.get(whole);
  if (before) return before;
  const poses = posesOf(whole.parts, undefined, 0, [], whole.parts.map((part) => part.bends?.at ?? 0));
  const edges = whole.edges.toNonIndexed();
  const lines = edges.getAttribute("position").array;
  const [corner, box] = [new Vector3(), new Box3()];
  eachOf(whole).forEach(({ edges, own }, at) => {
    const { start, count } = edges.drawRange;
    for (let one = start; one < start + count; one += 1) corner.fromArray(lines, one * 3).applyMatrix4(poses[at]!).toArray(lines, one * 3);
    box.union(own.clone().applyMatrix4(poses[at]!));
  });
  whole.edges.addEventListener("dispose", () => edges.dispose());
  const stands = { ...whole, edges, box };
  standing.set(whole, stands);
  return stands;
}

import { Vector3 } from "three";
import type { Mesh } from "../api/types";
import { partGeometry } from "./geometry";
import { sharpSides } from "./solid";

/**
 * What one can point at: the faces, edges and holes of a design. A mesh knows only triangles, so they are found again from how these
 * lie beside each other: flat faces first, then what bends in one direction only (a hole, a round side), then all that is left.
 */
export interface Feature {
  id: number;
  kind: "face" | "edge" | "hole";
  /** "Edge", "Hole", "Flat face". */
  name: string;
  /** "34 mm", "6 mm across", "40 × 20 mm". */
  size: string;
  low: Vector3;
  high: Vector3;
  /** Where the surface looks to, when it is flat. */
  normal: Vector3 | null;
  /** Of a hole, a pin, a round edge. */
  circle: { middle: Vector3; axis: Vector3; radius: number } | null;
  triangles: number[];
  /** One triangle that it lies on. So one knows whose it is, when the design has several parts. */
  on: number;
  /** Corners one after the other. */
  line: Vector3[];
  closed: boolean;
  /** How large it is, to walk through them from the largest to the smallest. */
  amount: number;
}

export interface Features {
  all: Feature[];
  /** For each triangle the number of its face or hole. */
  faceOf: Int32Array;
  edges: Feature[];
  holes: Feature[];
}

const SAME_PLANE = Math.cos((0.6 * Math.PI) / 180);
const BENDS = Math.cos((35 * Math.PI) / 180);
/** So much larger than what it bends into, a flat piece is a face of its own. */
const LARGER = 2.5;
/** And it is so much of all that hangs together softly. In a surface that is drawn freely nothing of this size is flat or a cylinder. */
const PART_OF_IT = 0.03;

const say = (value: number) => String(Number(value.toFixed(value < 10 ? 1 : 0)));
/** 34.2 mm stays 34.2, 34.04 is 34. */
const exact = (value: number) => String(Number(value.toFixed(1)));
const known = new WeakMap<Mesh, Features>();

export function featuresOf(mesh: Mesh): Features {
  const before = known.get(mesh);
  if (before) return before;
  const found = find(mesh);
  known.set(mesh, found);
  return found;
}

/** Triangles in one plane, and what they bend into softly. */
interface Plane {
  triangles: number[];
  area: number;
  /** Its neighbours, with one side between them and the length of all of them. */
  beside: Map<number, { side: number; long: number }>;
  /** Everything that hangs together softly with it. */
  whole: number;
}

function find(mesh: Mesh): Features {
  const { solid, surface } = partGeometry(mesh);
  const { indices, across } = solid;
  const { vertices } = mesh;
  const [normals, count] = [surface.getAttribute("normal").array as Float32Array, indices.length / 3];
  const corner = (at: number) => new Vector3(vertices[at * 3], vertices[at * 3 + 1], vertices[at * 3 + 2]);
  const normalOf = (triangle: number) => new Vector3(normals[triangle * 9], normals[triangle * 9 + 1], normals[triangle * 9 + 2]);
  const lean = (a: number, b: number) => normals[a * 9]! * normals[b * 9]! + normals[a * 9 + 1]! * normals[b * 9 + 1]! + normals[a * 9 + 2]! * normals[b * 9 + 2]!;
  const from = (side: number) => indices[side]!;
  const to = (side: number) => indices[side % 3 === 2 ? side - 2 : side + 1]!;
  const wayOf = (side: number) => corner(to(side)).sub(corner(from(side)));
  const longOf = (side: number) => {
    const [a, b] = [from(side) * 3, to(side) * 3];
    return Math.hypot(vertices[b]! - vertices[a]!, vertices[b + 1]! - vertices[a + 1]!, vertices[b + 2]! - vertices[a + 2]!);
  };
  const sharp = new Uint8Array(indices.length);
  const lines = sharpSides(solid, normals);
  for (const side of lines) {
    sharp[side] = 1;
    if (across[side]! >= 0) sharp[across[side]!] = 1;
  }

  const planeOf = new Int32Array(count).fill(-1);
  const planes = inPlanes();
  for (let side = 0; side < across.length; side += 1) {
    const other = across[side]!;
    if (other < 0 || sharp[side]) continue;
    const [a, b] = [planeOf[(side / 3) | 0]!, planeOf[(other / 3) | 0]!];
    if (a === b) continue;
    const known = planes[a]!.beside.get(b);
    if (known) known.long += longOf(side);
    else planes[a]!.beside.set(b, { side, long: longOf(side) });
  }
  const wholes = softly((at) => planes[at]!.whole < 0, (at, whole) => (planes[at]!.whole = whole));

  const faceOf = new Int32Array(count).fill(-1);
  const all: Feature[] = [];
  const taken = new Uint8Array(planes.length);
  const blank = { normal: null, circle: null, triangles: [], line: [], closed: false } satisfies Partial<Feature>;
  const put = (feature: Omit<Feature, "id" | "low" | "high" | "size" | "on"> & { size?: string; on?: number }) => {
    const [low, high] = [new Vector3(Infinity, Infinity, Infinity), new Vector3(-Infinity, -Infinity, -Infinity)];
    const id = all.length;
    for (const triangle of feature.triangles) {
      faceOf[triangle] = id;
      for (let side = triangle * 3; side < triangle * 3 + 3; side += 1) {
        const at = indices[side]! * 3;
        low.set(Math.min(low.x, vertices[at]!), Math.min(low.y, vertices[at + 1]!), Math.min(low.z, vertices[at + 2]!));
        high.set(Math.max(high.x, vertices[at]!), Math.max(high.y, vertices[at + 1]!), Math.max(high.z, vertices[at + 2]!));
      }
    }
    for (const one of feature.line) {
      low.min(one);
      high.max(one);
    }
    all.push({ id, low, high, size: `${high.clone().sub(low).toArray().map(say).join(" × ")} mm`, on: feature.triangles[0] ?? 0, ...feature });
  };
  const cornersOf = (triangles: number[]) => [...new Set(triangles.flatMap((triangle) => [indices[triangle * 3]!, indices[triangle * 3 + 1]!, indices[triangle * 3 + 2]!]))].map(corner);

  // Flat faces.
  planes.forEach((plane, at) => {
    if (plane.beside.size && (plane.area < wholes[plane.whole]! * PART_OF_IT || [...plane.beside.keys()].some((other) => planes[other]!.area * LARGER > plane.area))) return;
    taken[at] = 1;
    const normal = normalOf(plane.triangles[0]!);
    put({ ...blank, kind: "face", name: "Flat face", size: flatSize(cornersOf(plane.triangles), plane.triangles.flatMap((one) => [0, 1, 2].map((at) => corner(to(one * 3 + at)).sub(corner(from(one * 3 + at))))), normal), normal, triangles: plane.triangles, amount: plane.area });
  });

  // What is left hangs together in pieces. In each of them: what bends around one axis, and then the rest as one.
  const piece = new Int32Array(planes.length).fill(-1);
  const pieces = softly((at) => !taken[at] && piece[at]! < 0, (at, whole) => (piece[at] = whole));
  const looked = new Uint8Array(planes.length);
  planes.forEach((plane, seed) => {
    if (taken[seed] || looked[seed]) return;
    const next = [...plane.beside.keys()].find((other) => !taken[other] && !looked[other]);
    if (next === undefined) return;
    const group = around(seed, wayOf(plane.beside.get(next)!.side).normalize());
    const area = group.planes.reduce((sum, at) => sum + planes[at]!.area, 0);
    for (const at of group.planes) looked[at] = 1;
    if (group.planes.length < 3 || area < pieces[piece[seed]!]! * PART_OF_IT) return;
    // Where it goes on softly it may only be a ring of a ball. A cylinder is made of strips.
    if (group.open && group.high * group.high * group.planes.length < 2 * area) return;
    const triangles = group.planes.flatMap((at) => planes[at]!.triangles);
    const circle = circleOf(cornersOf(triangles), group.axis);
    if (!circle && group.open) return;
    for (const at of group.planes) taken[at] = 1;
    if (!circle) return put({ ...blank, kind: "face", name: "Curved face", triangles, amount: area });
    const inwards = normalOf(triangles[0]!).dot(corner(indices[triangles[0]! * 3]!).sub(circle.middle)) < 0;
    const closed = area / group.high / (2 * Math.PI * circle.radius) > 0.85;
    const name = closed ? (inwards ? "Hole" : "Round side") : inwards ? "Inner rounding" : "Rounding";
    put({ ...blank, kind: name === "Hole" ? "hole" : "face", name, size: closed ? `${exact(circle.radius * 2)} mm across` : `radius ${exact(circle.radius)} mm`, circle, triangles, closed, amount: area });
  });
  planes.forEach((_plane, seed) => {
    if (taken[seed]) return;
    taken[seed] = 1;
    const group = [seed];
    for (const at of group) {
      for (const next of planes[at]!.beside.keys()) {
        if (taken[next]) continue;
        taken[next] = 1;
        group.push(next);
      }
    }
    put({ ...blank, kind: "face", name: "Curved face", triangles: group.flatMap((at) => planes[at]!.triangles), amount: group.reduce((sum, at) => sum + planes[at]!.area, 0) });
  });

  for (const { line, side } of chains(lines, (side) => [from(side), to(side)], between, corner)) {
    const long = line.reduce((sum, one, at) => (at ? sum + one.distanceTo(line[at - 1]!) : 0), 0);
    if (long < 0.05) continue;
    const apart = line[0]!.distanceTo(line.at(-1)!);
    const closed = apart < 1e-6;
    const circle = apart > long * 0.9995 || line.length < 6 ? null : circleOf(line, planeNormal(line));
    const round = circle !== null && closed;
    put({ ...blank, kind: "edge", name: round ? "Round edge" : circle ? "Curved edge" : "Edge", size: round ? `${exact(circle.radius * 2)} mm across` : `${exact(long)} mm`, circle, line, on: (side / 3) | 0, closed, amount: long });
  }
  return { all, faceOf, edges: all.filter((one) => one.kind === "edge"), holes: all.filter((one) => one.kind === "hole") };

  function inPlanes(): Plane[] {
    const areas = new Float32Array(count);
    for (let triangle = 0; triangle < count; triangle += 1) {
      const [a, b, c] = [indices[triangle * 3]! * 3, indices[triangle * 3 + 1]! * 3, indices[triangle * 3 + 2]! * 3];
      const [ux, uy, uz] = [vertices[b]! - vertices[a]!, vertices[b + 1]! - vertices[a + 1]!, vertices[b + 2]! - vertices[a + 2]!];
      const [vx, vy, vz] = [vertices[c]! - vertices[a]!, vertices[c + 1]! - vertices[a + 1]!, vertices[c + 2]! - vertices[a + 2]!];
      areas[triangle] = Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx) / 2;
    }
    const found: Plane[] = [];
    for (const seed of Array.from(areas.keys()).sort((a, b) => areas[b]! - areas[a]!)) {
      if (planeOf[seed]! >= 0) continue;
      const plane: Plane = { triangles: [seed], area: 0, beside: new Map(), whole: -1 };
      planeOf[seed] = found.length;
      for (const triangle of plane.triangles) {
        plane.area += areas[triangle]!;
        for (let side = triangle * 3; side < triangle * 3 + 3; side += 1) {
          const other = across[side]! < 0 ? -1 : (across[side]! / 3) | 0;
          if (other < 0 || planeOf[other]! >= 0 || lean(seed, other) < SAME_PLANE) continue;
          planeOf[other] = found.length;
          plane.triangles.push(other);
        }
      }
      found.push(plane);
    }
    return found;
  }

  /** All that hangs together without a sharp edge gets the same number. Gives back how large each of these is. */
  function softly(free: (at: number) => boolean, mark: (at: number, whole: number) => void): number[] {
    const sums: number[] = [];
    for (let seed = 0; seed < planes.length; seed += 1) {
      if (!free(seed)) continue;
      const group = [seed];
      mark(seed, sums.length);
      let sum = 0;
      for (const at of group) {
        sum += planes[at]!.area;
        for (const next of planes[at]!.beside.keys()) {
          if (!free(next)) continue;
          mark(next, sums.length);
          group.push(next);
        }
      }
      sums.push(sum);
    }
    return sums;
  }

  /** From here on, everything that bends around this axis and no other. */
  function around(seed: number, axis: Vector3) {
    const upright = (at: number) => {
      const triangle = planes[at]!.triangles[0]! * 9;
      return Math.abs(normals[triangle]! * axis.x + normals[triangle + 1]! * axis.y + normals[triangle + 2]! * axis.z) < 0.02;
    };
    const group = upright(seed) ? [seed] : [];
    const inside = new Set(group);
    let [long, joints, open] = [0, 0, false];
    for (const at of group) {
      for (const [next, joint] of planes[at]!.beside) {
        if (taken[next]) continue;
        const along = Math.abs(wayOf(joint.side).normalize().dot(axis)) > 0.9995 && upright(next);
        if (!along) open = true;
        else {
          long += joint.long;
          joints += 1;
          if (!inside.has(next)) {
            inside.add(next);
            group.push(next);
          }
        }
      }
    }
    return { planes: group, axis, high: joints ? long / joints : 0, open };
  }

  /** The two faces that a side lies between, as one number. */
  function between(side: number): number {
    const own = faceOf[(side / 3) | 0]!;
    const other = across[side]! < 0 ? own : faceOf[(across[side]! / 3) | 0]!;
    return Math.min(own, other) * 1e7 + Math.max(own, other);
  }
}

/** Sides that go on into each other between the same two faces, without a corner. */
function chains(sides: Int32Array, endsOf: (side: number) => [number, number], between: (side: number) => number, corner: (at: number) => Vector3): { line: Vector3[]; side: number }[] {
  const at = new Map<number, number[]>();
  const pairs = new Map<number, number>();
  for (const side of sides) {
    pairs.set(side, between(side));
    for (const end of endsOf(side)) {
      const here = at.get(end);
      if (here) here.push(side);
      else at.set(end, [side]);
    }
  }
  const used = new Set<number>();
  const found: { line: Vector3[]; side: number }[] = [];
  for (const first of sides) {
    if (used.has(first)) continue;
    used.add(first);
    const way = endsOf(first);
    for (const forward of [true, false]) {
      let last = first;
      for (;;) {
        const end = forward ? way.at(-1)! : way[0]!;
        const next = (at.get(end) ?? []).filter((side) => side !== last && pairs.get(side) === pairs.get(first));
        if (next.length !== 1 || used.has(next[0]!)) break;
        const [a, b] = endsOf(next[0]!);
        const beyond = a === end ? b : a;
        const before = forward ? way.at(-2)! : way[1]!;
        if (corner(end).sub(corner(before)).normalize().dot(corner(beyond).sub(corner(end)).normalize()) < BENDS) break;
        used.add((last = next[0]!));
        if (forward) way.push(beyond);
        else way.unshift(beyond);
      }
    }
    found.push({ line: way.map(corner), side: first });
  }
  return found;
}

/** The plane that a closed or bent line lies in, by Newell. */
function planeNormal(line: Vector3[]): Vector3 {
  const normal = new Vector3();
  const middle = line.reduce((sum, one) => sum.add(one), new Vector3()).divideScalar(line.length);
  line.forEach((one, at) => normal.add(one.clone().sub(middle).cross(line[(at + 1) % line.length]!.clone().sub(middle))));
  return normal.lengthSq() ? normal.normalize() : new Vector3(0, 0, 1);
}

/** The circle that all of these lie on, seen along the axis. `null` when it is none. */
function circleOf(corners: Vector3[], axis: Vector3): Feature["circle"] {
  const u = new Vector3(Math.abs(axis.x) < 0.9 ? 1 : 0, Math.abs(axis.x) < 0.9 ? 0 : 1, 0).cross(axis).normalize();
  const v = axis.clone().cross(u);
  const flat = corners.map((one) => [one.dot(u), one.dot(v)] as const);
  const [mx, my] = [0, 1].map((at) => flat.reduce((all, one) => all + one[at]!, 0) / flat.length) as [number, number];
  let [suu, svv, suv, suuu, svvv, suvv, svuu] = [0, 0, 0, 0, 0, 0, 0];
  for (const [x, y] of flat) {
    const [a, b] = [x - mx, y - my];
    suu += a * a;
    svv += b * b;
    suv += a * b;
    suuu += a * a * a;
    svvv += b * b * b;
    suvv += a * b * b;
    svuu += b * a * a;
  }
  const by = 2 * (suu * svv - suv * suv);
  if (Math.abs(by) < 1e-9) return null;
  const [a, b] = [(svv * (suuu + suvv) - suv * (svvv + svuu)) / by, (suu * (svvv + svuu) - suv * (suuu + suvv)) / by];
  const radius = Math.sqrt(a * a + b * b + (suu + svv) / flat.length);
  if (flat.some(([x, y]) => Math.abs(Math.hypot(x - mx - a, y - my - b) - radius) > 0.03 + radius * 0.01)) return null;
  const along = corners.map((one) => one.dot(axis));
  const middle = u.multiplyScalar(mx + a).add(v.multiplyScalar(my + b)).addScaledVector(axis, (Math.min(...along) + Math.max(...along)) / 2);
  return { middle, axis: axis.clone(), radius };
}

/** Length and width of a flat face, or how wide it is across when it is round. */
function flatSize(corners: Vector3[], edges: Vector3[], normal: Vector3): string {
  let best: { wide: [number, number]; middle: [number, number]; u: Vector3; v: Vector3 } | null = null;
  // Along the edges of the design first, and then along its own: a face may be turned. Of all rectangles around it the smallest has a side that lies on an edge.
  const longest = new Map<number, Vector3>();
  const up = normal.clone().cross(edges[0]!);
  for (const edge of edges) {
    const half = Math.round((Math.atan2(edge.dot(up), edge.dot(edges[0]!)) * 360) / Math.PI + 720) % 180; // in half degrees, and a quarter turn is the same rectangle
    if (edge.length() > (longest.get(half)?.length() ?? 1e-6)) longest.set(half, edge);
  }
  for (const axis of [new Vector3(1, 0, 0), new Vector3(0, 1, 0), new Vector3(0, 0, 1), ...[...longest.values()].map((edge) => edge.clone().normalize())]) {
    const u = axis.addScaledVector(normal, -axis.dot(normal));
    if (u.length() < 0.1) continue;
    const v = normal.clone().cross(u.normalize());
    const [low, high] = [[Infinity, Infinity], [-Infinity, -Infinity]];
    for (const one of corners) {
      [u, v].forEach((way, at) => {
        low[at] = Math.min(low[at]!, one.dot(way));
        high[at] = Math.max(high[at]!, one.dot(way));
      });
    }
    const wide: [number, number] = [high[0]! - low[0]!, high[1]! - low[1]!];
    if (!best || wide[0] * wide[1] < best.wide[0] * best.wide[1] * 0.995 - 1e-6) best = { wide, middle: [(high[0]! + low[0]!) / 2, (high[1]! + low[1]!) / 2], u, v };
  }
  const { wide: [a, b], middle, u, v } = best!;
  if (Math.abs(a - b) < 0.02 * a) {
    const out = corners.map((one) => Math.hypot(one.dot(u) - middle[0], one.dot(v) - middle[1]) / (a / 2));
    if (out.every((one) => one < 1.02) && out.filter((one) => one > 0.98).length >= 10) return `${exact(Math.max(a, b))} mm across`;
  }
  return `${exact(Math.max(a, b))} × ${exact(Math.min(a, b))} mm`;
}

export const inWords = ({ name, size }: Pick<Feature, "name" | "size">) => `${name}, ${size}`;

/** The same for an AI, which has to find it in its program. */
export function detail({ kind, name, size, line, closed, circle, normal }: Feature): string {
  const at = (point: Vector3) => `(${point.toArray().map((one) => String(Number(one.toFixed(1)) + 0)).join(", ")})`;
  const round = circle ? `, ${circle.radius >= 0.05 ? `radius ${exact(circle.radius)} mm, ` : ""}centre ${at(circle.middle)}, axis ${at(circle.axis)}` : "";
  if (kind === "edge" && !closed) return `${name.toLowerCase()} of ${size} from ${at(line[0]!)} to ${at(line.at(-1)!)}${round}`;
  return `${name.toLowerCase()}, ${size}${round}${normal ? `, normal ${at(normal)}` : ""}`;
}

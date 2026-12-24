import { Matrix4, Quaternion, Vector3 } from "three";
import { ConvexHull, type Face } from "three/examples/jsm/math/ConvexHull.js";
import type { Mesh } from "../api/types";
import { massOf, type Point } from "./mass";
import { outline, sides, stands, TOUCH, type Flat } from "./tip";

/** One flat side of the tightest skin around a piece. A piece can only ever stand on one of these. */
interface Flank {
  normal: Vector3;
  area: number;
}

interface Skin {
  corners: Vector3[];
  flanks: Flank[];
}

const known = new WeakMap<Mesh, Skin>();
/** Faces side by side that lean less than this are one flank: 1 degree. */
const ALIKE = Math.cos(Math.PI / 180);

/** The outermost corners of a piece, in its own frame. Everything else never touches the ground. */
export function skinOf(mesh: Mesh): Skin {
  const before = known.get(mesh);
  if (before) return before;
  const points = outermost(mesh);
  const corners = new Set<Vector3>();
  const flanks: Flank[] = [];
  if (points.length > 3) {
    const seen = new Set<Face>();
    // The largest face of a flank gives its normal, for a sliver beside it leans a little.
    for (const face of new ConvexHull().setFromPoints(points).faces.sort((a, b) => b.area - a.area)) {
      if (seen.has(face)) continue;
      const flank = { normal: face.normal.clone(), area: 0 };
      flanks.push(flank);
      const all = [face];
      seen.add(face);
      for (const one of all) {
        flank.area += one.area;
        for (const at of [0, 1, 2]) {
          const edge = one.getEdge(at)!;
          corners.add(edge.head().point);
          const next = edge.twin?.face;
          if (!next || seen.has(next) || next.normal.dot(face.normal) < ALIKE) continue;
          seen.add(next);
          all.push(next);
        }
      }
    }
  }
  const skin = { corners: [...corners], flanks };
  known.set(mesh, skin);
  return skin;
}

/** A smooth piece has tens of thousands of corners that lie closer together than any printer prints. Of those in one small box the outermost stays, and one that lies on the ground. The box is as thin as the piece, or a thin wall would lose the corners it stands on. */
function outermost({ vertices }: Mesh): Vector3[] {
  if (vertices.length <= 3 * FEW) return Array.from({ length: vertices.length / 3 }, (_, at) => new Vector3().fromArray(vertices, 3 * at));
  const [low, high] = [new Vector3(Infinity, Infinity, Infinity), new Vector3(-Infinity, -Infinity, -Infinity)];
  const at = new Vector3();
  for (let from = 0; from < vertices.length; from += 3) {
    at.fromArray(vertices, from);
    low.min(at);
    high.max(at);
  }
  const middle = low.clone().add(high).divideScalar(2);
  const longest = low.distanceTo(high) / BOXES;
  const [wide, deep, tall] = high.clone().sub(low).toArray().map((side) => Math.min(longest, side / BOXES_ACROSS) || 1) as [number, number, number];
  const kept = new Map<number, number>();
  const far = (from: number) => Math.hypot(vertices[from]! - middle.x, vertices[from + 1]! - middle.y, vertices[from + 2]! - middle.z);
  for (let from = 0; from < vertices.length; from += 3) {
    const [x, y, z] = [(vertices[from]! - low.x) / wide, (vertices[from + 1]! - low.y) / deep, (vertices[from + 2]! - low.z) / tall].map((value) => Math.floor(value + 0.5)) as [number, number, number];
    const key = ((x * 1024 + y) * 1024 + z) * 2 + (vertices[from + 2]! - low.z < TOUCH / 2 ? 1 : 0);
    const before = kept.get(key);
    if (before === undefined || far(from) > far(before)) kept.set(key, from);
  }
  return [...kept.values()].map((from) => new Vector3().fromArray(vertices, from));
}

/** So few corners are all kept. A plain wall has eight, and when it stands slantwise, no box is as thin as it is. */
const FEW = 1000;
/** So many of them from one corner of the piece to the one across from it, and at least so many along each of its sides. */
const BOXES = 120;
const BOXES_ACROSS = 70;
const DOWN = new Vector3(0, 0, -1);

/** Turns the design's own frame into the one in which it stands: on that side, the middle of its outline at 0, 0 and its foot at z = 0. */
export type Standing = Matrix4;

/** How it stands when `down` of its own frame points to the ground. */
function standingOn(mesh: Mesh, down: Vector3, middle?: Flat): Standing {
  const corners = skinOf(mesh).corners;
  const pose = new Matrix4().makeRotationFromQuaternion(new Quaternion().setFromUnitVectors(down, DOWN));
  const at = corners.map((corner) => corner.clone().applyMatrix4(pose));
  const [low, high] = [new Vector3(Infinity, Infinity, Infinity), new Vector3(-Infinity, -Infinity, -Infinity)];
  at.forEach((corner) => (low.min(corner), high.max(corner)));
  const [x, y] = middle ?? [(low.x + high.x) / 2, (low.y + high.y) / 2];
  return pose.premultiply(new Matrix4().makeTranslation(-x, -y, -low.z));
}

/** Not more than this, none that looks like one before, and none from which it falls at less than 8 degrees. */
const WAYS = 5;
const STEADY = Math.tan((8 * Math.PI) / 180);

/**
 * The sides it can stand on, as it is drawn first, with `middle` at 0, 0. Many pieces are printed lying down and used standing up.
 * A round piece has many sides that are all alike, and a cube six: of those there is one.
 */
export function waysToStand(mesh: Mesh, middle?: Flat): Standing[] {
  const ways = [standingOn(mesh, DOWN, middle)];
  const seen = [looks(mesh, ways[0]!)];
  for (const { normal } of [...skinOf(mesh).flanks].sort((a, b) => b.area - a.area).slice(0, 40)) {
    const pose = standingOn(mesh, normal);
    const look = looks(mesh, pose);
    if (!look.stands || seen.some((one) => one.is.every((value, at) => Math.abs(value - look.is[at]!) <= 0.03 * Math.abs(value) + 0.5))) continue;
    seen.push(look);
    if (ways.push(pose) === WAYS) break;
  }
  return ways;
}

function looks(mesh: Mesh, pose: Standing) {
  const corners = cornersAs(mesh, pose);
  const centre = placed(massOf(mesh).centre, pose);
  const foot = outline(corners.filter(([, , z]) => z < TOUCH).map(([x, y]) => [x, y] as const));
  const spans = corners.map(([x, y]) => Math.hypot(x, y));
  return { stands: stands({ foot, centre }) && sides(foot, centre).every(({ inside }) => inside > centre[2] * STEADY), is: [Math.max(...corners.map(([, , z]) => z)), centre[2], Math.max(...spans)] };
}

export const cornersAs = (mesh: Mesh, pose: Standing): Point[] => skinOf(mesh).corners.map((corner) => placed(corner.toArray(), pose));

export function placed(point: Point, pose: Standing): Point {
  const { x, y, z } = new Vector3(...point).applyMatrix4(pose);
  return [x, y, z];
}

/** `Mass.spread` in the frame in which it stands. */
export function spreadAs([xx, xy, xz, yy, yz, zz]: readonly number[], pose: Standing): number[] {
  const turned = new Matrix4().extractRotation(pose);
  const all = new Matrix4().set(xx!, xy!, xz!, 0, xy!, yy!, yz!, 0, xz!, yz!, zz!, 0, 0, 0, 0, 1);
  const { elements } = turned.clone().multiply(all).multiply(turned.transpose());
  return [elements[0]!, elements[4]!, elements[8]!, elements[5]!, elements[9]!, elements[10]!];
}

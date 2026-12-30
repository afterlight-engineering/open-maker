import { DoubleSide, Matrix4, Mesh as Shown, MeshBasicMaterial, Raycaster, Vector2, Vector3, type Camera, type Material, type Mesh } from "three";
import type { Feature, Features } from "./features";

/** From the design's own millimetres to the screen: across, down, and how far away. */
export type Screen = (point: Vector3) => readonly [number, number, number];

/** The same for the part that a triangle belongs to, wherever that stands now. `null` when it is hidden. */
export type Where = (triangle: number) => Screen | null;

export interface Hit {
  triangle: number;
  point: Vector3;
  /** How far away, measured the same way as on the screen. */
  far: number;
}

/** So near to an edge the edge is meant, in points of the screen. */
const NEAR = 6;
/** Nobody means an edge that is no longer than this on the screen. */
const TINY = 10;

export function screenOf(camera: Camera, world: Matrix4, width: number, height: number): Screen {
  const { elements: m } = new Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(world);
  return ({ x, y, z }) => {
    const w = m[3]! * x + m[7]! * y + m[11]! * z + m[15]!;
    return [(((m[0]! * x + m[4]! * y + m[8]! * z + m[12]!) / w + 1) / 2) * width, ((1 - (m[1]! * x + m[5]! * y + m[9]! * z + m[13]!) / w) / 2) * height, w];
  };
}

/** The first place on the design, or on one of its parts, that one sees there: nothing that is cut away. */
function firstOn(camera: Camera, mesh: Mesh, x: number, y: number, width: number, height: number) {
  const ray = new Raycaster();
  ray.setFromCamera(new Vector2((x / width) * 2 - 1, 1 - (y / height) * 2), camera);
  return ray.intersectObject(mesh, false).find(({ point, object }) => (((object as Mesh).material as Material).clippingPlanes ?? []).every((plane) => plane.distanceToPoint(point) >= 0));
}

/** Where in the room the pointer lands on the design, or `null` beside it. */
export function seenAt(camera: Camera, mesh: Mesh, x: number, y: number, width: number, height: number): Vector3 | null {
  return firstOn(camera, mesh, x, y, width, height)?.point.clone() ?? null;
}

/** What lies on the screen at this place: the triangle that one sees there, and nothing that is cut away. */
export function hitAt(camera: Camera, mesh: Mesh, x: number, y: number, width: number, height: number): Hit | null {
  const hit = firstOn(camera, mesh, x, y, width, height);
  if (!hit || hit.faceIndex == null) return null;
  const point = hit.object.worldToLocal(hit.point.clone());
  return { triangle: hit.faceIndex, point, far: screenOf(camera, hit.object.matrixWorld, width, height)(point)[2] };
}

const bare = new Shown(undefined, new MeshBasicMaterial({ side: DoubleSide }));

/** Where a press puts a cut: on the skin that one sees, and where nothing is left of it, on the faint one of what was taken away. The cut face itself is no answer. */
export function pressedAt(camera: Camera, mesh: Mesh, x: number, y: number, width: number, height: number): Vector3 | null {
  const ray = new Raycaster();
  ray.setFromCamera(new Vector2((x / width) * 2 - 1, 1 - (y / height) * 2), camera);
  // The design, or its parts where they stand now.
  const each = (mesh.userData.parts as (() => Mesh[]) | undefined)?.() ?? [mesh];
  const hits = each.flatMap((one) => {
    const planes = (one.material as Material).clippingPlanes ?? [];
    bare.geometry = one.geometry;
    bare.matrixWorld.copy(one.matrixWorld);
    return ray.intersectObject(bare, false).map(({ distance, face, point }) => ({ distance, point, left: planes.every((plane) => plane.distanceToPoint(point) >= 0), inside: face !== null && face !== undefined && face.normal.clone().transformDirection(one.matrixWorld).dot(ray.ray.direction) > 0 }));
  }).sort((a, b) => a.distance - b.distance);
  const solid = hits.find(({ left }) => left);
  const hit = solid ?? hits[0];
  return hit && !solid?.inside ? hit.point : null;
}

export interface Pointed {
  feature: Feature;
  /** Where on it. */
  point: Vector3;
}

/** The edge, the hole or the face that somebody means who points here. */
export function meant({ all, faceOf, edges, holes }: Features, where: Where, hit: Hit | null, x: number, y: number): Pointed | null {
  let edge: (Pointed & { off: number; far: number }) | null = null;
  for (const feature of edges) {
    const screen = where(feature.on);
    if (!screen) continue;
    let [off, far, long] = [NEAR, 0, 0];
    let point: Vector3 | null = null;
    let before = screen(feature.line[0]!);
    for (let at = 1; at < feature.line.length; at += 1) {
      const now = screen(feature.line[at]!);
      const [dx, dy] = [now[0] - before[0], now[1] - before[1]];
      const square = dx * dx + dy * dy;
      const share = square ? Math.min(1, Math.max(0, ((x - before[0]) * dx + (y - before[1]) * dy) / square)) : 0;
      const away = Math.hypot(before[0] + dx * share - x, before[1] + dy * share - y);
      const deep = before[2] + (now[2] - before[2]) * share;
      long += Math.sqrt(square);
      // Behind what one sees there it is hidden. A little behind is allowed: beside an edge the surface goes away from it.
      if (away < off && (!hit || deep < hit.far * 1.004 + 0.3)) {
        [off, far] = [away, deep];
        point = feature.line[at - 1]!.clone().lerp(feature.line[at]!, share);
      }
      before = now;
    }
    if (point && long > TINY && (!edge || off < edge.off - 0.5 || (off < edge.off + 0.5 && far < edge.far))) edge = { feature, point, off, far };
  }
  if (edge) return edge;
  const face = hit ? all[faceOf[hit.triangle]!] : undefined;
  if (face?.kind === "hole") return { feature: face, point: hit!.point };
  return throughHole(holes, where, hit, x, y) ?? (face ? { feature: face, point: hit!.point } : null);
}

/** Whoever points into a small hole, or through any, means the hole and not what lies behind it. */
function throughHole(holes: Feature[], where: Where, hit: Hit | null, x: number, y: number): Pointed | null {
  let best: { feature: Feature; point: Vector3; wide: number } | null = null;
  for (const feature of holes) {
    const screen = where(feature.on);
    if (!screen) continue;
    const { middle, axis, radius } = feature.circle!;
    const half = Math.abs(feature.high.clone().sub(feature.low).dot(new Vector3(Math.abs(axis.x), Math.abs(axis.y), Math.abs(axis.z)))) / 2;
    const [one, other] = [middle.clone().addScaledVector(axis, half), middle.clone().addScaledVector(axis, -half)];
    const rim = screen(one)[2] < screen(other)[2] ? one : other;
    const [cx, cy, far] = screen(rim);
    const side = new Vector3(Math.abs(axis.x) < 0.9 ? 1 : 0, Math.abs(axis.x) < 0.9 ? 0 : 1, 0).cross(axis).normalize();
    const [ux, uy] = screen(rim.clone().addScaledVector(side, radius));
    const [vx, vy] = screen(rim.clone().addScaledVector(axis.clone().cross(side), radius));
    const [a, b, c, d] = [ux - cx, vx - cx, uy - cy, vy - cy];
    const by = a * d - b * c;
    if (Math.abs(by) < 1) continue; // seen from the side
    const [s, t] = [((x - cx) * d - (y - cy) * b) / by, ((y - cy) * a - (x - cx) * c) / by];
    if (s * s + t * t > 1) continue;
    const wide = 2 * Math.max(Math.hypot(a, c), Math.hypot(b, d));
    if (hit && (hit.far < far - 0.05 || wide > 48)) continue;
    if (!best || wide < best.wide) best = { feature, point: rim, wide };
  }
  return best;
}

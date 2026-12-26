import { useEffect } from "react";
import { Box3, BufferAttribute, BufferGeometry, DynamicDrawUsage, Sphere, Vector3 } from "three";
import type { BuiltRevision, Mesh } from "../api/types";
import { partsBetween, type PartOfDesign } from "../parts/pose";
import { ends, fill, sharpSides, smoothen, solidOf, type Solid } from "./solid";

export type Three = readonly [number, number, number];

export interface PartGeometry {
  mesh: Mesh;
  solid: Solid;
  surface: BufferGeometry;
  edges: BufferGeometry;
  /** The sides that `edges` draws, in the order of the triangles. */
  sides: Int32Array;
  /** Each triangle's own normal, three times over, as `surface` has them where nothing is shaded smooth. */
  flat: Float32Array;
  /** Whose the triangles are, one part after the other. Empty when it is in one. */
  parts: PartOfDesign[];
  box: Box3;
  /** Offset that puts the part centred on the plate with its base at z = 0 (model units). */
  offset: Vector3;
  /** How much longer it is shown than its mesh is, along each axis. */
  stretch: Three;
}

const AS_IT_IS: Three = [1, 1, 1];
const made = new WeakMap<Mesh, PartGeometry>();

/**
 * Flat-shaded triangles read as machined CAD; feature edges add the drawn line. Made once for each mesh. A relief, a lithophane,
 * is shaded smooth and has lines only at its own corners: it is a photo, not a machined shape.
 */
export function partGeometry(mesh: Mesh): PartGeometry {
  const before = made.get(mesh);
  if (before) return before;
  const solid = solidOf(mesh);
  const { surface, positions, normals } = surfaceFor(mesh.indices.length);
  fill(mesh.indices, mesh.vertices, positions, normals);
  const reliefs = reliefsOf(mesh.parts ?? []);
  const soft = reliefs.length ? new Uint8Array(mesh.indices.length / 3) : undefined;
  for (const [from, until] of reliefs) soft!.fill(1, from, until);
  const sides = sharpSides(solid, normals, undefined, soft);
  const flat = reliefs.length ? normals.slice() : normals;
  for (const [from, until] of reliefs) smoothen(mesh.indices, mesh.vertices, normals, from, until);
  const edges = new BufferGeometry();
  edges.setAttribute("position", new BufferAttribute(ends(sides, mesh.indices, mesh.vertices), 3));
  const part = placed({ mesh, solid, surface, edges, sides, flat, parts: mesh.parts ?? [] }, boxOf(mesh.vertices));
  made.set(mesh, part);
  return part;
}

/** The triangles of each part that says its relief: from one, until another. */
function reliefsOf(parts: PartOfDesign[]): [number, number][] {
  let at = 0;
  return parts.flatMap((part) => {
    const from = at;
    at += part.triangles;
    return part.relief ? [[from, at] as [number, number]] : [];
  });
}

function surfaceFor(corners: number) {
  const [positions, normals, surface] = [new Float32Array(corners * 3), new Float32Array(corners * 3), new BufferGeometry()];
  surface.setAttribute("position", new BufferAttribute(positions, 3));
  surface.setAttribute("normal", new BufferAttribute(normals, 3));
  return { surface, positions, normals };
}

function boxOf(vertices: ArrayLike<number>): Box3 {
  const box = new Box3();
  if (!vertices.length) return box;
  const [low, high] = [[Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity]];
  for (let at = 0; at < vertices.length; at += 1) {
    const value = vertices[at]!;
    if (value < low[at % 3]!) low[at % 3] = value;
    if (value > high[at % 3]!) high[at % 3] = value;
  }
  return box.set(new Vector3(...low), new Vector3(...high));
}

function placed(drawn: Omit<PartGeometry, "box" | "offset" | "stretch">, box: Box3, stretch = AS_IT_IS): PartGeometry {
  const round = box.getBoundingSphere(new Sphere());
  if (stretch === AS_IT_IS) for (const one of [drawn.surface, drawn.edges]) [one.boundingBox, one.boundingSphere] = [box, round];
  const middle = box.getCenter(new Vector3());
  return { ...drawn, box, offset: new Vector3(-middle.x, -middle.y, box.isEmpty() ? 0 : -box.min.z), stretch };
}

/** The same shape, drawn out along its axes. Nothing is made anew for it: the picture is only stretched. */
export function stretched(part: PartGeometry, by: Three): PartGeometry {
  const factor = new Vector3(...by);
  return placed(part, new Box3(part.box.min.clone().multiply(factor), part.box.max.clone().multiply(factor)), by);
}

/** Between two shapes with the same corners, or a little beyond them. Each new one is written over the last. */
export function blender() {
  let of: { from: Mesh; to: Mesh; vertices: Float32Array; sides: Int32Array; surface: BufferGeometry; positions: Float32Array; normals: Float32Array; edges: BufferGeometry } | null = null;
  return {
    at(from: Mesh, to: Mesh, share: number): PartGeometry {
      const first = partGeometry(from);
      if (of?.from !== from || of.to !== to) {
        const drawn = surfaceFor(from.indices.length);
        const sides = first.sides;
        const edges = new BufferGeometry();
        edges.setAttribute("position", new BufferAttribute(new Float32Array(sides.length * 6), 3));
        for (const one of [drawn.surface, edges]) for (const what of Object.values(one.attributes)) (what as BufferAttribute).setUsage(DynamicDrawUsage);
        of = { from, to, vertices: new Float32Array(from.vertices.length), sides, edges, ...drawn };
      }
      const { vertices, positions, normals, surface, edges, sides } = of;
      for (let at = 0; at < vertices.length; at += 1) vertices[at] = from.vertices[at]! + (to.vertices[at]! - from.vertices[at]!) * share;
      fill(from.indices, vertices, positions, normals);
      ends(sides, from.indices, vertices, edges.getAttribute("position").array as Float32Array<ArrayBuffer>);
      for (const one of [surface, edges]) for (const what of Object.values(one.attributes)) what.needsUpdate = true;
      return placed({ mesh: from, solid: first.solid, surface, edges, sides, flat: normals, parts: partsBetween(first.parts, to.parts ?? [], share) }, boxOf(vertices));
    },
  };
}

export function sizeOf(box: Box3): Vector3 {
  return box.getSize(new Vector3());
}

/** The shown part's geometry, built once per mesh and released when the mesh changes. */
export function usePartGeometry(built: BuiltRevision | null): PartGeometry | null {
  const geometry = built ? partGeometry(built.mesh) : null;
  useEffect(
    () => () => {
      geometry?.surface.dispose();
      geometry?.edges.dispose();
    },
    [geometry],
  );
  return geometry;
}

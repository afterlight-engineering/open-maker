import { useEffect } from "react";
import { Box3, BufferAttribute, BufferGeometry, DynamicDrawUsage, Sphere, Vector3 } from "three";
import type { BuiltRevision, Mesh } from "../api/types";
import { prefixSource } from "../live/count";
import { partsBetween, type PartOfDesign } from "../parts/pose";
import { fill, sharpSides, solidOf, type Solid } from "./solid";

export type Three = readonly [number, number, number];

export interface PartGeometry {
  mesh: Mesh;
  solid: Solid;
  surface: BufferGeometry;
  edges: BufferGeometry;
  /** The sides that `edges` draws, in the order of the triangles. */
  sides: Int32Array;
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

/** Flat-shaded triangles read as machined CAD; feature edges add the drawn line. Made once for each mesh. */
export function partGeometry(mesh: Mesh): PartGeometry {
  const before = made.get(mesh);
  if (before) return before;
  const prefix = prefixSource(mesh);
  if (prefix) {
    // Counts only drop complete, independent trailing parts. No vertex or
    // adjacent triangle in this prefix can reference a discarded part.
    const full = partGeometry(prefix);
    const end = mesh.indices.length;
    const surface = new BufferGeometry();
    for (const name of ["position", "normal"]) {
      const corners = full.surface.getAttribute(name).array.subarray(0, end * 3);
      surface.setAttribute(name, new BufferAttribute(corners, 3));
    }
    const solid = { indices: mesh.indices, across: full.solid.across.subarray(0, end) };
    const stop = full.sides.findIndex((side) => side >= end);
    const sides = full.sides.subarray(0, stop < 0 ? full.sides.length : stop);
    const edges = edgesOf(surface, sides);
    const part = placed({ mesh, solid, surface, edges, sides, parts: mesh.parts ?? [] }, boxOf(mesh.vertices));
    made.set(mesh, part);
    return part;
  }
  const solid = solidOf(mesh);
  const { surface, positions, normals } = surfaceFor(mesh.indices.length);
  fill(mesh.indices, mesh.vertices, positions, normals);
  const sides = sharpSides(solid, normals);
  const edges = edgesOf(surface, sides);
  const part = placed({ mesh, solid, surface, edges, sides, parts: mesh.parts ?? [] }, boxOf(mesh.vertices));
  made.set(mesh, part);
  return part;
}

/** Each line joins two corners already on the graphics card. Only their numbers are new. */
function edgesOf(surface: BufferGeometry, sides: Int32Array) {
  const positions = surface.getAttribute("position");
  const ends = positions.count > 65535 ? new Uint32Array(sides.length * 2) : new Uint16Array(sides.length * 2);
  sides.forEach((side, at) => {
    const next = side % 3 === 2 ? side - 2 : side + 1;
    ends[at * 2] = surface.index ? surface.index.getX(side) : side;
    ends[at * 2 + 1] = surface.index ? surface.index.getX(next) : next;
  });
  const edges = new BufferGeometry();
  edges.setAttribute("position", positions);
  edges.setIndex(new BufferAttribute(ends, 1));
  return edges;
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
  let held: { from: Mesh; vertices: Float32Array; surface: BufferGeometry; edges: BufferGeometry } | null = null;
  let of: { from: Mesh; vertices: Float32Array; sides: Int32Array; surface: BufferGeometry; positions: Float32Array; normals: Float32Array; edges: BufferGeometry } | null = null;
  function draw(from: Mesh, parts: PartOfDesign[], move: (vertices: Float32Array) => void) {
    held = null;
    const first = partGeometry(from);
    if (of?.from !== from) {
      const drawn = surfaceFor(from.indices.length);
      const { sides } = first;
      const edges = edgesOf(drawn.surface, sides);
      for (const what of Object.values(drawn.surface.attributes)) (what as BufferAttribute).setUsage(DynamicDrawUsage);
      of = { from, vertices: new Float32Array(from.vertices.length), sides, edges, ...drawn };
    }
    const { vertices, positions, normals, surface, edges, sides } = of;
    move(vertices);
    fill(from.indices, vertices, positions, normals);
    for (const what of Object.values(surface.attributes)) what.needsUpdate = true;
    return placed({ mesh: from, solid: first.solid, surface, edges, sides, parts }, boxOf(vertices));
  }
  return {
    clear() {
      of = held = null;
    },
    // A held axial preview has a single body. Keep one position per vertex
    // until the viewer chooses which triangles need flat normals this frame.
    indexed(from: Mesh, move: (display: Float32Array) => void): PartGeometry {
      of = null;
      const { solid, sides } = partGeometry(from);
      if (held?.from !== from) {
        const vertices = new Float32Array(from.vertices.length);
        const surface = new BufferGeometry().setIndex(from.indices);
        surface.setAttribute("position", new BufferAttribute(vertices, 3).setUsage(DynamicDrawUsage));
        held = { from, vertices, surface, edges: edgesOf(surface, sides) };
      }
      const { vertices, surface, edges } = held;
      move(vertices);
      surface.getAttribute("position").needsUpdate = true;
      return placed({ mesh: from, solid, surface, edges, sides, parts: [] }, boxOf(vertices));
    },
    at(from: Mesh, to: Mesh, share: number): PartGeometry {
      return draw(from, partsBetween(partGeometry(from).parts, to.parts ?? [], share), (vertices) => {
        for (let at = 0; at < vertices.length; at += 1) vertices[at] = from.vertices[at]! + (to.vertices[at]! - from.vertices[at]!) * share;
      });
    },
    /** Always start from the untouched drawing. Only the display buffers carry the estimate. */
    estimate(from: Mesh, move: (display: Float32Array) => void): PartGeometry {
      return draw(from, [], move);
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

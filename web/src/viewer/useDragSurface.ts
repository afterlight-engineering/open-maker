import { createContext, useContext, useEffect, useLayoutEffect, useMemo } from "react";
import { Box3, BufferAttribute, BufferGeometry, DynamicDrawUsage, Sphere } from "three";
import type { Mesh } from "../api/types";
import { prepare } from "./drag";
import { partGeometry, type PartGeometry } from "./geometry";
import { fill } from "./solid";

type Plan = Map<number, Uint32Array>;
const ready = new WeakMap<Mesh, Plan>();
export const DragPlan = createContext<Plan | undefined>(undefined);

/** Prepare a draw list off the UI thread. Until it's ready the original surface is usable. */
export function useDragPlan(mesh: Mesh | undefined, held: boolean) {
  useEffect(() => {
    if (!mesh || mesh.indices.length < 300_000 || ready.has(mesh) || typeof Worker === "undefined") return;
    const input = prepare(partGeometry(mesh));
    if (!input) return;
    let worker: Worker | undefined;
    try {
      worker = new Worker(new URL("./reduce.worker.ts", import.meta.url), { type: "module" });
      worker.onmessage = ({ data }: MessageEvent<Plan>) => {
        ready.set(mesh, data);
        worker?.terminate();
      };
      worker.onerror = () => worker?.terminate();
      // Positions and indices are private copies. The full renderer still owns the normals and edges.
      worker.postMessage(input, [input.vertices.buffer, input.indices.buffer]);
    } catch {
      worker?.terminate();
    }
    return () => worker?.terminate();
  }, [mesh]);
  // Never switch detail in the middle of moving the same surface.
  return useMemo(() => held && mesh ? ready.get(mesh) : undefined, [mesh, held]);
}

export function useDragSurface({ surface }: PartGeometry, enabled: boolean) {
  const plan = useContext(DragPlan);
  const corners = enabled ? plan?.get(surface.drawRange.start) : undefined;
  const index = surface.index;
  // The worker selects corners in triangle order. A moving, indexed surface
  // shares vertices between faces and lines. Expand just the displayed faces.
  const selected = useMemo(() => {
    if (!index) return corners;
    return corners ? corners.map((i) => index.getX(i)) : index.array;
  }, [corners, index]);
  const light = useMemo(() => {
    if (!selected) return;
    const draw = new BufferGeometry();
    draw.boundingBox = new Box3();
    draw.boundingSphere = new Sphere();
    for (const name of ["position", "normal"]) {
      draw.setAttribute(name, new BufferAttribute(new Float32Array(selected.length * 3), 3).setUsage(DynamicDrawUsage));
    }
    return draw;
  }, [selected]);
  const source = surface.getAttribute("position") as BufferAttribute;
  useLayoutEffect(() => {
    if (!light || !selected) return;
    const positions = light.getAttribute("position"), normals = light.getAttribute("normal");
    fill(selected, source.array, positions.array as Float32Array, normals.array as Float32Array);
    positions.needsUpdate = normals.needsUpdate = true;
    // The source already encloses every retained corner, including deformations.
    if (surface.boundingBox) light.boundingBox?.copy(surface.boundingBox);
    else light.computeBoundingBox();
    if (surface.boundingSphere) light.boundingSphere?.copy(surface.boundingSphere);
    else light.computeBoundingSphere();
  }, [light, selected, source, source.version, surface]);
  useEffect(() => () => light?.dispose(), [light]);
  return light ?? surface;
}

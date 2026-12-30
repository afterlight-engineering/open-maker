import { useStore, type ThreeEvent } from "@react-three/fiber";
import { useEffect, useRef, useState } from "react";
import { Plane, Raycaster, Vector2, Vector3 } from "three";
import type { PlateOverview } from "../printing/usePlates";

type Drag = { index: number; x: number; y: number; plate: number };

/** Drag on the horizontal plane through the hit, keeping the grabbed point under
 * the cursor even in perspective. Only the drop goes to the layout validator. */
export function usePlateDrag(overview: PlateOverview, positions: Vector3[]) {
  const { edit, placements, size: [width, depth], locked } = overview;
  const store = useStore();
  const [moving, setMoving] = useState<Drag>();
  const cancel = useRef<() => void>(undefined);
  useEffect(() => () => cancel.current?.(), [edit, locked]);

  function start(event: ThreeEvent<PointerEvent>, index: number) {
    const part = placements[index]!;
    if (!edit || !part.size || edit.loading || locked || event.button !== 0 || cancel.current) return;
    const { point, camera, pointerId } = event;
    const canvas = event.nativeEvent.target;
    if (!(canvas instanceof HTMLCanvasElement)) return;
    event.stopPropagation();
    const controls = store.getState().controls as { enabled: boolean } | null;
    const enabled = controls?.enabled ?? false;
    if (controls) controls.enabled = false;
    canvas.setPointerCapture(pointerId);
    canvas.style.cursor = "grabbing";
    const plane = new Plane(new Vector3(0, 1, 0), -point.y);
    const bedPlane = new Plane(new Vector3(0, 1, 0), 0);
    const ray = new Raycaster();
    const bedAt = (x: number, z: number) =>
      positions.findIndex((p) => Math.abs(x - p.x) <= width / 2 && Math.abs(z - p.z) <= depth / 2);
    const origin = positions[part.plate - 1]!;
    const [x, y] = part.center;
    // Round inwards to the same millimetre precision as the saved layout.
    const inset = (side: number) => Math.ceil((side / 2 + edit.margin) * 1000) / 1000;
    const left = inset(part.size[0]), front = inset(part.size[1]);
    const listeners = new AbortController();
    const { signal } = listeners;
    let moved = false;

    const move = (e: PointerEvent) => {
      if (e.pointerId !== pointerId) return;
      if (!moved && Math.hypot(e.clientX - event.clientX, e.clientY - event.clientY) < 4) return;
      moved = true;
      const rect = canvas.getBoundingClientRect();
      ray.setFromCamera(new Vector2(2 * (e.clientX - rect.left) / rect.width - 1, 1 - 2 * (e.clientY - rect.top) / rect.height), camera);
      const hit = ray.ray.intersectPlane(plane, new Vector3());
      if (!hit) return;
      const cx = origin.x + x - width / 2 + hit.x - point.x;
      const cz = origin.z + depth / 2 - y + hit.z - point.z;
      // An off-centre grip or perspective can push the centre past an edge
      // while the pointer is still over the plate. Keep the whole part on it.
      let at = bedAt(cx, cz);
      if (at < 0) at = bedAt(hit.x, hit.z);
      if (at < 0) {
        const below = ray.ray.intersectPlane(bedPlane, new Vector3());
        if (below) at = bedAt(below.x, below.z);
      }
      if (at < 0) {
        // Follow the hand across gaps. Dropping outside a plate cancels the move.
        setMoving({ index, x: cx - origin.x + width / 2, y: origin.z - cz + depth / 2, plate: part.plate });
        return;
      }
      const bed = positions[at]!;
      const next = { index, plate: at + 1,
        x: Math.max(left, Math.min(width - left, cx - bed.x + width / 2)),
        y: Math.max(front, Math.min(depth - front, bed.z - cz + depth / 2)) };
      setMoving(next);
      return next;
    };
    const stop = () => {
      listeners.abort();
      cancel.current = undefined;
      if (controls) controls.enabled = enabled;
      if (canvas.hasPointerCapture(pointerId)) canvas.releasePointerCapture(pointerId);
      canvas.style.cursor = "";
      setMoving(undefined);
    };
    cancel.current = stop;
    window.addEventListener("pointermove", move, { signal });
    window.addEventListener("pointerup", (e) => {
      if (e.pointerId !== pointerId) return;
      const drop = move(e);
      stop();
      if (drop) edit.place(drop.plate, drop.x, drop.y, index);
    }, { signal });
    window.addEventListener("pointercancel", (e) => { if (e.pointerId === pointerId) stop(); }, { signal });
    canvas.addEventListener("lostpointercapture", (e) => { if (e.pointerId === pointerId) stop(); }, { signal });
    window.addEventListener("blur", stop, { signal });
    window.addEventListener("keydown", (e) => { if (e.key === "Escape") stop(); }, { signal });
  }
  return { start, moving };
}

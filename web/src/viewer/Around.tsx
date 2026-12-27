import { useThree } from "@react-three/fiber";
import { useEffect, type RefObject } from "react";
import type { Mesh } from "three";
import type { Aims } from "./aim";
import { seenAt } from "./pick";

/** A double press on the design: from now on it turns around that point. On the empty ground: all of it fills the view again. */
export function Around({ surface, aims, enabled, onTurned }: { surface: RefObject<Mesh | null>; aims: RefObject<Aims | null>; enabled: boolean; onTurned: () => void }) {
  const { camera, gl } = useThree();
  const listens = useHand();
  useEffect(() => {
    if (!enabled || !listens) return;
    const picture = gl.domElement;
    const twice = (event: MouseEvent) => {
      const { left, top } = picture.getBoundingClientRect();
      const point = surface.current ? seenAt(camera, surface.current, event.clientX - left, event.clientY - top, picture.clientWidth, picture.clientHeight) : null;
      if (point) aims.current?.at(point);
      else aims.current?.fill(null);
      onTurned();
    };
    listens.addEventListener("dblclick", twice);
    return () => listens.removeEventListener("dblclick", twice);
  }, [aims, camera, enabled, gl, listens, onTurned, surface]);
  return null;
}

/**
 * What hears the hand: the box around the picture, as for turning it. Turning holds on to the pointer there, so the picture itself would not
 * hear where a press ends, nor a double press.
 */
export function useHand(): HTMLElement | null {
  return useThree((state) => (state.events.connected as HTMLElement | undefined) ?? state.gl.domElement);
}

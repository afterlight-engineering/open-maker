import { Html, Line } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import type { Mesh as Shown } from "three";
import type { BuiltRevision, Mesh } from "../api/types";
import { teller, type Teller } from "../lib/teller";
import { useDark } from "../start/look";
import { useScene } from "../themes/on";
import { useHand } from "./Around";
import type { Feature } from "./features";
import { added, apart, mm, pointOf, saysOf, type End } from "./measuring";
import { DRAWN_OVER, drawnBy, HoverGlow, Pointer, type Finder } from "./Pointer";

/** A press that moved further than this, in points, turned the design. */
const STILL = 4;

export interface Measuring {
  on: boolean;
  start: () => void;
  stop: () => void;
  /** What the bar says. */
  says: string;
  /** Goes inside the picture. */
  probe: ReactNode;
}

/** "Measure": the sizes around it, and between two points that somebody presses. The design can still be turned meanwhile. */
export function useMeasure({ built, surface }: { built: BuiltRevision | null; surface: RefObject<Shown | null> }): Measuring {
  const [state, setState] = useState<{ revision: string | null; ends: End[] } | null>(null);
  const [hover] = useState(() => teller<Feature | null>(null));
  const revision = built?.revision ?? null;
  // Another version has other points.
  const ends = state?.revision === revision ? state.ends : [];
  const take = useCallback((end: End) => setState((now) => ({ revision, ends: added(now?.revision === revision ? now.ends : [], end) })), [revision]);
  return {
    on: state !== null,
    start: () => setState({ revision, ends: [] }),
    stop: () => setState(null),
    says: saysOf(ends),
    probe: state && built ? <Probe key={revision} mesh={built.mesh} surface={surface} ends={ends} hover={hover} onEnd={take} /> : null,
  };
}

function Probe({ mesh, surface, ends, hover, onEnd }: { mesh: Mesh; surface: RefObject<Shown | null>; ends: End[]; hover: Teller<Feature | null>; onEnd: (end: End) => void }) {
  const finder = useRef<Finder | null>(null);
  const find = useCallback((one: Finder | null) => void (finder.current = one), []);
  const { gl, invalidate } = useThree();
  const listens = useHand();
  useEffect(() => {
    if (!listens) return;
    const picture = gl.domElement;
    const on = (event: PointerEvent) => {
      const { left, top } = picture.getBoundingClientRect();
      return [event.clientX - left, event.clientY - top] as const;
    };
    let pressed: PointerEvent | null = null;
    let frame = 0;
    const cancel = () => { pressed = null; };
    const press = (event: PointerEvent) => {
      pressed = event.isPrimary && event.button === 0 ? event : null;
    };
    const stillAt = (event: PointerEvent) => pressed && event.pointerId === pressed.pointerId &&
      Math.hypot(event.clientX - pressed.clientX, event.clientY - pressed.clientY) <= STILL;
    const lift = (event: PointerEvent) => {
      const still = stillAt(event);
      pressed = null;
      if (!still || !finder.current || !surface.current) return;
      const [x, y] = on(event);
      const pointed = finder.current.at(x, y);
      const shown = pointed && drawnBy(surface.current, pointed.feature.on);
      if (!pointed || !shown) return;
      const at = pointOf(pointed, finder.current.screen(pointed.feature), x, y);
      onEnd({ at, seen: shown.localToWorld(at.clone()) });
    };
    // While nothing is pressed, what a press would take glows: the edge, the hole or the face.
    const move = (event: PointerEvent) => {
      window.cancelAnimationFrame(frame);
      if (pressed && !stillAt(event)) cancel();
      if (event.buttons) return hover.say(null);
      frame = window.requestAnimationFrame(() => hover.say(finder.current?.at(...on(event))?.feature ?? null));
    };
    listens.addEventListener("pointerdown", press);
    listens.addEventListener("pointerup", lift);
    listens.addEventListener("pointercancel", cancel);
    listens.addEventListener("pointermove", move);
    return () => {
      window.cancelAnimationFrame(frame);
      listens.removeEventListener("pointerdown", press);
      listens.removeEventListener("pointerup", lift);
      listens.removeEventListener("pointercancel", cancel);
      listens.removeEventListener("pointermove", move);
      hover.say(null);
    };
  }, [gl, hover, listens, onEnd, surface]);
  useEffect(() => invalidate(), [ends, invalidate]);
  const colour = useScene(useDark()).measure;
  const [from, to] = ends;
  return (
    <>
      <Pointer surface={surface} mesh={mesh} onReady={find} />
      <HoverGlow on={hover} surface={surface} mesh={mesh} />
      {ends.map((end, at) => <Html key={at} position={end.seen} center zIndexRange={[3, 0]} className="measure-end" />)}
      {from && to ? (
        <>
          {/* over everything, so that it shows also between two walls */}
          <Line points={[from.seen, to.seen]} color={colour} lineWidth={2} depthTest={false} renderOrder={6} layers={DRAWN_OVER} />
          <Html position={from.seen.clone().lerp(to.seen, 0.5)} center zIndexRange={[3, 0]} className="size-mark">{mm(apart(from.at, to.at).long)} mm</Html>
        </>
      ) : null}
    </>
  );
}

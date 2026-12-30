import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useEscape } from "../lib/keyboard";
import type { ScreenRect } from "./area";
import { inWords, type Feature } from "./features";
import type { Pointed } from "./pick";
import type { Finder } from "./Pointer";
import styles from "./Viewer.module.css";

const CLICK_PX = 6; // a drag shorter than this is a click
const CLICK_PATCH_PX = 16; // a click beside every face selects this square around the pointer

interface SelectLayerProps {
  finder: Finder | null;
  /** To walk through them with the keyboard. */
  features: () => Feature[];
  onHover: (feature: Feature | null) => void;
  onFeature: (pointed: Pointed) => void;
  onSelect: (rect: ScreenRect) => void;
  onCancel: () => void;
}

/** Covers the canvas while selecting: what the pointer is on says its name, a click takes it, a drag takes a rectangle. The arrow keys go from one to the next. Esc cancels. */
export function SelectLayer({ finder, features, onHover, onFeature, onSelect, onCancel }: SelectLayerProps) {
  const layer = useRef<HTMLDivElement>(null);
  const tag = useRef<HTMLSpanElement>(null);
  const [start, setStart] = useState<[number, number] | null>(null);
  const [rect, setRect] = useState<ScreenRect | null>(null);
  const [on, setOn] = useState<Pointed | null>(null);
  const [drawing, setDrawing] = useState(finder);
  if (drawing !== finder) {
    setDrawing(finder);
    setStart(null);
    setRect(null);
    setOn(null);
  }
  const frame = useRef(0);
  const walked = useRef(-1);
  const pointer = useRef<[number, number] | null>(null);

  useEscape(onCancel);
  useEffect(() => {
    layer.current?.focus({ preventScroll: true });
  }, []);

  const local = (event: PointerEvent): [number, number] => {
    const bounds = layer.current?.getBoundingClientRect();
    return [event.clientX - (bounds?.left ?? 0), event.clientY - (bounds?.top ?? 0)];
  };
  const between = ([ax, ay]: [number, number], [bx, by]: [number, number]): ScreenRect => ({
    x: Math.min(ax, bx),
    y: Math.min(ay, by),
    width: Math.abs(bx - ax),
    height: Math.abs(by - ay),
  });
  const show = useCallback((pointed: Pointed | null, [x, y]: readonly [number, number]) => {
    if (tag.current) {
      tag.current.style.setProperty("--point-x", `${Math.round(x)}px`);
      tag.current.style.setProperty("--point-y", `${Math.round(y)}px`);
    }
    onHover(pointed?.feature ?? null);
    setOn(pointed);
  }, [onHover]);

  const stopDrag = () => {
    setStart(null);
    setRect(null);
  };

  // The pointer may already be over the design when the fine drawing arrives.
  useEffect(() => {
    walked.current = -1;
    frame.current = window.requestAnimationFrame(() => {
      const here = pointer.current;
      show(here && finder ? finder.at(...here) : null, here ?? [0, 0]);
    });
    return () => {
      window.cancelAnimationFrame(frame.current);
      onHover(null);
    };
  }, [finder, onHover, show]);

  const walk = (event: KeyboardEvent) => {
    const way = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (event.key === "Enter" && finder && on) return onFeature(on);
    if (!way || !finder) return;
    event.preventDefault();
    window.cancelAnimationFrame(frame.current);
    pointer.current = null;
    const { screen } = finder;
    const all = features().filter(screen); // those that are hidden are passed over
    if (!all.length) return;
    walked.current = (walked.current + way + all.length) % all.length;
    const feature = all[walked.current]!;
    const point = feature.line.length ? feature.line[feature.line.length >> 1]! : feature.low.clone().add(feature.high).multiplyScalar(0.5);
    const [x, y] = screen(feature)!(point);
    show({ feature, point }, [x, y]);
  };

  return (
    <div
      ref={layer}
      className={styles.selectLayer}
      role="application"
      tabIndex={0}
      aria-label="Point at the design. The arrow keys go through its faces, holes and edges, and Enter takes one."
      onKeyDown={walk}
      onPointerDown={(event) => {
        if (!finder) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        setStart(local(event));
        setRect(null);
      }}
      onPointerMove={(event) => {
        const here = local(event);
        pointer.current = here;
        if (start) setRect(between(start, here));
        window.cancelAnimationFrame(frame.current); // once for each picture, however often the hand says something
        const held = start !== null && Math.hypot(here[0] - start[0], here[1] - start[1]) >= CLICK_PX;
        frame.current = window.requestAnimationFrame(() => show(held ? null : (finder?.at(...here) ?? null), here));
      }}
      onPointerCancel={stopDrag}
      onLostPointerCapture={stopDrag}
      onPointerLeave={() => {
        pointer.current = null;
        window.cancelAnimationFrame(frame.current);
        show(null, [0, 0]);
      }}
      onPointerUp={(event) => {
        if (!start || !finder) return;
        const end = local(event);
        const drawn = between(start, end);
        stopDrag();
        const isClick = drawn.width < CLICK_PX && drawn.height < CLICK_PX;
        const pointed = isClick ? finder.at(...end) : null;
        if (pointed) onFeature(pointed);
        else onSelect(isClick ? { x: end[0] - CLICK_PATCH_PX / 2, y: end[1] - CLICK_PATCH_PX / 2, width: CLICK_PATCH_PX, height: CLICK_PATCH_PX } : drawn);
      }}
    >
      {rect ? <div className={styles.marquee} style={{ left: rect.x, top: rect.y, width: rect.width, height: rect.height }} /> : null}
      <span ref={tag} className="point-tag" role="status" data-on={on !== null || undefined}>{on ? inWords(on.feature) : ""}</span>
    </div>
  );
}

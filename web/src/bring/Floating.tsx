import { useEffect, useLayoutEffect, useRef, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import type { Spot } from "./place";

interface FloatingProps {
  /** Where it goes, for its own size and that of the window. */
  where: (size: { width: number; height: number }, window: { width: number; height: number }) => Spot | null;
  list: RefObject<HTMLDivElement | null>;
  label: string;
  role?: "menu" | "listbox";
  id?: string;
  /** Which list it is, for its width. */
  of: string;
  onKeyDown?: (event: KeyboardEvent) => void;
  onPointerEnter?: () => void;
  children: ReactNode;
}

/** A list over everything else. It hangs on the page itself and in none of its parts, so no card and no column can cover it or cut it off. */
export function Floating({ where, list, label, role = "menu", id, of, onKeyDown, onPointerEnter, children }: FloatingProps) {
  const put = useRef(() => undefined as void);
  useLayoutEffect(() => {
    put.current = () => {
      const box = list.current;
      if (!box) return;
      const spot = where({ width: box.offsetWidth, height: box.scrollHeight }, { width: window.innerWidth, height: window.innerHeight });
      if (spot) Object.assign(box.style, { left: `${spot.left}px`, top: `${spot.top}px`, maxHeight: `${spot.maxHeight}px`, transformOrigin: spot.from });
    };
    put.current();
  });
  useEffect(() => {
    const again = () => put.current();
    const grows = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(again);
    if (list.current) grows?.observe(list.current);
    window.addEventListener("resize", again);
    document.addEventListener("scroll", again, true);
    return () => {
      grows?.disconnect();
      window.removeEventListener("resize", again);
      document.removeEventListener("scroll", again, true);
    };
  }, [list]);
  return createPortal(
    <div ref={list} id={id} className="card pop floating" data-of={of} role={role} aria-label={label} onKeyDown={onKeyDown} onPointerEnter={onPointerEnter}>
      {children}
    </div>,
    document.body,
  );
}

/** Where a list stands, also while it still grows out of its button. */
export const edgesOf = (list: HTMLElement) => ({ left: list.offsetLeft, top: list.offsetTop, right: list.offsetLeft + list.offsetWidth, bottom: list.offsetTop + list.offsetHeight });

const LINES = "[role^='menuitem']:not([aria-disabled='true'])";

/** Up, down, and to both ends. Says whether it was one of those keys. */
export function walk(event: KeyboardEvent, list: HTMLElement | null): boolean {
  const lines = [...(list?.querySelectorAll<HTMLElement>(LINES) ?? [])];
  const at = lines.indexOf(document.activeElement as HTMLElement);
  const to = { ArrowDown: (at + 1) % lines.length, ArrowUp: at < 0 ? lines.length - 1 : (at - 1 + lines.length) % lines.length, Home: 0, End: lines.length - 1 }[event.key];
  if (to === undefined || !lines.length) return false;
  event.preventDefault();
  lines[to]?.focus();
  return true;
}

export const first = (list: HTMLElement | null) => list?.querySelector<HTMLElement>(LINES)?.focus({ preventScroll: true });

/** A press anywhere else. */
export function usePressElsewhere(active: boolean, inside: RefObject<HTMLElement | null>[], away: () => void) {
  const does = useRef({ inside, away });
  useEffect(() => {
    does.current = { inside, away };
  });
  useEffect(() => {
    if (!active) return;
    const press = (event: PointerEvent) => {
      if (!does.current.inside.some((one) => one.current?.contains(event.target as Node))) does.current.away();
    };
    document.addEventListener("pointerdown", press, true);
    return () => document.removeEventListener("pointerdown", press, true);
  }, [active]);
}

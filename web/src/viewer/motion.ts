import { useSyncExternalStore } from "react";

/** Cubic ease-in-out: every viewer motion starts and lands softly. */
export function easeInOut(x: number): number {
  const t = Math.min(1, Math.max(0, x));
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

/** Quintic ease-out: camera flights and the print-in reveal arrive quickly and settle. */
export function easeOutQuint(x: number): number {
  return 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 5);
}

/** Moves a 0–1 presence value toward its target at a constant rate; ease the result for display. */
export function approach(current: number, target: number, delta: number, seconds: number): number {
  const step = delta / seconds;
  return target > current ? Math.min(target, current + step) : Math.max(target, current - step);
}

const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";

function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia?.(REDUCED_MOTION);
  query?.addEventListener("change", onChange);
  return () => query?.removeEventListener("change", onChange);
}

/** Follows the system's Reduce Motion setting, including changes while Open Maker is open. */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia?.(REDUCED_MOTION).matches === true,
    () => false,
  );
}

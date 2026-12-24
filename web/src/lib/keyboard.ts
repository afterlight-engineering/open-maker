import { useEffect, useRef } from "react";

/** Escape closes only what lies on top: a selection, a menu, a side panel. */
const escapeLayers: { current: () => void }[] = [];

function onEscape(event: KeyboardEvent) {
  if (event.key !== "Escape") return;
  const top = escapeLayers.at(-1);
  if (!top) return;
  event.preventDefault();
  top.current();
}

/** While ``active``, Escape calls ``close``, unless a layer opened later is still open. */
export function useEscape(close: () => void, active = true): void {
  const run = useRef(close);
  useEffect(() => {
    run.current = close;
  });
  useEffect(() => {
    if (!active) return;
    if (escapeLayers.length === 0) document.addEventListener("keydown", onEscape);
    escapeLayers.push(run);
    return () => {
      escapeLayers.splice(escapeLayers.indexOf(run), 1);
      if (escapeLayers.length === 0) document.removeEventListener("keydown", onEscape);
    };
  }, [active]);
}

/** ⌘Z and ⇧⌘Z, or with Ctrl. While somebody writes they belong to the words, and in the number of a size only until it is taken. */
export function useStepKeys(undo: (() => void) | undefined, redo: (() => void) | undefined, active: boolean): void {
  const now = useRef({ undo, redo });
  useEffect(() => {
    now.current = { undo, redo };
  });
  useEffect(() => {
    if (!active) return;
    const press = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "z" || !(event.metaKey || event.ctrlKey) || event.altKey) return;
      if ((event.target as HTMLElement).closest("textarea, input:not([type=range]):not([data-taken])")) return;
      event.preventDefault();
      now.current[event.shiftKey ? "redo" : "undo"]?.();
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  }, [active]);
}

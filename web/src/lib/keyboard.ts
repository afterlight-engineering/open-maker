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

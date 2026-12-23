import { useEffect, useRef } from "react";

/**
 * Keyboard coordination without reaching into the DOM.
 * - Escape closes only the topmost open layer (a selection, a menu, a side panel).
 * - A shortcut runs the most recently mounted control that registered it.
 */

interface Entry {
  run: { current: () => void };
  enabled: { current: boolean };
}

const escapeLayers: Entry["run"][] = [];
const shortcuts = new Map<string, Entry[]>();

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

/** Offers ``run`` for ``shortcut`` (for example "Meta+Enter") while mounted; ``enabled`` mirrors the control's state. */
export function useShortcut(shortcut: string | undefined, run: () => void, enabled: boolean): void {
  const entry = useRef<Entry>({ run: { current: run }, enabled: { current: enabled } });
  useEffect(() => {
    entry.current.run.current = run;
    entry.current.enabled.current = enabled;
  });
  useEffect(() => {
    if (!shortcut) return;
    const current = entry.current;
    shortcuts.set(shortcut, [...(shortcuts.get(shortcut) ?? []), current]);
    return () => {
      shortcuts.set(shortcut, (shortcuts.get(shortcut) ?? []).filter((item) => item !== current));
    };
  }, [shortcut]);
}

/** "ran", "disabled" (a control offers it but cannot act now) or "none" (nothing offers it). */
export function runShortcut(shortcut: string): "ran" | "disabled" | "none" {
  const entry = shortcuts.get(shortcut)?.at(-1);
  if (!entry) return "none";
  if (!entry.enabled.current) return "disabled";
  entry.run.current();
  return "ran";
}

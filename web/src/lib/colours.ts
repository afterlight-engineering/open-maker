import { useSyncExternalStore } from "react";

/** The colours on the screen. A file has none: the filament decides. */
export const COLOURS: [string, string][] = [["#7fb8ad", "Teal"], ["#f3f1ea", "White"], ["#3a3b3d", "Black"], ["#7d8791", "Grey"], ["#c0392b", "Red"], ["#e98b2d", "Orange"], ["#6b6a3c", "Olive"], ["#f2a9b8", "Pink"]];

const KEY = "open-maker.colours";
const hearing = new Set<() => void>();
let painted = kept();

/** All colours of a design in one text: its own, and then a line for each part that has another one. */
export const allOf = (its: string, parts: Record<string, string> = {}) => [its, ...Object.entries(parts).map((one) => one.join("\t")).sort()].join("\n");
export const mainOf = (all: string) => all.split("\n")[0]!;
export const partsOf = (all: string) => new Map(all.split("\n").slice(1).map((one) => one.split("\t") as [string, string]));

/** Every design keeps the colours that somebody gave it, here in this browser. */
export const colourOf = (design: string | null) => (design && painted[design]) || COLOURS[0]![0];

export function paint(design: string, colour: string) {
  painted = { ...painted, [design]: colour };
  try {
    window.localStorage.setItem(KEY, JSON.stringify(painted));
  } catch {
    // Then it is teal again next time.
  }
  for (const tell of hearing) tell();
}

export const useColour = (design: string | null) => useSyncExternalStore(listen, () => colourOf(design));

function listen(tell: () => void) {
  hearing.add(tell);
  return () => void hearing.delete(tell);
}

function kept(): Record<string, string> {
  try {
    const found: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    return Object.fromEntries(Object.entries(found as object).filter(([, colour]) => /^#[0-9a-f]{6}(\n.+\t#[0-9a-f]{6})*$/.test(String(colour))));
  } catch {
    return {};
  }
}

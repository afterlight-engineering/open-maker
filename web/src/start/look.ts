import { useSyncExternalStore } from "react";
import { putOn, soften } from "../themes/on";

/** Light, dark, or as the computer has it. Kept on this computer. */
export type Look = "light" | "dark" | "auto";

const KEY = "open-maker.look";
const night = () => (typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null);
const told = new Set<() => void>();

export function chosenLook(): Look {
  try {
    const kept = window.localStorage.getItem(KEY);
    return kept === "light" || kept === "dark" ? kept : "auto";
  } catch {
    return "auto";
  }
}

export const isDark = () => document.documentElement.dataset.look === "dark";

/** Puts the look on the page, with its theme. `public/first.js` did the same before the first picture, so that nobody sees a white flash at night. */
export function applyLook() {
  const look = chosenLook();
  document.documentElement.dataset.look = look === "auto" ? (night()?.matches ? "dark" : "light") : look;
  putOn();
  told.forEach((tell) => tell());
}

export function chooseLook(look: Look) {
  try {
    window.localStorage.setItem(KEY, look);
  } catch {
    // Then it is as the computer has it next time.
  }
  soften(applyLook);
}

export function watchTheComputer() {
  applyLook();
  night()?.addEventListener("change", applyLook);
}

const listen = (tell: () => void) => (told.add(tell), () => void told.delete(tell));
export const useDark = () => useSyncExternalStore(listen, isDark);
export const useLook = () => useSyncExternalStore(listen, chosenLook);

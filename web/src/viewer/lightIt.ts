import { useSyncExternalStore } from "react";
import type { Version } from "../api/types";

/**
 * "Light it", for each design: on or off, as somebody last set it, in the bar under the design or in Adjust. Until then a lamp with a
 * photo in it is shown lit, for that is how one wants to see a lithophane. It lives outside of React, so both buttons are the same one.
 */
const set = new Map<string, boolean>();
const hearing = new Set<() => void>();

const listen = (tell: () => void) => {
  hearing.add(tell);
  return () => void hearing.delete(tell);
};

export function lightIt(design: string, on: boolean) {
  set.set(design, on);
  hearing.forEach((tell) => tell());
}

/** Whether a photo is in it now: a size that is one of My lithophanes, and not "" for none. */
export function photoIn(version: Pick<Version, "schema" | "sizes"> | null | undefined): boolean {
  if (!version) return false;
  return Object.entries(version.schema).some(([name, size]) => size.lithophane !== undefined && String(version.sizes[name] ?? size.value ?? "") !== "");
}

/** On or off for this design. ``photo``: what it is until somebody chooses. */
export function useLightIt(design: string | null, photo: boolean): boolean {
  const chosen = useSyncExternalStore(listen, () => (design === null ? undefined : set.get(design)));
  return chosen ?? photo;
}

/** For the tests: as when the page was just opened. */
export function forgetLightIt() {
  set.clear();
  hearing.forEach((tell) => tell());
}

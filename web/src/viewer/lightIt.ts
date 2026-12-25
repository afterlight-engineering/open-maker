import { useSyncExternalStore } from "react";

/**
 * "Light it", for each design: on or off, as somebody last set it, in the bar under the design or in Adjust. Until then it is off: a
 * lithophane is first seen as it comes off the printer, white plastic, and lit when somebody asks. It lives outside of React, so both
 * buttons are the same one.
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

/** On or off for this design: off until somebody turns it on. */
export function useLightIt(design: string | null): boolean {
  return useSyncExternalStore(listen, () => (design === null ? false : (set.get(design) ?? false)));
}

/** For the tests: as when the page was just opened. */
export function forgetLightIt() {
  set.clear();
  hearing.forEach((tell) => tell());
}

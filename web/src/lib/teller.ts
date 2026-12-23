import { useSyncExternalStore } from "react";

/** Something that changes with nearly every movement of the hand. Only those who listen are drawn anew, and not the whole page. */
export interface Teller<T> {
  now: () => T;
  say: (what: T) => void;
  listen: (hear: () => void) => () => void;
}

export function teller<T>(first: T): Teller<T> {
  let what = first;
  const hearing = new Set<() => void>();
  return {
    now: () => what,
    say: (next) => {
      if (Object.is(next, what)) return;
      what = next;
      for (const hear of hearing) hear();
    },
    listen: (hear) => {
      hearing.add(hear);
      return () => void hearing.delete(hear);
    },
  };
}

export const useTold = <T,>({ listen, now }: Teller<T>): T => useSyncExternalStore(listen, now, now);

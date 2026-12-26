import { useSyncExternalStore } from "react";

/** Whoever gives the page on a server writes it into its first line, so that it is known before anything answers. */
let is = document.documentElement.dataset.hosted !== undefined;
const hearing = new Set<() => void>();

/** Open Maker runs on a server, and not on the computer that shows this page. `/api/health` says so (`open_maker/hosted.py`). */
export const isHosted = () => is;

/** The page was there before its Open Maker: whoever stands in front gave it, and wrote into its first line what it has to know. */
export const isAhead = () => document.documentElement.dataset.version !== undefined;

export function setHosted(now: boolean) {
  if (now === is) return;
  is = now;
  for (const tell of hearing) tell();
}

const listen = (tell: () => void) => {
  hearing.add(tell);
  return () => void hearing.delete(tell);
};
export const useHosted = () => useSyncExternalStore(listen, isHosted);

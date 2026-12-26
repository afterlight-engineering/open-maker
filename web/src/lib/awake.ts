import { useEffect, useState, useSyncExternalStore } from "react";
import { isHosted } from "./hosted";

/**
 * On a server everybody has an Open Maker of their own, and it sleeps when nobody uses it. The window is there before it: it comes from whoever
 * stands in front. So a question may be answered with "it isn't there yet" (503, and one of these words as the code of the error). Then nothing went
 * wrong and nothing was done: one of the questions is asked again until there is an answer, and all others wait for it.
 *
 *     waking   it is getting ready
 *     full     all of them are taken. `place`: ours in the line, and it goes on by itself
 *     rests    that was all for today. `message` says why
 *     failed   it did not start. Somebody presses to try it again
 */
export type Waits = "waking" | "full" | "rests" | "failed";
export interface Waiting {
  waits: Waits | null;
  since: number;
  place: number;
  says: string;
}

const HERE: Waiting = { waits: null, since: 0, place: 0, says: "" };
const PAUSE: Partial<Record<Waits, number>> = { waking: 300, full: 8000 };
/** Nobody has to hear of a start that takes no longer. */
export const LONG = 8000;

let now = HERE;
let known = false; // there was an answer, so it is awake as far as we know
let scout: Promise<void> | null = null; // the one that asks for all
let press: () => void = () => undefined;
let older = false;
const hearing = new Set<() => void>();

function tell(next: Waiting) {
  now = next;
  for (const one of hearing) one();
}

/** What a question needs that goes to our own Open Maker. Anywhere but on a server it simply asks. */
export async function through(ask: () => Promise<Response>, signal: AbortSignal | null = null): Promise<Response> {
  if (!isHosted()) return ask();
  let done: (() => void) | null = null;
  try {
    for (;;) {
      while (!known && scout && !done) await unlessGone(scout, signal);
      if (!known && !done) {
        scout = new Promise((resolve) => (done = resolve));
        if (!now.waits) tell({ ...HERE, waits: "waking", since: Date.now() });
      }
      const answer = await ask();
      const waits = await waitsFor(answer);
      if (!waits) {
        if (!known) {
          known = true;
          tell(HERE);
        }
        const of = answer.headers?.get("X-Door-Version");
        if (of && of !== document.documentElement.dataset.version) isOlder();
        return answer;
      }
      known = false;
      if (!done && scout) continue;
      if (!done) scout = new Promise((resolve) => (done = resolve));
      tell({ ...waits, since: now.waits ? now.since : Date.now() });
      const pause = PAUSE[waits.waits!];
      await unlessGone(new Promise<void>((resolve) => (pause === undefined ? (press = resolve) : window.setTimeout(resolve, pause))), signal);
    }
  } finally {
    if (done) {
      scout = null;
      (done as () => void)();
    }
  }
}

async function waitsFor(answer: Response): Promise<Omit<Waiting, "since"> | null> {
  if (answer.status !== 503) return null;
  const error = ((await answer.clone().json().catch(() => null)) as { error?: { code?: string; message?: string; place?: number } } | null)?.error;
  const waits = (["waking", "full", "rests", "failed"] as const).find((one) => one === error?.code);
  return waits ? { waits, place: error?.place ?? 0, says: error?.message ?? "" } : null;
}

const unlessGone = (what: Promise<void>, signal: AbortSignal | null) =>
  new Promise<void>((resolve, reject) => {
    const gone = () => reject(new DOMException("It isn’t wanted any more.", "AbortError"));
    if (signal?.aborted) return gone();
    signal?.addEventListener("abort", gone, { once: true });
    void what.then(resolve).finally(() => signal?.removeEventListener("abort", gone));
  });

/** Somebody pressed "Try again". */
export function tryAgain() {
  tell({ ...HERE, waits: "waking", since: Date.now() });
  press();
}

function isOlder() {
  older = true;
  for (const one of hearing) one();
}

/** For the tests: as if the page had just come. */
export function asleep() {
  [now, known, scout, older] = [HERE, false, null, false];
}

const listen = (one: () => void) => (hearing.add(one), () => void hearing.delete(one));
export const useWaiting = () => useSyncExternalStore(listen, () => now);
/** In the place of what an AI does, while none can do anything. `null`: all is as usual. Our home page says "Getting ready" too, see AGENTS.md. */
export const inWords = (waits: Waits | null) => (waits === "waking" ? "Getting ready" : waits === "full" ? "Waiting in line" : waits ? "Not sent yet" : null);
/** This window belongs to an older Open Maker than the one that answers now. */
export const useOlder = () => useSyncExternalStore(listen, () => older);

/** It takes so long that a person would like to know. */
export function useLong(): boolean {
  const { waits, since } = useWaiting();
  const [long, setLong] = useState(false);
  useEffect(() => {
    if (waits !== "waking") return;
    const timer = window.setTimeout(() => setLong(true), Math.max(0, since + LONG - Date.now()));
    return () => {
      window.clearTimeout(timer);
      setLong(false);
    };
  }, [waits, since]);
  return long && waits === "waking";
}

import { useSyncExternalStore } from "react";
import type { Card } from "../bring";
import { keep, kept } from "../lib/kept";

/** A message that somebody wrote while the AI was at work. */
export interface Waiting {
  key: string;
  text: string;
  /** What goes along. One without a number of its own is gone: Open Maker started again since. */
  files: Card[];
  at: number;
  session?: string;
  /** It doesn't go off by itself any more: somebody has to press. */
  held?: boolean;
}

/** Of each design those that wait for it, in their order. */
type All = Record<string, Waiting[]>;

const KEY = "open-maker.waits";
const NONE: Waiting[] = [];
const hearing = new Set<() => void>();
let all: All = found() ?? {};
let numbers = 0;
let full = false; // the browser keeps nothing more, so what this window knows is the truth

/** Written at once and not only when the page goes, so nothing is lost. All windows of this browser see the same ones. */
function found(): All | null {
  const all = kept(KEY) as All | null;
  return all && Object.values(all).every((ones) => Array.isArray(ones) && ones.every((one) => typeof one?.text === "string" && Array.isArray(one.files))) ? all : null;
}

const tell = () => hearing.forEach((one) => one());

function change(design: string, next: (ones: Waiting[]) => Waiting[]) {
  const { [design]: ones = NONE, ...others } = (full ? null : found()) ?? all;
  const after = next(ones);
  all = after.length ? { ...others, [design]: after } : others;
  full = !keep(KEY, all);
  tell();
}

window.addEventListener("storage", ({ key }) => {
  if (key !== null && key !== KEY) return;
  all = found() ?? {};
  full = false;
  tell();
});

function listen(one: () => void) {
  hearing.add(one);
  return () => void hearing.delete(one);
}

export const useThose = (design: string | null): Waiting[] => useSyncExternalStore(listen, () => (design && all[design]) || NONE);
export const useAll = (): All => useSyncExternalStore(listen, () => all);

export const wait = (design: string, text: string, files: Card[], session?: string) => change(design, (ones) => [...ones, { key: `${Date.now()}-${++numbers}`, text, files, session, at: Date.now() }]);

/** From now on these need somebody who presses. */
export const hold = (design: string, which: (one: Waiting) => boolean = () => true) => change(design, (ones) => ones.map((one) => (which(one) ? { ...one, held: true } : one)));

/** Takes one away, and says what it was. */
export function takeAway(design: string, key: string): Waiting | undefined {
  let it: Waiting | undefined;
  change(design, (ones) => ones.filter((one) => one.key !== key || void (it = one)));
  return it;
}

/**
 * Takes out what goes as one message now: the first ones, as many as fit. Whoever sends has to take them first, so that two windows
 * never send the same. `held`: also those that somebody has to press for.
 */
export function claim(design: string, letters: number, files: number, held: boolean, session?: string): Waiting[] {
  let mine: Waiting[] = [];
  change(design, (ones) => {
    const may = ones.filter((one) => held || (!one.held && one.session === session));
    let [long, many] = [-2, 0];
    const over = may.findIndex((one, at) => {
      long += one.text.length + 2;
      many += one.files.length;
      return at > 0 && (long > letters || many > files);
    });
    mine = over < 0 ? may : may.slice(0, over);
    return ones.filter((one) => !mine.includes(one));
  });
  return mine;
}

/** They could not be sent: there they are again, before the others. */
export const giveBack = (design: string, mine: Waiting[]) => change(design, (ones) => [...mine.map((one) => ({ ...one, held: true })), ...ones]);

/** After the page was loaded again: a file that the server no longer has says so. */
export function without(there: Set<string>) {
  const gone = (file: Card): Card => (!file.id || there.has(file.id) ? file : { ...file, id: "", picture: false, trouble: "Gone since Open Maker started again. Add it once more." });
  for (const design of Object.keys(all)) change(design, (ones) => ones.map((one) => ({ ...one, files: one.files.map(gone) })));
}

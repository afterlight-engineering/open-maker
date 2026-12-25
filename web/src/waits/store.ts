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
}

/** Those of one design, in their order. */
export interface Row {
  ones: Waiting[];
  /** They could not be sent, or lay there for long. Now somebody has to press. */
  held: boolean;
}

type All = Record<string, Row>;

const KEY = "open-maker.waits";
const NONE: Row = { ones: [], held: false };
const hearing = new Set<() => void>();
let all: All = found() ?? {};
let numbers = 0;

/** Written at once and not only when the page goes, so nothing is lost. All windows of this browser see the same ones. */
function found(): All | null {
  const all = kept(KEY) as All | null;
  return all && Object.values(all).every((row) => Array.isArray(row?.ones) && row.ones.every((one) => typeof one.text === "string" && Array.isArray(one.files))) ? all : null;
}

const tell = () => hearing.forEach((one) => one());

function change(design: string, next: (row: Row) => Row) {
  const { [design]: row = NONE, ...others } = found() ?? all;
  const after = next(row);
  all = after.ones.length ? { ...others, [design]: after } : others;
  keep(KEY, all);
  tell();
}

window.addEventListener("storage", ({ key }) => {
  if (key !== null && key !== KEY) return;
  all = found() ?? {};
  tell();
});

function listen(one: () => void) {
  hearing.add(one);
  return () => void hearing.delete(one);
}

export const useRow = (design: string | null): Row => useSyncExternalStore(listen, () => (design && all[design]) || NONE);
export const useAll = (): All => useSyncExternalStore(listen, () => all);

export const wait = (design: string, text: string, files: Card[]) => change(design, (row) => ({ ...row, ones: [...row.ones, { key: `${Date.now()}-${++numbers}`, text, files, at: Date.now() }] }));

export const hold = (design: string) => change(design, (row) => ({ ...row, held: true }));

/** Takes one away, and says what it was. */
export function takeAway(design: string, key: string): Waiting | undefined {
  let it: Waiting | undefined;
  change(design, (row) => ({ ...row, ones: row.ones.filter((one) => one.key !== key || void (it = one)) }));
  return it;
}

/**
 * Takes out what goes as one message now: the first ones, as many as fit. Whoever sends has to take them first, so that two windows
 * never send the same.
 */
export function claim(design: string, letters: number, files: number): Waiting[] {
  let mine: Waiting[] = [];
  change(design, ({ ones }) => {
    let [long, many] = [-2, 0];
    const over = ones.findIndex((one, at) => {
      long += one.text.length + 2;
      many += one.files.length;
      return at > 0 && (long > letters || many > files);
    });
    mine = over < 0 ? ones : ones.slice(0, over);
    return { ones: ones.slice(mine.length), held: false };
  });
  return mine;
}

/** They could not be sent: there they are again, before the others. */
export const giveBack = (design: string, ones: Waiting[]) => change(design, (row) => ({ ones: [...ones, ...row.ones], held: true }));

/** After the page was loaded again: a file that the server no longer has says so. */
export function without(there: Set<string>) {
  const gone = (file: Card): Card => (!file.id || there.has(file.id) ? file : { ...file, id: "", picture: false, trouble: "Gone since Open Maker started again. Add it once more." });
  for (const design of Object.keys(all)) change(design, (row) => ({ ...row, ones: row.ones.map((one) => ({ ...one, files: one.files.map(gone) })) }));
}

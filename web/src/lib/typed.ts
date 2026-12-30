import { useEffect, useLayoutEffect, useRef } from "react";

const KEY = "open-maker.typed";
const AN_HOUR = 60 * 60_000;

/** What stands in the fields right now, and what stood there when the page went. */
const now = new Map<string, string>();
const before = new Map<string, string>(found());
/** The fields that are on the page, and how each is given its words. */
const there = new Map<string, (value: string) => void>();

function found(): [string, string][] {
  try {
    const kept = JSON.parse(window.localStorage.getItem(KEY) ?? "null") as { at: number; words: [string, string][] } | null;
    window.localStorage.removeItem(KEY);
    return kept && Date.now() - kept.at < AN_HOUR && Array.isArray(kept.words) ? kept.words.filter((one) => one.every((part) => typeof part === "string")) : [];
  } catch {
    return [];
  }
}

/** Before the page goes: after an update Open Maker starts again, and the page with it. */
export function keepTyped() {
  try {
    const words = new Map([...before, ...now]); // also of a field that went before the page did
    if (words.size) window.localStorage.setItem(KEY, JSON.stringify({ at: Date.now(), words: [...words] }));
  } catch {
    // no room or no storage: then it is typed again
  }
}
window.addEventListener("pagehide", keepTyped);

/** Somebody has written something that isn't sent or saved yet. */
export const isTyping = () => [...now.values()].some((words) => words.trim() !== "");

/** Back into its field, or into the next one of this name: what was in it could not be sent. */
export function giveBack(field: string, words: string) {
  // The answer may arrive after the next draft, even after switching designs.
  if (before.has(field) || now.has(field)) return;
  const set = there.get(field);
  if (set) set(words);
  else before.set(field, words);
}

/** What somebody typed into this field and hasn't sent comes back when the field or the page does. `usual` is what stands there by itself.
 * What it gives back says that the words were sent: the field may go in the same moment, before it was seen empty. */
export function useTyped(field: string, value: string, set: (value: string) => void, usual = "") {
  const latest = useRef({ field, value, usual, set });
  useEffect(() => {
    const words = before.get(field);
    if (words === undefined) return;
    before.delete(field);
    set(words);
    latest.current.value = words; // the field may go before it is drawn with them: the page is laid out anew as soon as its width is known
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each field, whoever sets it
  }, [field]);
  useEffect(() => {
    if (value === usual) return;
    now.set(field, value);
    return () => void now.delete(field);
  }, [field, value, usual]);
  useLayoutEffect(() => {
    latest.current = { field, value, usual, set };
  });
  useEffect(() => {
    const gives = (words: string) => latest.current.set(words);
    there.set(field, gives);
    return () => void (there.get(field) === gives && there.delete(field));
  }, [field]);
  useEffect(() => () => {
    const { field, value, usual } = latest.current;
    if (value !== usual) before.set(field, value); // the field goes, and the words were not sent
  }, []);
  return () => void (latest.current.value = latest.current.usual);
}

/** For the tests: as if the page had never been there. */
export function forgetTyped() {
  before.clear();
}

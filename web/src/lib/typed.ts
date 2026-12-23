import { useEffect } from "react";

const KEY = "open-maker.typed";
const AN_HOUR = 60 * 60_000;

/** What stands in the fields right now, and what stood there when the page went. */
const now = new Map<string, string>();
const before = new Map<string, string>(found());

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
    if (now.size) window.localStorage.setItem(KEY, JSON.stringify({ at: Date.now(), words: [...now] }));
  } catch {
    // no room or no storage: then it is typed again
  }
}
window.addEventListener("pagehide", keepTyped);

/** What somebody typed into this field and hasn't sent comes back when the page does. `usual` is what stands there by itself. */
export function useTyped(field: string, value: string, set: (value: string) => void, usual = "") {
  useEffect(() => {
    const words = before.get(field);
    if (words === undefined) return;
    before.delete(field);
    set(words);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each field, whoever sets it
  }, [field]);
  useEffect(() => {
    if (value === usual) return;
    now.set(field, value);
    return () => void now.delete(field);
  }, [field, value, usual]);
}

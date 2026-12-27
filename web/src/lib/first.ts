import type { Health } from "../api/types";

/**
 * What the window shows on a server while its Open Maker still wakes up: everything that doesn't need it. As soon as that answers, `/api/health`
 * takes the place of this. It has no version, and nothing in it says that something is on its way: the page would ask for that each second. What nobody can know before is left out: the designs, the names of the models, and what is left of the free use.
 */
export const BEFORE: Health = {
  hosted: true, version: "", source: "", draws: true, why_not: null, designs_folder: "", knows: "", knows_chars: 4000, message_chars: 4000, facings: {},
  designs: { folder: "", there: true, count: 0, moving: null, note: null },
  ais: [{ id: "api-key", name: "Open Maker's AI", chosen: true, state: "ready", says: "It is included.", models: [] }],
  takes: { files: 10, bytes: {}, kinds: {}, folder: false },
  update: { possible: false, on: false, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" },
  print_page: null, examples: [], examples_state: "here", examples_on: false,
};

const KEY = "open-maker.unsent";

/** The words that whoever stands in front has kept for us, or that were on their way when the page was loaded again. */
export function wordsAtFirst(): { words: string; ask: boolean } | null {
  const typed = document.documentElement.dataset.typed;
  if (typed) return { words: typed, ask: true };
  const unsent = unsentWords();
  return unsent ? { words: unsent, ask: false } : null;
}

/** A sentence for a new design, until an AI has begun with it. In this tab only, so that no other one sends it, too. */
export function keepUnsent(words: string | null) {
  try {
    if (words) window.sessionStorage.setItem(KEY, words);
    else window.sessionStorage.removeItem(KEY);
  } catch {
    // Then it is typed again.
  }
}

function unsentWords(): string | null {
  try {
    return window.sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

import type { CheckRow } from "../api/types";
import type { Moves } from "./pose";
import { below } from "../lib/below";

/** What the server finds out about the parts of one version when somebody looks at them. */
export interface About {
  parts: Moves[];
  /** Whether they go together. */
  together: CheckRow[];
  bed: { fits: boolean; says: string };
}

const known = new Map<string, Promise<About | null>>();

/** They are printed on another bed now. */
export const newBed = () => known.clear();

/** A version never changes, so it is asked once. `null` when there is no answer: then the parts are shown, and don't move. */
export function aboutParts(revision: string): Promise<About | null> {
  const before = known.get(revision);
  if (before) return before;
  const asked = fetch(below(`/api/designs/${revision}/parts`))
    .then(async (answer) => (answer.ok ? ((await answer.json()) as { data: About }).data : null))
    .catch(() => null);
  known.set(revision, asked);
  void asked.then((about) => about ?? known.delete(revision));
  return asked;
}

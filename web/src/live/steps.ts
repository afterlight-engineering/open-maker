import type { Change, Version } from "../api/types";
import { percentOf } from "../byhand/edits";

/** What was done by hand since the version, one pull of a slider after the other, and where one stands in it. The first is the version itself. */
export interface Steps {
  all: readonly Change[];
  at: number;
}

export const AS_SAVED: Change = { sizes: {}, bent: {} };
export const NO_STEPS: Steps = { all: [AS_SAVED], at: 0 };

const equal = (a: Record<string, number>, b: Record<string, number>) => Object.keys({ ...a, ...b }).every((name) => a[name] === b[name]);
const whole = ({ edits }: Change) => edits && percentOf(edits);
export const sameChange = (a: Change, b: Change) => equal(a.sizes, b.sizes) && equal(a.bent, b.bent) && whole(a) === whole(b);
export const isNothing = (change: Change) => sameChange(change, AS_SAVED);

export const here = ({ all, at }: Steps) => all[at]!;

/** One step more. What was undone before it is gone, as everywhere. */
export const step = (steps: Steps, change: Change): Steps => (sameChange(here(steps), change) ? steps : { all: [...steps.all.slice(0, steps.at + 1), change], at: steps.at + 1 });

/** Without the step one stands on, and back to the one before it. */
export const without = ({ all, at }: Steps): Steps => ({ all: all.filter((_, one) => one !== at || at === 0), at: Math.max(0, at - 1) });

const only = (said: Record<string, number>, version: (name: string) => number | undefined) => Object.fromEntries(Object.entries(said).filter(([name, value]) => version(name) !== undefined && version(name) !== value));

/** Of all that was set only what differs from the version. */
export const since = (version: Version, { sizes, bent, edits }: Change): Change => ({
  sizes: only(sizes, (name) => version.sizes[name]),
  bent: only(bent, (name) => version.mesh.parts?.find((part) => part.name === name)?.bends?.at),
  ...(edits && percentOf(edits) !== percentOf(version.edits) ? { edits } : {}),
});

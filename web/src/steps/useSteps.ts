import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import type { BuiltRevision } from "../api/types";
import type { Parts } from "../parts";
import { said as inWords } from "../state";
import { useReducedMotion } from "../viewer/motion";
import { stepsOf, type Said } from "./said";
import { Walk } from "./walk";

export interface Steps {
  open: boolean;
  show: (open: boolean) => void;
  /** `null` until they are here. */
  said: Said | null;
  trouble: string;
  /** The version on the screen. */
  version: number;
  names: string[];
  walk: Walk | null;
  /** The parts as the 3D view shows them meanwhile. */
  parts: Parts;
}

const NONE: ReadonlySet<number> = new Set();
const nobody = () => () => undefined;

/** Something of where one is in the steps. It has to be a number, a word or a yes: only when that changes, it is drawn again. */
export const useWalk = <T extends string | number | boolean | null>(walk: Walk | null, what: (walk: Walk) => T, none: T): T => useSyncExternalStore(walk?.listen ?? nobody, () => (walk ? what(walk) : none));

/** How the design is put together, or `null` when it is in one part. `rests`: an AI is at work, and may be writing them. */
export function useSteps(built: BuiltRevision | null, parts: Parts | null, rests: boolean): Steps | null {
  const [openIn, setOpenIn] = useState<string | null>(null); // the design, so that another one doesn't begin with its steps
  const [found, setFound] = useState<{ revision: string; said: Said | null; trouble: string } | null>(null);
  const still = useReducedMotion();
  const revision = parts && built ? built.revision : null;
  const open = revision !== null && openIn === built?.kind;
  const asks = open ? revision : null;
  useEffect(() => {
    if (!asks) return;
    let here = true;
    const put = (said: Said | null, trouble = "") => here && setFound((before) => (before?.revision === asks && JSON.stringify(before.said) === JSON.stringify(said) && before.trouble === trouble ? before : { revision: asks, said, trouble }));
    void stepsOf(asks).then((said) => put(said), (error: unknown) => put(null, inWords(error)));
    return () => void (here = false);
  }, [asks, rests]);

  const said = found && found.revision === revision ? found.said : null;
  const walk = useMemo(() => (said ? new Walk(said.steps, still) : null), [said, still]);
  useEffect(() => {
    if (open) walk?.enter();
    else walk?.leave();
    return () => walk?.stop();
  }, [open, walk]);
  const inside = useWalk(walk, (one) => one.seen > 0, false);
  const lit = useWalk(walk, (one) => one.holds, null);
  if (!parts || !built) return null;

  return {
    open, said, walk,
    show: (yes) => setOpenIn(yes ? built.kind : null),
    trouble: found && found.revision === revision ? found.trouble : "",
    version: built.of?.number ?? 0,
    names: parts.list.map((part) => part.name),
    parts: walk && (open || inside) ? { ...parts, walk, moved: true, apart: 0, open: NONE, hidden: NONE, lit, light: () => undefined } : parts,
  };
}

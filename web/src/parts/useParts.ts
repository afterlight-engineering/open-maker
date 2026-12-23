import { useEffect, useMemo, useState } from "react";
import type { BuiltRevision } from "../api/types";
import { aboutParts, type About } from "./about";
import type { Bends, PartOfDesign } from "./pose";

/** What one sees of the parts, and what one can do with them. */
export interface Parts {
  list: PartOfDesign[];
  /** `null` until it is known how they move. While a new version is looked at, they go on moving like the one before. */
  about: About | null;
  /** It is about the version that is shown. */
  fresh: boolean;
  hidden: ReadonlySet<number>;
  lit: number | null;
  /** 0 is together, 1 is apart. */
  apart: number;
  open: ReadonlySet<number>;
  /** How far each joint is bent, in degrees from how it is drawn. 0 for a part without one. */
  bent: readonly number[];
  joints: { at: number; bends: Bends }[];
  /** They are not where they belong. */
  moved: boolean;
  folded: boolean;
  hide: (at: number) => void;
  light: (at: number | null) => void;
  pull: (apart: number) => void;
  lift: (at: number) => void;
  bend: (at: number, degrees: number) => void;
  /** As it stood when it was opened. */
  unbend: () => void;
  /** Everything back to its place. */
  close: () => void;
  fold: (folded: boolean) => void;
}

const NONE: ReadonlySet<number> = new Set();
const AS_IT_IS = { hidden: NONE, lit: null as number | null, apart: 0, open: NONE, bent: {} as Readonly<Record<number, number>> };
/** One may stop at each of these. */
const within = ({ from, to }: Bends, degrees: number) => Math.min(to, Math.max(from, degrees));

const turned = (some: ReadonlySet<number>, at: number) => new Set(some.has(at) ? [...some].filter((one) => one !== at) : [...some, at]);

/** Several parts of a design, or `null` when it is in one. What was hidden or pulled apart stays so when a size changes. */
export function useParts(built: BuiltRevision | null, narrow: boolean): Parts | null {
  const list = useMemo(() => {
    const parts = built?.mesh.parts ?? [];
    return parts.length > 1 && parts.reduce((sum, part) => sum + part.triangles, 0) * 3 === built?.mesh.indices.length ? parts : null;
  }, [built]);
  const same = list ? [built?.kind, ...list.map((part) => part.name)].join("\n") : "";
  const [state, setState] = useState({ same, ...AS_IT_IS });
  if (state.same !== same) setState({ same, ...AS_IT_IS });
  const [folded, setFolded] = useState<boolean | null>(null);
  const [found, setFound] = useState<{ same: string; revision: string; about: About | null } | null>(null);

  const revision = list && built ? built.revision : null;
  useEffect(() => {
    if (!revision) return;
    let here = true;
    void aboutParts(revision).then((about) => here && setFound({ same, revision, about }));
    return () => void (here = false);
  }, [revision, same]);

  if (!list || state.same !== same) return null;
  const { hidden, lit, apart, open } = state;
  const joints = list.flatMap(({ bends }, at) => (bends ? [{ at, bends }] : []));
  // Another version may let it bend less far.
  const bent = list.map(({ bends }, at) => (bends ? within(bends, state.bent[at] ?? bends.at) : 0));
  const change = (more: Partial<typeof AS_IT_IS>) => setState((now) => ({ ...now, ...more }));
  return {
    list, hidden, lit, apart, open, bent, joints,
    about: found?.same === same ? found.about : null,
    fresh: found?.revision === revision,
    moved: apart > 0 || open.size > 0 || bent.some((one) => one !== 0),
    folded: folded ?? narrow,
    hide: (at) => change({ hidden: turned(hidden, at), lit: lit === at ? null : lit }),
    light: (at) => change(at === null || at === lit ? { lit: null } : { lit: at, hidden: hidden.has(at) ? turned(hidden, at) : hidden }),
    pull: (far) => change({ apart: far, open: NONE }),
    lift: (at) => change({ open: turned(open, at), apart: 0 }),
    bend: (at, degrees) => change({ bent: { ...state.bent, [at]: degrees }, apart: 0 }),
    unbend: () => change({ bent: {}, apart: 0 }),
    close: () => change({ open: NONE, apart: 0, bent: Object.fromEntries(joints.map(({ at }) => [at, 0])) }),
    fold: setFolded,
  };
}

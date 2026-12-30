import { useEffect, useMemo, useState } from "react";
import type { BuiltRevision } from "../api/types";
import { useBent } from "../live/live";
import { aboutParts, type About } from "./about";
import type { Bends, PartOfDesign } from "./pose";
import type { Walk } from "../steps/walk";

/** What one sees of the parts, and what one can do with them. */
export interface Parts {
  list: PartOfDesign[];
  /** Dimensions from the displayed mesh, including its current stretch. Poses still use the saved list. */
  displaySizes?: readonly number[][] | undefined;
  /** The drawing has different parts. Saved moves and assembly steps no longer describe them. */
  changedList: boolean;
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
  /** Something is pulled apart or open. That is only a way to look at it. */
  apartOrOpen: boolean;
  folded: boolean;
  hide: (at: number) => void;
  light: (at: number | null) => void;
  pull: (apart: number) => void;
  lift: (at: number) => void;
  bend: (at: number, degrees: number) => void;
  /** All together again, and nothing open. */
  close: () => void;
  /** For the lines of the sizes: as it is drawn, with its joints straight, until somebody moves one. */
  measure: (on: boolean) => void;
  fold: (folded: boolean) => void;
  /** While one goes along the steps, these say where each part is, and not the slider, the lids and the joints. */
  walk?: Walk;
}

const NONE: ReadonlySet<number> = new Set();
const AS_IT_IS = { hidden: NONE, lit: null as number | null, apart: 0, open: NONE, straight: false };
/** One may stop at each of these. */
const within = ({ from, to }: Bends, degrees: number) => Math.min(to, Math.max(from, degrees));

const turned = (some: ReadonlySet<number>, at: number) => new Set(some.has(at) ? [...some].filter((one) => one !== at) : [...some, at]);

/** Several parts of a design, or `null` when it is in one. What was hidden or pulled apart stays so when a size changes. */
export function useParts(built: BuiltRevision | null, narrow: boolean, shown: (Pick<BuiltRevision, "mesh"> & { stretch?: readonly number[] }) | null = built, adjusting = false): Parts | null {
  const mesh = shown?.mesh ?? built?.mesh;
  const list = useMemo(() => {
    const parts = mesh?.parts ?? [];
    if (parts.length < 2 || parts.reduce((sum, part) => sum + part.triangles, 0) * 3 !== mesh?.indices.length) return null;
    // Preserve joint definitions and assembly steps when only dimensions change.
    const saved = built?.mesh.parts;
    return saved?.length === parts.length && saved.every((part, i) => part.name === parts[i]!.name) ? saved : parts;
  }, [built, mesh]);
  const stretch = shown?.stretch;
  const displaySizes = useMemo(() => {
    if (!list || (mesh === built?.mesh && !stretch)) return undefined;
    return mesh?.parts?.map((part) => part.size_mm.map((side, axis) => side * (stretch?.[axis] ?? 1)));
  }, [built, list, mesh, stretch]);
  const changedList = list !== built?.mesh.parts;
  const same = list ? [built?.kind, ...list.map((part) => part.name)].join("\n") : "";
  const [state, setState] = useState({ same, ...AS_IT_IS });
  // A drag can cross another part count and come back. Keep the original pose until it settles.
  const current = state.same === same ? state : { same, ...AS_IT_IS };
  if (current !== state && !adjusting) setState(current);
  const { bent: left, bend } = useBent(built?.of ?? null);
  const [folded, setFolded] = useState<boolean | null>(null);
  const [found, setFound] = useState<{ same: string; revision: string; about: About | null } | null>(null);

  const revision = list && built && !changedList ? built.revision : null;
  useEffect(() => {
    if (!revision) return;
    let here = true;
    void aboutParts(revision).then((about) => here && setFound({ same, revision, about }));
    return () => void (here = false);
  }, [revision, same]);

  if (!list) return null;
  const { hidden, lit, apart, open, straight } = current;
  const joints = list.flatMap(({ bends }, at) => (bends ? [{ at, bends }] : []));
  // Another version may let it bend less far.
  const bent = list.map(({ name, bends }) => (bends && !straight ? within(bends, left[name] ?? bends.at) : 0));
  const change = (more: Partial<typeof AS_IT_IS>) => setState((now) => ({ ...(now.same === same ? now : current), ...more }));
  return {
    list, displaySizes, changedList, hidden, lit, apart, open, bent, joints,
    about: !changedList && found?.same === same ? found.about : null,
    fresh: found?.revision === revision,
    apartOrOpen: apart > 0 || open.size > 0,
    moved: apart > 0 || open.size > 0 || bent.some((one) => one !== 0),
    folded: folded ?? narrow,
    hide: (at) => change({ hidden: turned(hidden, at), lit: lit === at ? null : lit }),
    light: (at) => change(at === null || at === lit ? { lit: null } : { lit: at, hidden: hidden.has(at) ? turned(hidden, at) : hidden }),
    pull: (far) => change({ apart: far, open: NONE }),
    lift: (at) => change({ open: turned(open, at), apart: 0 }),
    bend: (at, degrees) => {
      change({ apart: 0, straight: false });
      bend(list[at]!.name, degrees);
    },
    close: () => change({ open: NONE, apart: 0 }),
    measure: (on) => change({ open: NONE, apart: 0, straight: on }),
    fold: setFolded,
  };
}

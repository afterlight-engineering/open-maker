import { useCallback, useEffect, useState } from "react";
import { api, Trouble } from "../api/client";
import type { AllDesigns, FolderHere, Root } from "../api/types";
import { keep, kept } from "../lib/kept";
import { FIRST, isFolder, keyOf, same, way, whereOf, within, type Where } from "./where";

const HERE = "open-maker.folder";
const UNFOLDED = "open-maker.unfolded";
const NO_ROOTS: Root[] = [];

export interface Folders {
  roots: Root[];
  /** The one that is open in My projects. */
  here: Where;
  /** Opens it, and unfolds the way to it. */
  go: (to: Where) => void;
  /** To the one that was open before, and to the one after it. Nothing when there is none. */
  back: (() => void) | undefined;
  forth: (() => void) | undefined;
  /** Their keys (where.ts). */
  unfolded: string[];
  fold: (one: Where, open: boolean) => void;
  /** The folders in each one that is open or unfolded, by its key, as far as they are known. */
  inside: Record<string, FolderHere[]>;
  /** It has another name now, so everything in it lies elsewhere. */
  renamed: (one: Where, path: string) => void;
  /** A large folder is still being looked through. */
  reading: boolean;
}

/** The folders at the left of My projects. Each is read when it unfolds, and all of them again whenever something changed. */
export function useFolders(all: AllDesigns | null): Folders {
  const [trail, setTrail] = useState(() => {
    const key = kept(HERE);
    return { all: [typeof key === "string" && key.includes("/") ? whereOf(key) : FIRST], at: 0 };
  });
  const open = trail.all[trail.at]!;
  const [unfolded, setUnfolded] = useState(() => {
    const keys = kept(UNFOLDED);
    return Array.isArray(keys) ? keys.filter((one): one is string => typeof one === "string" && one.includes("/")) : [keyOf(FIRST)];
  });
  const [inside, setInside] = useState<Record<string, FolderHere[]>>({});
  const roots = all?.roots ?? NO_ROOTS;
  const here = all && isFolder(open) && !roots.some((one) => one.id === open.root) ? FIRST : open; // it was taken out of the list
  useEffect(() => void keep(HERE, keyOf(open)), [open]);
  useEffect(() => void keep(UNFOLDED, unfolded), [unfolded]);

  const wanted = JSON.stringify([...new Set([keyOf(here), ...unfolded])].filter((key) => roots.some((one) => one.there && one.id === whereOf(key).root)));
  useEffect(() => {
    let now = true;
    /** Somebody renamed or deleted it in Finder: then the one above it is open. */
    const lost = (gone: Where) => {
      if (!gone.path) return;
      setUnfolded((before) => before.filter((key) => !within(whereOf(key), gone)));
      setTrail(({ all, at }) => ({ all: all.map((one) => (within(one, gone) ? way(gone).at(-2)! : one)), at }));
    };
    for (const key of JSON.parse(wanted) as string[]) {
      api.lookInto(whereOf(key)).then(
        ({ folders }) => now && setInside((before) => ({ ...before, [key]: folders })),
        (error: unknown) => now && error instanceof Trouble && error.code === "unknown_folder" && lost(whereOf(key)), // and not when its drive was pulled out
      );
    }
    return () => {
      now = false;
    };
  }, [all, wanted]);

  const unfoldTo = (to: Where) => setUnfolded((before) => [...new Set([...before, ...way(to).map(keyOf)])]);
  const go = useCallback((to: Where) => {
    setTrail((before) => (same(before.all[before.at]!, to) ? before : { all: [...before.all.slice(0, before.at + 1), { root: to.root, path: to.path }], at: before.at + 1 }));
    unfoldTo(to);
  }, []);
  const step = (by: number) => {
    const to = trail.all[trail.at + by];
    if (!to) return undefined;
    return () => {
      setTrail({ all: trail.all, at: trail.at + by });
      unfoldTo(to);
    };
  };
  const fold = useCallback((one: Where, open: boolean) => setUnfolded((before) => [...before.filter((key) => key !== keyOf(one)), ...(open ? [keyOf(one)] : [])]), []);
  const renamed = useCallback((one: Where, path: string) => {
    const follow = (of: Where) => (within(of, one) ? { root: of.root, path: path + of.path.slice(one.path.length) } : of);
    setTrail(({ all, at }) => ({ all: all.map(follow), at }));
    setUnfolded((before) => before.map((key) => keyOf(follow(whereOf(key)))));
  }, []);
  return { roots, here, go, back: step(-1), forth: step(1), unfolded, fold, inside, renamed, reading: all?.reading ?? false };
}

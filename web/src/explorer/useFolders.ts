import { useCallback, useEffect, useState } from "react";
import { api, Trouble } from "../api/client";
import type { AllDesigns, FolderHere, Root } from "../api/types";
import { keep, kept } from "../lib/kept";
import { FIRST, keyOf, way, whereOf, within, type Where } from "./where";

const HERE = "open-maker.folder";
const UNFOLDED = "open-maker.unfolded";
const NO_ROOTS: Root[] = [];

export interface Folders {
  roots: Root[];
  /** The one that is open in My designs. */
  here: Where;
  /** Opens it, and unfolds the way to it. */
  go: (to: Where) => void;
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

/** The folders at the left of My designs. Each is read when it unfolds, and all of them again whenever something changed. */
export function useFolders(all: AllDesigns | null): Folders {
  const [open, setOpen] = useState(() => {
    const key = kept(HERE);
    return typeof key === "string" && key.includes("/") ? whereOf(key) : FIRST;
  });
  const [unfolded, setUnfolded] = useState(() => {
    const keys = kept(UNFOLDED);
    return Array.isArray(keys) ? keys.filter((one): one is string => typeof one === "string" && one.includes("/")) : [keyOf(FIRST)];
  });
  const [inside, setInside] = useState<Record<string, FolderHere[]>>({});
  const roots = all?.roots ?? NO_ROOTS;
  const here = all && !roots.some((one) => one.id === open.root) ? FIRST : open; // it was taken out of the list
  useEffect(() => keep(HERE, keyOf(open)), [open]);
  useEffect(() => keep(UNFOLDED, unfolded), [unfolded]);

  const wanted = JSON.stringify([...new Set([keyOf(here), ...unfolded])].filter((key) => roots.some((one) => one.there && one.id === whereOf(key).root)));
  useEffect(() => {
    let now = true;
    /** Somebody renamed or deleted it in Finder: then the one above it is open. */
    const lost = (gone: Where) => {
      if (!gone.path) return;
      setUnfolded((before) => before.filter((key) => !within(whereOf(key), gone)));
      setOpen((before) => (within(before, gone) ? way(gone).at(-2)! : before));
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

  const go = useCallback((to: Where) => {
    setOpen({ root: to.root, path: to.path });
    setUnfolded((before) => [...new Set([...before, ...way(to).map(keyOf)])]);
  }, []);
  const fold = useCallback((one: Where, open: boolean) => setUnfolded((before) => [...before.filter((key) => key !== keyOf(one)), ...(open ? [keyOf(one)] : [])]), []);
  const renamed = useCallback((one: Where, path: string) => {
    const follow = (of: Where) => (within(of, one) ? { root: of.root, path: path + of.path.slice(one.path.length) } : of);
    setOpen(follow);
    setUnfolded((before) => before.map((key) => keyOf(follow(whereOf(key)))));
  }, []);
  return { roots, here, go, unfolded, fold, inside, renamed, reading: all?.reading ?? false };
}

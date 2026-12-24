import type { AllDesigns } from "../api/types";
import type { Folders } from "../explorer/useFolders";
import { FIRST, keyOf } from "../explorer/where";

/** Folders for a test that isn't about them: the first one, with "Gifts" in it, and nothing moves. */
export const FOLDERS: Folders = {
  roots: [{ id: "first", name: "Open Maker", shown: "~/Open Maker", there: true }],
  here: FIRST,
  go: () => undefined,
  back: undefined,
  forth: undefined,
  unfolded: [keyOf(FIRST)],
  fold: () => undefined,
  inside: { [keyOf(FIRST)]: [{ name: "Gifts", path: "Gifts", more: false }] },
  renamed: () => undefined,
  reading: false,
};

export const NOTHING: AllDesigns = { designs: [], roots: FOLDERS.roots, deleted_ones: 0, reading: false };

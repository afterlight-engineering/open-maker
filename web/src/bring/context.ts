import { createContext, useContext } from "react";
import type { Listed } from "../shell/useShell";
import type { Command } from "./commands";
import type { Brought } from "./useBrought";

/** What the box needs to know of the rest of the window. It is the same on the start page and in the chat. */
export interface Around {
  brought: Brought;
  commands: Command[];
  /** Their own designs, without the open one. */
  designs: Listed[];
  /** Chooses files on this computer. */
  onFiles: () => void;
  onPlugins: () => void;
  /** A plugin was switched on or off. */
  onSwitched: () => void;
}

const nothing = () => undefined;
const NOTHING: Around = {
  brought: { waiting: [], lent: [], note: "", reading: false, takes: undefined, add: nothing, folder: nothing, design: nothing, remove: nothing, say: nothing, take: () => [], lend: nothing, giveBack: nothing },
  commands: [],
  designs: [],
  onFiles: nothing,
  onPlugins: nothing,
  onSwitched: nothing,
};

export const AroundTheBox = createContext(NOTHING);
export const useAround = () => useContext(AroundTheBox);

const onMac = () => /Mac/i.test(navigator.userAgent);
const MAC = onMac();
/** A shortcut as one reads it here. */
export const keys = (letter: string, shift = false) => (MAC ? `${shift ? "⇧" : ""}⌘${letter}` : `Ctrl ${shift ? "Shift " : ""}${letter}`);
/** Deletes what is chosen: as in Finder, or as elsewhere. One key alone would be pressed too easily on a Mac, where it stands above Enter. */
export const deletes = ({ key, metaKey, ctrlKey }: { key: string; metaKey: boolean; ctrlKey: boolean }) => (onMac() ? metaKey && ["Backspace", "Delete"].includes(key) : key === "Delete" && !metaKey && !ctrlKey);
export const DELETES = MAC ? "⌘⌫" : "Delete";

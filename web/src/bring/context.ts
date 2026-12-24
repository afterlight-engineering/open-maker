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
  brought: { waiting: [], lent: [], note: "", reading: false, takes: undefined, add: nothing, folder: nothing, design: nothing, remove: nothing, say: nothing, take: () => [], giveBack: nothing },
  commands: [],
  designs: [],
  onFiles: nothing,
  onPlugins: nothing,
  onSwitched: nothing,
};

export const AroundTheBox = createContext(NOTHING);
export const useAround = () => useContext(AroundTheBox);

const MAC = /Mac/i.test(navigator.userAgent);
/** A shortcut as one reads it here. */
export const keys = (letter: string, shift = false) => (MAC ? `${shift ? "⇧" : ""}⌘${letter}` : `Ctrl ${shift ? "Shift " : ""}${letter}`);

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { useEscape } from "../lib/keyboard";
import { matching, typedOut, type Command } from "./commands";
import { Floating, usePressElsewhere } from "./Floating";
import { aboveOrBelow } from "./place";
import { CommandLine } from "./PlusMenu";

interface SlashProps {
  words: string;
  setWords: (words: string) => void;
  field: RefObject<HTMLTextAreaElement | null>;
  commands: Command[];
  below?: boolean;
  /** Tells the person something, beside the box. */
  say: (note: string) => void;
}

interface Slash {
  /** Says whether the key was meant for the list. */
  press: (event: KeyboardEvent) => boolean;
  /** Does what was typed, if it is a command. */
  run: (words: string) => boolean;
  choose: (command: Command, given?: string) => void;
  /** For the field, so that a screen reader says which line one is on. */
  field: { "aria-controls"?: string; "aria-activedescendant"?: string };
  list: ReactNode;
}

/** A slash in the empty box: the commands stand beside it, typing leaves the ones that fit, and Enter does the one that is marked. */
export function useSlash({ words, setWords, field, commands, below = false, say }: SlashProps): Slash {
  const [at, setAt] = useState(0);
  const [shut, setShut] = useState(false);
  const [before, setBefore] = useState(words);
  const list = useRef<HTMLDivElement>(null);
  const id = useId();
  if (words !== before) {
    setBefore(words);
    setAt(0);
    if (!words) setShut(false);
  }
  const found = shut ? [] : matching(commands, words);
  const open = found.length > 0;
  const marked = Math.min(at, found.length - 1);
  useEscape(() => setShut(true), open);
  usePressElsewhere(open, [field, list], () => setShut(true));
  useEffect(() => {
    list.current?.querySelector("[aria-selected='true']")?.scrollIntoView?.({ block: "nearest" });
  }, [marked]);

  const choose = (command: Command, given = "") => {
    if (command.not) return say(command.not);
    say("");
    if (command.takes && !given) {
      setWords(`/${command.name} `);
      field.current?.focus();
      return;
    }
    setWords("");
    command.run(given);
  };
  const run = (typed: string) => {
    const wanted = typedOut(commands, typed);
    if (wanted) choose(wanted.command, wanted.given);
    return wanted !== null;
  };
  const press = (event: KeyboardEvent) => {
    if (!open || event.nativeEvent.isComposing) return false;
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step) setAt((marked + step + found.length) % found.length);
    else if (event.key === "Enter" && !event.shiftKey) {
      if (!run(words)) choose(found[marked]!);
    } else return false;
    event.preventDefault();
    return true;
  };
  return {
    press,
    run,
    choose,
    field: open ? { "aria-controls": id, "aria-activedescendant": `${id}-${marked}` } : {},
    list: open ? (
      <Floating list={list} label="Slash commands" role="listbox" id={id} of="slash" where={(size, window) => field.current && aboveOrBelow((field.current.closest("form") ?? field.current).getBoundingClientRect(), size, window, below ? "below" : "above")}>
        {found.map((command, number) => (
          <CommandLine key={command.name} id={`${id}-${number}`} role="option" aria-selected={number === marked} tabIndex={-1} command={command} onPress={() => run(words) || choose(command)} onPointerMove={() => setAt(number)} onPointerDown={(event) => event.preventDefault()} />
        ))}
      </Floating>
    ) : null,
  };
}

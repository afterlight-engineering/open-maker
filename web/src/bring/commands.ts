/** What one can do by typing a slash into the empty box. Each does what a button does already. */
export interface Command {
  /** Without the slash. Some are two words: "download stl". */
  name: string;
  says: string;
  /** It wants one more word: "a new name". */
  takes?: string;
  /** Why it can't be done right now. */
  not?: string | undefined;
  run: (given: string) => void;
}

export interface Does {
  design: boolean;
  version: boolean;
  /** This Open Maker wrote its program, so it can work out the exact shape. */
  ours: boolean;
  /** An AI or the drawing library is at work on it. */
  busy: boolean;
  undo?: (() => void) | undefined;
  redo?: (() => void) | undefined;
  check: () => void;
  save: (kind: "3mf" | "stl" | "step") => void;
  rename: (title: string) => void;
  begin: () => void;
  designs: () => void;
  model: () => void;
  plugins: () => void;
  settings: () => void;
  help: () => void;
}

const NOTHING = "There is no design yet.";
const BUSY = "Wait until it’s drawn.";

export function commandsOf(does: Does): Command[] {
  const drawn = does.version ? undefined : NOTHING;
  const step = drawn ?? (does.busy ? BUSY : undefined);
  return [
    { name: "check", says: "Will it print?", not: drawn, run: does.check },
    { name: "undo", says: "The version before", not: step ?? (does.undo ? undefined : "There is nothing to undo."), run: () => does.undo?.() },
    { name: "redo", says: "Forward again", not: step ?? (does.redo ? undefined : "There is nothing to redo."), run: () => does.redo?.() },
    { name: "download 3mf", says: "With its size", not: drawn, run: () => does.save("3mf") },
    { name: "download stl", says: "Only the shape", not: drawn, run: () => does.save("stl") },
    { name: "download step", says: "For CAD programs", not: drawn ?? (does.ours ? undefined : "STEP is only for designs made in this Open Maker."), run: () => does.save("step") },
    { name: "rename", says: "Give it another name", takes: "a new name", not: does.design ? undefined : NOTHING, run: (title) => does.rename(title) },
    { name: "new", says: "A new design", run: does.begin },
    { name: "designs", says: "All your designs", run: does.designs },
    { name: "model", says: "Your AI and its model", run: does.model },
    { name: "plugins", says: "Teach your AI something", run: does.plugins },
    { name: "settings", says: "All settings", run: does.settings },
    { name: "help", says: "What one can type and press", run: does.help },
  ];
}

const tidy = (typed: string) => typed.slice(1).trimStart().replace(/\s+/g, " ").toLowerCase();

/** Those that begin with what was typed. None when it is no command: then it is a message like any other. */
export function matching(commands: Command[], typed: string): Command[] {
  if (!typed.startsWith("/") || typed.includes("\n")) return [];
  const wanted = tidy(typed);
  return commands.filter(({ name, takes }) => name.startsWith(wanted) || (takes !== undefined && wanted.startsWith(`${name} `)));
}

/** The one that was typed in full, with what it was given. */
export function typedOut(commands: Command[], typed: string): { command: Command; given: string } | null {
  const wanted = tidy(typed).trimEnd();
  const command = matching(commands, typed).find(({ name, takes }) => name === wanted || (takes !== undefined && wanted.startsWith(`${name} `)));
  return command ? { command, given: typed.trim().slice(1).trimStart().slice(command.name.length).trim() } : null;
}

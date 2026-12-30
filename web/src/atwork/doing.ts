import { useSyncExternalStore } from "react";
import type { Now } from "../state";

/** What the AI does right now, as far as Open Maker knows it. Nothing here is guessed. */
export type Doing =
  | "nothing"
  | "thinking" // it was asked, and nothing has come back since
  | "saying" // its words are coming
  | "reading" // a page of a plugin, or on the web
  | "drawing" // the drawing library is at work
  | "failed" // that try gave no shape, and the AI goes on
  | "looking"
  | "checking"
  | "asking" // it is over, and there is no design yet: it wants to know something
  | "waiting"; // it is over, and there is no design: a fault, or only words

/** Something is going on, and it will go on by itself. */
export const works = (doing: Doing) => doing !== "nothing" && doing !== "waiting" && doing !== "asking";

export interface State {
  doing: Doing;
  /** What stands under it. */
  says: string;
  /** Goes up with everything that happens, so that the same thing twice in a row counts twice. */
  step: number;
  /** There is no design yet. */
  first: boolean;
  /** No AI: a slider was moved, or a design is being opened. */
  hand: boolean;
  /** Seconds that were already over when the page began to listen. */
  since: number;
}

const last = (text: string) => {
  const said = text.trim().split(/(?<=[.!?…])\s+/).filter(Boolean);
  const one = said.at(-1) ?? "";
  const whole = /[.!?…]$/.test(one) ? one : (said.at(-2) ?? "");
  return whole.length > 120 ? `${whole.slice(0, 117).trimEnd()}…` : whole;
};

export function doingOf({ talk, working, drawing, version }: Pick<Now, "talk" | "working" | "drawing" | "version">): State {
  const first = version === null;
  const answer = talk.at(-1)?.who === "ai" ? talk.at(-1) : undefined;
  const lines = answer?.lines ?? [];
  const line = lines.at(-1);
  const now = (doing: Doing, says: string): State => ({ doing, says, step: lines.length, first, hand: !working, since: answer?.seconds ?? 0 });
  if (!working) {
    if (drawing) return now("drawing", "Drawing it");
    if (!first || !talk.length) return now("nothing", "");
    if (answer?.trouble) return now("waiting", "That didn’t work. What happened stands in the chat.");
    if (answer?.questions?.length) return now("asking", "Your AI has a question for you. It stands in the chat.");
    return now("waiting", "Nothing is drawn yet. Say what you would like.");
  }
  if (line?.status === "now") return now("drawing", "Drawing it");
  if (first && line?.says.startsWith("Version ")) return now("drawing", "It is drawn. Here it comes."); // the page is still fetching it
  if (line?.links || line?.says.startsWith("Read ")) return now("reading", line.says);
  if (line?.status === "failed") return now("failed", line.says.includes("simpler") ? "Making it simpler" : "Trying another way"); // what went wrong is written for the AI, and stands in the chat
  if (line?.says.startsWith("Looked ")) return now("looking", line.says);
  if (line?.says.startsWith("Checked ")) return now("checking", line.says);
  const said = last(answer?.text ?? "");
  if (said) return now("saying", said);
  return now("thinking", "Thinking about it");
}

// The words stand on the page and the movement in the picture. Both hear it from here, and nobody in between has to hand it on.
let state: State = { doing: "nothing", says: "", step: 0, first: true, hand: false, since: 0 };
let seen = true;
let soon = 0;
/** What is drawn by hand is mostly there at once. Only when it takes longer does anybody come to look, in milliseconds. */
const PATIENCE = 700;
const hearing = new Set<() => void>();
const tell = () => hearing.forEach((one) => one());

export function announce(next: State, shown: boolean) {
  window.clearTimeout(soon);
  if (next.hand && next.doing === "drawing" && state.doing === "nothing") soon = window.setTimeout(() => put(next, shown), PATIENCE);
  else put(next, shown);
}

function put(next: State, shown: boolean) {
  if (next.doing === state.doing && next.says === state.says && next.step === state.step && next.first === state.first && shown === seen) return;
  state = next;
  seen = shown;
  tell();
}

const listen = (one: () => void) => {
  hearing.add(one);
  return () => void hearing.delete(one);
};
export const useDoing = () => useSyncExternalStore(listen, () => state);
export const useSeen = () => useSyncExternalStore(listen, () => seen);

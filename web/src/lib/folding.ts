import { useState } from "react";
import type { Version } from "../api/types";

/** What a person did with a panel. `null`: nothing, so it opens where there is room for it. */
type Folded = boolean | null;

export interface Seen {
  design: string | null;
  /** The names and limits of what can be set by hand. */
  sizes: string;
  /** The version on the screen when the AI began. `null` while it rests. */
  began: number | null;
  asks: boolean;
}

export const sizesOf = (version: Version | null) => (version ? Object.entries(version.schema).map(([name, { min, max }]) => `${name} ${min} ${max}`).join() : "");

/**
 * A folded panel stays folded only as long as nothing new is in it.
 * Adjust opens again with another design, with other things to set, and when the AI is done with a change. Moving a slider,
 * undo and looking at another version leave it as it is: the person is in the middle of something.
 * The chat opens again with another design, and when the AI has a question.
 */
export function news(seen: Seen, now: { design: string | null; version: Version | null; working: boolean; asks: boolean }): { seen: Seen; adjust: boolean; chat: boolean; changed: boolean } {
  const { design, version, working, asks } = now;
  const number = version?.number ?? 0;
  const other = design !== seen.design && seen.design !== null;
  const changed = !working && seen.began !== null && number !== seen.began; // once, at the end, and not with each of its drawings
  const sizes = version ? sizesOf(version) : seen.sizes;
  const more = !working && sizes !== seen.sizes && seen.sizes !== "";
  return {
    seen: { design, sizes: working && !other ? seen.sizes : sizes, began: working ? (seen.began ?? number) : null, asks },
    adjust: other || changed || more,
    chat: other || (asks && !seen.asks),
    changed,
  };
}

type Both = Record<"adjust" | "chat", Folded>;

/** Where there is room for one of them, the one that was just opened takes the place of the other. */
export const alone = (is: Both, next: Both): Both => (next.adjust === false && next.chat === false ? { ...next, [is.adjust === false ? "adjust" : "chat"]: true } : next);

/** Somebody is in the middle of a message: the cursor, words or files are in the box of the chat, or one waits behind the talk. */
function writes(): boolean {
  const field = document.querySelector<HTMLTextAreaElement>(".chat .box textarea");
  return field !== null && (field === document.activeElement || field.value.trim() !== "" || document.querySelector(".chat :is(.box .brought, .later)") !== null);
}

/** `one`: there is room for one of them only. `goes`: and when the AI is done with a change, the design needs that room. */
export function useFolding(now: Parameters<typeof news>[1], one = false, goes = false, keepAdjust = false) {
  const [folded, setFolded] = useState<Both>({ adjust: null, chat: null });
  const fold = (to: Both | ((is: Both) => Both)) => setFolded((is) => {
    const next = typeof to === "function" ? to(is) : to;
    return one ? alone(is, next) : next;
  });
  const [seen, setSeen] = useState<Seen>({ design: now.design, sizes: sizesOf(now.version), began: null, asks: false });
  const next = news(seen, now);
  if (Object.keys(seen).some((key) => seen[key as keyof Seen] !== next.seen[key as keyof Seen])) {
    setSeen(next.seen);
    if (next.adjust || next.chat) setFolded({ adjust: next.adjust && !keepAdjust ? null : folded.adjust, chat: next.chat || (goes && !keepAdjust && next.changed && !writes()) ? null : folded.chat });
  }
  return [folded, fold] as const;
}

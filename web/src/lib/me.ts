import { useEffect, useSyncExternalStore } from "react";
import { below } from "./below";

/**
 * Who is signed in, where Open Maker runs on a server. Whoever gives the page there writes into its first line where to ask (`data-me`), and answers that
 * themselves: the Open Maker behind it, which belongs to one person, never hears their address. In the app Open Maker itself says where (`/api/health`), once
 * somebody has signed in to Open Maker. Without either there is no account in this window.
 */
export interface Me {
  address: string | null;
  /** Their name, and how they want to be called. Both may be empty. */
  name?: string;
  called?: string;
  /** Where their picture is. */
  picture?: string;
  /** The plan that they pay for, by its name. Empty without one. */
  plan?: string;
  /** There is no larger one than theirs. Which ones there are, only the server knows. */
  largest?: boolean;
  /** What is left of what they have, each kind once, and until when, in seconds. `free`: it was given, and not bought. */
  credits?: { name: string; left: number; of: number; until: number | null; free: boolean }[];
  /** One can buy something there. */
  sells?: boolean;
  /** The day on which new credits come, such as "26 January". Empty when none do. */
  again?: string;
}

/** There is a larger plan than theirs, so "Upgrade" stands beside its name. */
export const canUpgrade = (me: Me | null) => Boolean(me?.sells) && !me?.largest;

/** The page brings it along (`data-who`), so that nothing in the window moves when the answer comes. */
function brought(): Me | null {
  try {
    return { address: null, ...(JSON.parse(document.documentElement.dataset.who ?? "") as Partial<Me>) };
  } catch {
    return null;
  }
}

let me: Me | null = brought();
let inApp: string | undefined;
let session: string | undefined;
const where = () => inApp ?? document.documentElement.dataset.me;
let asked = me !== null;
let failed = false;
const hearing = new Set<() => void>();

export const forgetMe = () => {
  me = brought();
  asked = me !== null;
  failed = false;
};

let request = 0;
async function ask(at: string) {
  const mine = ++request;
  try {
    const answer = await fetch(at);
    const said = (await answer.json()) as { ok?: boolean; data?: Partial<Me> };
    if (mine !== request) return;
    if (answer.ok && said.ok) me = said.data ? { address: null, ...said.data } : null;
    failed = !me;
  } catch {
    if (mine !== request) return;
    failed = !me;
    asked = false; // the next one who needs it asks again
  }
  for (const tell of hearing) tell();
}

const listen = (tell: () => void) => {
  hearing.add(tell);
  return () => void hearing.delete(tell);
};

/** Once more: after an answer there is less left than before. */
export const askAgain = () => {
  const at = where();
  if (at && (me || failed)) void ask(at);
};

/** In the app: somebody has signed in, or out again. */
export function asksAt(at: string | undefined, signIn?: string) {
  if (at === inApp && signIn === session) return;
  session = signIn;
  request++;
  inApp = at;
  [me, asked, failed] = [null, at !== undefined, false];
  if (at) void ask(at);
  for (const tell of hearing) tell();
}

/** `null`: it isn't known, or there is nobody to ask. */
export function useMe(): Me | null {
  useEffect(() => {
    const at = where();
    if (!at || asked) return;
    asked = true;
    void ask(at);
  }, []);
  return useSyncExternalStore(listen, () => me);
}

/** It has been asked for and isn't there yet. Its place is kept until then. */
export const useWaitsForMe = () => useSyncExternalStore(listen, () => !me && !failed && Boolean(where()));

/** Whoever gives the page does it. Afterwards nobody is signed in, and the same address shows what a stranger sees. */
export async function logsOut(account: string): Promise<boolean> {
  try {
    const answer = await fetch(`${account}/sign-out`, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded", "X-Open-Maker": "page" }, body: "" });
    if (!answer.ok) return false;
  } catch {
    return false;
  }
  window.location.assign(below("/"));
  return true;
}

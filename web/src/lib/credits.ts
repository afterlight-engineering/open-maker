import type { Left } from "../api/types";
import type { Me } from "./me";

export interface Part {
  name: string;
  left: number;
  of: number;
}
/** What belongs together: a plan, what was bought, or what was given for free. */
export interface Credits extends Part {
  free: boolean;
  plan: boolean;
  /** "Renews 26 January", "Until 26 January" or "Never expires". Empty when nobody knows. */
  ends: string;
}

const ANY = "Any model"; // as the server calls what is for each of them
const day = (at: number) => new Date(at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "Asia/Kolkata" });

/** Never 100 as long as there is one left, and never 0 once one is gone. */
export const percent = ({ left, of }: Part) => (left <= 0 ? 100 : left >= of ? 0 : Math.min(99, Math.max(1, Math.round((100 * (of - left)) / of))));

/**
 * What somebody has, in the order in which they want to see it: their own first, for they paid for it, then what is free, and what is used up at the end.
 * Billing on the server says the same with the same words.
 */
export function creditsOf(me: Me | null, left: Left | undefined): Credits[] {
  const rows = me?.credits ?? left?.pots?.map((pot) => ({ ...pot, until: null, free: pot.name !== ANY })) ?? [];
  const found = new Map<string, typeof rows>();
  for (const one of rows) {
    const name = one.free ? "Free credits" : one.name === "Monthly plan" ? (me?.plan ? `${me.plan} plan` : one.name) : one.name === ANY ? "Your credits" : one.name;
    found.set(name, [...(found.get(name) ?? []), one]);
  }
  const all = [...found].map(([name, ones]): Credits => {
    const sum = (what: "left" | "of") => ones.reduce((so, one) => so + one[what], 0);
    const until = Math.min(...ones.flatMap((one) => one.until ?? []));
    const plan = ones[0]!.name === "Monthly plan";
    const ends = plan && me?.again ? `Renews ${me.again}` : Number.isFinite(until) ? `Until ${day(until)}` : me?.credits && !ones[0]!.free ? "Never expires" : "";
    return { name, left: sum("left"), of: sum("of"), free: ones[0]!.free, plan, ends };
  });
  const place = (one: Credits) => (one.left <= 0 ? 2 : one.free ? 1 : 0);
  return all.sort((a, b) => place(a) - place(b));
}

/** How many are left in all. The number of the last answer counts, because it is the newest. */
export const allLeft = (left: Left | undefined, me: Me | null) => (left?.pots ?? me?.credits)?.reduce((sum, one) => sum + one.left, 0);

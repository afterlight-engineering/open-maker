/** 60, 2.4, 95.13 */
export const number = (value: number) => String(Number(value.toFixed(2)));

export const measures = (sides: readonly number[]) => sides.map((side) => String(Number(side.toFixed(1)))).join(" × ") + " mm";

/** "just now", "3 hours ago", "22 December" */
export function ago(when: string, now = Date.now()): string {
  const minutes = Math.round((now - new Date(when).getTime()) / 60_000);
  if (Number.isNaN(minutes)) return "some time ago"; // a file without its date
  if (minutes < 2) return "just now";
  if (minutes < 60) return `${minutes} minutes ago`;
  if (minutes < 60 * 24) return minutes < 120 ? "an hour ago" : `${Math.floor(minutes / 60)} hours ago`;
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long" }).format(new Date(when));
}

/** Rounded to the slider's own steps, and inside its ends. */
export function onStep(value: number, size: { min: number; max: number; step: number }): number {
  const stepped = size.min + Math.round((value - size.min) / size.step) * size.step;
  return Number(Math.min(size.max, Math.max(size.min, stepped)).toFixed(4));
}

/** How many there are, or how far something is turned, is not a length. The programs don't say which it is, so the label has to. */
const TURNED = /degree|angle|°|twist|percent|%|\bnumber of\b|\bcount\b|how many|\b(hour|minute)s?\b/i;
const LENGTH = /width|height|length|depth|thick|room|gap|diameter|radius|size|distance|space|spacing|reach|wide|high|deep|long/i;
const COUNTED = /\b(turns|waves|teeth|holes|storeys|stories|floors|levels|layers|terraces|steps|stairs|rows|columns|sides|corners|segments|flutes|ribs|petals|leaves|spokes|slots|shelves|towers|windows|pens|cables|keys|rings|points|stars|pieces|parts)\b/i;
export const unitOf = (label: string) => (TURNED.test(label) || (COUNTED.test(label) && !LENGTH.test(label)) ? "" : "mm");

/** What one might ask for first. One of our pieces says it at the top of its own program, so it fits that piece. */
export const ideasIn = (code: string) => /^"""[^"]*\nAsk for: ([^"\n]+)/.exec(code)?.[1]?.split("|").map((idea) => idea.trim()) ?? [];

/** The name under which the server hands out a file. Say it only as it really is: somebody looks for it afterwards. */
export function fileName(title: string, version: number, kind: string): string {
  const words = title.replaceAll("ß", "ss").normalize("NFKD").replace(/[^\x20-\x7e]/g, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  return `${words || "design"}-v${version}.${kind}`;
}

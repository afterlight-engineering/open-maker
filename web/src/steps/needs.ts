import type { Filament } from "../api/types";
import { nameOf } from "../filaments/words";
import type { Need, Step } from "./said";

/** What a group is called, and a line for each thing in it. */
export type Group = [says: string, things: string[]];

/** “4 × Screw, M3 × 12”. One takes a tool once, however many steps it is for. */
export const inWords = ({ what, size, number, tool }: Need) => `${tool ? "" : `${number} × `}${what}${size && `, ${size}`}`;

/** All that one needs. The same thing in several steps stands there once, with all of its numbers together. A part that is bought is bought, and not printed. */
export function needsOf(steps: Step[], parts: { name: string; bought?: string | undefined }[], filament: (part: string) => Filament | undefined): Group[] {
  const all = new Map<string, Need>();
  for (const need of steps.flatMap((step) => step.needs)) {
    const name = `${need.tool} ${need.what} ${need.size}`.toLowerCase();
    const before = all.get(name);
    all.set(name, before ? { ...before, number: before.number + need.number } : need);
  }
  const words = (tool: boolean) => [...all.values()].filter((need) => need.tool === tool).map(inWords);
  // Two lights that are the same are bought twice: “2 × Battery LED puck light”.
  const counted = new Map<string, number>();
  for (const { bought } of parts) if (bought && !all.has(`false ${bought} `.toLowerCase())) counted.set(bought, (counted.get(bought) ?? 0) + 1);
  const bought = [...counted].map(([what, number]) => `${number} × ${what}`);
  const printed = parts.filter(({ bought }) => !bought).map(({ name }) => {
    const its = filament(name);
    return its ? `${name}: ${nameOf(its)}` : name;
  });
  return ([["To buy", [...bought, ...words(false)]], ["Tools", words(true)], ["To print", printed]] satisfies Group[]).filter(([, things]) => things.length);
}

export const asText = (title: string, version: number, groups: Group[]) =>
  [`What you need for ${title}, version ${version}`, ...groups.map(([says, things]) => [says, ...things].join("\n"))].join("\n\n") + "\n";

/** What is bought of what a step puts in, each once. Nothing, when it puts in something printed as well. */
export function boughtIn({ do: does, parts }: Step, list: { bought?: string | undefined }[]): string[] {
  const all = parts.map((part) => list[part]?.bought);
  return does !== "fasten" && all.length && all.every(Boolean) ? [...new Set(all as string[])] : [];
}

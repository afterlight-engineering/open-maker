import type { Plugin } from "../api/types";

/** What stands beside the list. "make" is the start page, or a design with its chat. */
export type Place = "make" | "designs" | "plugins" | "community";

/** The parts of the settings, as they stand in their own list: what one does every day, what belongs to this window, and what there is to know. */
export const PARTS = [
  [["ai", "Your AI"], ["workshop", "My workshop"]],
  [["designs", "Folder"], ["look", "Themes"], ["notices", "Notices"], ["keyboard", "Keyboard"]],
  [["updates", "Updates"], ["leaves", "What leaves this computer"], ["about", "About"]],
] as const;
export type Section = (typeof PARTS)[number][number][0];

/** Our website. It opens in the browser, everything else opens in this window. */
export const SHOP = "https://afterlight.engineering";
export const CODE = "https://github.com/afterlight-engineering/open-maker";
export const ON_X = "https://x.com/openmakerapp";

/** The groups of the plugins, in this order. Each has a sign of its own (signs.tsx). */
export type Kind = "make" | "electronics" | "check" | "made" | "look";
export const KINDS: [Kind, string][] = [["make", "Make"], ["electronics", "Electronics"], ["check", "Check"], ["made", "Get it made"], ["look", "Themes"]];

/** What we really plan, and nothing else. With the community and the AI of Afterlight Studio there are six of these in the whole window, which is the most there may be. */
export const SOON: { name: string; kind: Kind; says: string }[] = [
  { name: "Will it tip?", kind: "check", says: "How far it can lean before it falls" },
  { name: "Will it break?", kind: "check", says: "Put a weight on it and see where it gives" },
  { name: "Other materials", kind: "make", says: "Sheet metal, wood and acrylic, each with its own rules" },
  { name: "Prepare it for your printer", kind: "made", says: "Layer by layer, with time and weight" },
];

/** A plugin from elsewhere may say no kind, or one that we don't know. A theme belongs to the look. */
export const kindOf = (plugin: Plugin): Kind | null => (plugin.kind === "theme" ? "look" : (KINDS.find(([kind]) => kind === plugin.kind)?.[0] ?? null));

/** So many pieces the start page shows, where they fit. */
export const ON_START = 8;

/** The wall of the community: eight places, each with its colour. */
export const WALL = ["#f4e3e3", "#e4e6e3", "#f1ddd6", "#f1e8c6", "#f3e6cf", "#d9e4e2", "#dcdccb", "#e6e2d6"] as const;

import clay from "./ready/clay.json";
import evening from "./ready/evening.json";
import garden from "./ready/garden.json";
import lagoon from "./ready/lagoon.json";
import morning from "./ready/morning.json";
import paper from "./ready/paper.json";
import plum from "./ready/plum.json";
import slate from "./ready/slate.json";
import type { Look, Theme } from "./theme";

/** Those that come with Open Maker. Each is a file like the one that somebody else would write. */
export const READY: Record<string, Theme> = { morning, evening, garden, clay, lagoon, plum, paper, slate };

/** What everybody begins with: the cream by day and the navy by night, as the stylesheets have them. Here nothing is worked out. */
export const USUAL: Record<Look, string> = { light: "morning", dark: "evening" };
/** Where they differ from a theme of their six colours: the sliders are blue, and by night the large line is a warmer white. For their small pictures. */
export const THEIR_OWN: Record<Look, Record<string, string>> = { light: { "--olive": "#2448e6" }, dark: { "--olive": "#6f8dff", "--headline": "#fbfbf8" } };
export const isUsual = (id: string, look: Look) => USUAL[look] === id;

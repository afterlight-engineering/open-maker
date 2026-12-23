import { isHex } from "./oklch";

/**
 * A theme is a small file with colours and nothing else: no CSS, and no code. Everything else on the page is worked out from these
 * six (work-out.ts), so that nobody can do half of one. `open_maker/themes.py` reads the same files for plugins, by the same rules.
 */
export type Look = "light" | "dark";
export const LOOKS: Look[] = ["light", "dark"];

export interface Colours {
  /** Under everything: the bar and the list lie on it. */
  ground: string;
  /** The card, menus, and what one writes in. */
  paper: string;
  text: string;
  /** The one large line, send, and the sliders. */
  accent: string;
  /** The sun, the lamp, and marks. */
  light: string;
  /** Of the 3D view. */
  grid: string;
}
export const FIELDS = ["ground", "paper", "text", "accent", "light", "grid"] as const satisfies (keyof Colours)[];

export interface Theme {
  name: string;
  by: string;
  light: Colours;
  dark: Colours;
}

export const MAX_BYTES = 4096;
export const MAX_NAME = 40;
// Tags, their escaped form, and signs that nobody sees but that turn a line around.
// eslint-disable-next-line no-control-regex
const MARKUP = /[<>\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]|&#?[\p{L}\p{N}_]+;/u;

/** Why a file is no theme, in a sentence for the person who brought it. */
export class NoTheme extends Error {}

export async function readFile(file: Blob): Promise<Theme> {
  if (file.size > MAX_BYTES) throw new NoTheme("It is larger than 4 kB, and a theme is only a few colours.");
  let given: unknown;
  try {
    given = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
  } catch {
    throw new NoTheme("It is not readable as JSON.");
  }
  return readTheme(given);
}

export function readTheme(given: unknown): Theme {
  const theme = only(given, ["name", "by", ...LOOKS], "The file");
  return { name: words(theme.name, "name", 1), by: words(theme.by, "by", 0), light: colours(theme.light, "light"), dark: colours(theme.dark, "dark") };
}

/** For what stands in this browser, or came with a plugin: a theme, or nothing. */
export function themeOrNot(given: unknown): Theme | null {
  try {
    return readTheme(given);
  } catch {
    return null;
  }
}

export const isName = (given: string) => {
  const name = given.trim();
  return name.length > 0 && [...name].length <= MAX_NAME && !MARKUP.test(name);
};

/** The theme as a file to take along, and what the file is called. */
export const asFile = (theme: Theme) => `${JSON.stringify({ name: theme.name, by: theme.by, light: ordered(theme.light), dark: ordered(theme.dark) }, null, 2)}\n`;
export const fileName = ({ name }: Theme) => `${name.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-+|-+$/g, "") || "theme"}.theme.json`;

function colours(given: unknown, look: Look): Colours {
  const found = only(given, FIELDS, `“${look}”`);
  for (const field of FIELDS) if (!isHex(found[field])) throw new NoTheme(`“${field}” in “${look}” is not a colour like #1f3d2e.`);
  return ordered(found as unknown as Colours);
}

const ordered = (given: Colours) => Object.fromEntries(FIELDS.map((field) => [field, given[field].toLowerCase()])) as unknown as Colours;

function words(given: unknown, field: string, least: number): string {
  const text = typeof given === "string" ? given.trim() : null;
  if (text === null || [...text].length < least || [...text].length > MAX_NAME) throw new NoTheme(`“${field}” has to be a text of up to ${MAX_NAME} letters.`);
  if (MARKUP.test(text)) throw new NoTheme(`“${field}” may only hold plain words.`);
  return text;
}

/** Exactly these fields: with one more, somebody expects something that would not happen. */
function only(given: unknown, fields: readonly string[], where: string): Record<string, unknown> {
  if (typeof given !== "object" || given === null || Array.isArray(given)) throw new NoTheme(`${where} has to hold ${fields.join(", ")}.`);
  const missing = fields.find((field) => !Object.hasOwn(given, field));
  if (missing) throw new NoTheme(`${where} has no “${missing}”.`);
  if (Object.keys(given).length > fields.length) throw new NoTheme(`${where} may hold only ${fields.join(", ")}.`);
  return given as Record<string, unknown>;
}

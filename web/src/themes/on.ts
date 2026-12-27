import { useMemo, useState, useSyncExternalStore } from "react";
import { keepThere } from "../lib/keeps";
import { toHex, toLch, within } from "./oklch";
import { READY, USUAL, isUsual } from "./ready";
import { isName, LOOKS, themeOrNot, type Colours, type Look, type Theme } from "./theme";
import { workOut, type Scene } from "./work-out";

/**
 * Which theme is on, by day and by night, and those that somebody made or brought along. Kept in this browser, like the look.
 * `public/first.js` puts the same colours on before the first picture, from what `putOn` wrote down.
 */
export interface Draft {
  theme: Theme;
  /** What it was before the first change. */
  from: Theme;
  /** What was chosen by hand, as "light.accent". The other look follows as long as nobody touched it there. */
  touched: string[];
}
export type Field = "accent" | "ground" | "text" | "light";

export interface Themes {
  on: Record<Look, string>;
  own: Record<string, Theme>;
  /** From plugins that are installed and switched on. */
  plugins: Record<string, Theme>;
  draft: Draft | null;
  /** A colour is being drawn right now. */
  drawing: boolean;
}

export const DRAFT = "draft";
const KEYS = { on: "open-maker.theme", own: "open-maker.themes", draft: "open-maker.theme-draft", plugins: "open-maker.theme-plugins", first: "open-maker.theme-first" };
const hearing = new Set<() => void>();
let now: Themes = kept();
let undo: (Draft | null)[] = [];

// What there is

export function themeOf(id: string, all: Themes = now): Theme | null {
  if (id === DRAFT) return all.draft?.theme ?? null;
  return (Object.hasOwn(READY, id) ? READY[id] : Object.hasOwn(all.own, id) ? all.own[id] : Object.hasOwn(all.plugins, id) ? all.plugins[id] : null) ?? null;
}

/** The theme that is on in this look. One that is gone gives way to the usual one. */
export function onIn(look: Look, all: Themes = now): { id: string; theme: Theme } {
  const theme = themeOf(all.on[look], all);
  return theme ? { id: all.on[look], theme } : { id: USUAL[look], theme: READY[USUAL[look]]! };
}

const lookNow = (): Look => (document.documentElement.dataset.look === "dark" ? "dark" : "light");

// Putting it on

let worn: string[] = [];

/** Puts the colours on the page. The usual two are the stylesheets as they stand. */
export function putOn() {
  const root = document.documentElement;
  const look = lookNow();
  const usual = isUsual(onIn(look).id, look);
  const vars = usual ? {} : workOut(onIn(look).theme[look], look).vars;
  for (const name of [...worn, ...Array.from(root.style)]) if (name.startsWith("--") && !Object.hasOwn(vars, name)) root.style.removeProperty(name);
  for (const [name, value] of Object.entries(vars)) root.style.setProperty(name, value);
  worn = Object.keys(vars);
  if (usual) delete root.dataset.theme;
  else root.dataset.theme = "";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", onIn(look).theme[look].ground);
}

/** Written down when somebody has chosen, and not with every step of a drag. */
function writeFirst() {
  const first = Object.fromEntries(LOOKS.map((look) => [look, isUsual(onIn(look).id, look) ? null : workOut(onIn(look).theme[look], look).vars]));
  if (first.light || first.dark) keep(KEYS.first, first);
  else forget(KEYS.first);
}

function change(more: Partial<Themes>, { softly = true, write = true } = {}) {
  now = { ...now, ...more };
  if (write) writeAll();
  const show = () => {
    putOn();
    hearing.forEach((tell) => tell());
  };
  if (softly) soften(show);
  else show();
}

function writeAll() {
  if (now.on.light === USUAL.light && now.on.dark === USUAL.dark) forget(KEYS.on);
  else keep(KEYS.on, now.on);
  for (const which of ["own", "plugins"] as const) if (Object.keys(now[which]).length) keep(KEYS[which], now[which]);
  else forget(KEYS[which]);
  if (now.draft) keep(KEYS.draft, now.draft);
  else forget(KEYS.draft);
  writeFirst();
  keepThere();
}

let timer = 0;
/**
 * One look melts into the other, in 200 ms. The browser lays the old picture of the page over the new one, with the 3D view and all.
 * One that can't do that changes each colour by itself: `:root[data-changing]` in open-maker.css.
 */
export function soften(does: () => void) {
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches) return does();
  if (typeof document.startViewTransition === "function") {
    const melting = document.startViewTransition(does);
    // It is skipped when the next one begins, or when nobody sees the page. The change itself is made all the same.
    for (const part of [melting.ready, melting.finished]) part.catch(() => undefined);
    return;
  }
  document.documentElement.dataset.changing = "";
  does();
  window.clearTimeout(timer);
  timer = window.setTimeout(() => delete document.documentElement.dataset.changing, 240);
}

// Choosing

/** For both looks. `only` leaves the other one as it is. */
export const choose = (id: string, only?: Look) => change({ on: only ? { ...now.on, [only]: id } : { light: id, dark: id } });

/** A new one for the list, and it is on at once. One of the same name is only replaced when `replace` says so. */
export function add(theme: Theme, replace?: string): string {
  const same = Object.entries(now.own).find(([, one]) => JSON.stringify(one) === JSON.stringify(theme))?.[0];
  const id = same ?? replace ?? freeId();
  const own = { ...now.own, [id]: same ? theme : { ...theme, name: freeName(theme.name, id) } };
  change({ own, on: { light: id, dark: id } });
  return id;
}

export function remove(id: string) {
  const own = Object.fromEntries(Object.entries(now.own).filter(([one]) => one !== id));
  const on = Object.fromEntries(LOOKS.map((look) => [look, now.on[look] === id ? USUAL[look] : now.on[look]])) as Themes["on"];
  change({ own, on });
}

function freeId(): string {
  const id = `own-${Math.random().toString(36).slice(2, 10)}`;
  return Object.hasOwn(now.own, id) ? freeId() : id;
}

function freeName(name: string, id: string): string {
  const taken = new Set([...Object.values(READY).map((one) => one.name), ...Object.entries(now.own).filter(([one]) => one !== id).map(([, one]) => one.name)].map((one) => one.toLowerCase()));
  let free = name;
  for (let number = 2; taken.has(free.toLowerCase()); number += 1) free = `${[...name].slice(0, 36).join("")} ${number}`;
  return free;
}

/** What the plugins bring, from the cards of `/api/plugins`. A plugin that is gone or off takes its theme with it. */
export function takeFromPlugins(cards: { name: string; installed: boolean; on?: boolean; theme?: unknown }[]) {
  const found = cards.flatMap(({ name, installed, on = installed, theme }) => {
    const read = installed && on ? themeOrNot(theme) : null;
    return read ? [[`plugin-${name}`, read] as const] : [];
  });
  const plugins = Object.fromEntries(found);
  if (JSON.stringify(plugins) !== JSON.stringify(now.plugins)) change({ plugins });
}

// Making one's own

/** A drag is many of these. Undo goes back to where it began: `beginChange`. */
export function setColour(look: Look, field: Field, colour: string) {
  const begun = now.draft ?? { theme: onIn(look).theme, from: onIn(look).theme, touched: [] };
  const other: Look = look === "light" ? "dark" : "light";
  const touched = [...new Set([...begun.touched, `${look}.${field}`])];
  const here = withOne(begun.theme[look], begun.from[look], look, field, colour);
  const follows = !touched.includes(`${other}.${field}`);
  const there = follows ? withOne(begun.theme[other], begun.from[other], other, field, asIn(other, field, colour, begun.from[other][field])) : begun.theme[other];
  const theme = { ...begun.theme, [look]: here, [other]: there };
  change({ draft: { ...begun, theme, touched }, on: { light: DRAFT, dark: DRAFT } }, { softly: false, write: false });
}

export function beginChange() {
  undo = [...undo.slice(-49), now.draft];
  now = { ...now, drawing: true };
}

/** A drag is over: now it is written down. */
export function endChange() {
  now = { ...now, drawing: false };
  writeAll();
  hearing.forEach((tell) => tell());
}

let before: Themes["on"] | null = null;
/** What was on before one began to make one's own. */
export function beginOwn() {
  before = now.on.light === DRAFT ? before : now.on;
  if (now.draft) choose(DRAFT);
}

export const canUndo = () => undo.length > 0;
export function undoOne() {
  if (!undo.length) return;
  const draft = undo.at(-1)!;
  undo = undo.slice(0, -1);
  change({ draft, on: draft ? { light: DRAFT, dark: DRAFT } : (before ?? USUAL) });
}

export function throwAway() {
  undo = [];
  change({ draft: null, on: before && !Object.values(before).includes(DRAFT) ? before : USUAL });
}

/** The draft gets its name, and is a theme like the others. */
export function saveDraft(name: string) {
  if (!now.draft || !isName(name)) return null;
  const theme = { ...now.draft.theme, name: name.trim(), by: "" };
  const same = Object.entries(now.own).find(([, one]) => one.name.toLowerCase() === theme.name.toLowerCase())?.[0];
  undo = [];
  now = { ...now, draft: null };
  return add(theme, same);
}

/** One colour of the six. What belongs to the ground, the card and the grid, moves with it. */
function withOne(colours: Colours, from: Colours, look: Look, field: Field, colour: string): Colours {
  if (field !== "ground") return { ...colours, [field]: colour };
  const [g, ground, paper, grid] = [toLch(colour), toLch(from.ground), toLch(from.paper), toLch(from.grid)];
  return {
    ...colours,
    ground: colour,
    paper: toHex({ l: within(g.l + paper.l - ground.l, 0, look === "light" ? 0.994 : 1), c: g.c * (look === "light" ? 0.38 : 1.25), h: g.h }),
    grid: toHex({ l: within(g.l + grid.l - ground.l, 0, 1), c: within(g.c * 1.9, 0, 0.12), h: g.h }),
  };
}

/** The same colour for the other look: its hue, as strong as it is bearable there, and as light as it was there. */
function asIn(look: Look, field: Field, colour: string, there: string): string {
  const { l, c, h } = toLch(colour);
  const base = toLch(there);
  if (field === "light") return colour;
  if (field === "accent") return toHex({ l: look === "dark" ? Math.min(base.l, 0.88) : within(l - 0.3, 0.33, 0.55), c: look === "dark" ? Math.min(c, 0.1) : Math.min(c * 1.3, 0.16), h });
  if (field === "text") return toHex({ l: base.l, c: Math.min(c, look === "dark" ? 0.03 : 0.04), h });
  return toHex({ l: base.l, c: look === "dark" ? within(c * 1.3, 0, 0.04) : within(c * 0.6, 0, 0.035), h });
}

// For React

const listen = (tell: () => void) => (hearing.add(tell), () => void hearing.delete(tell));
export const useThemes = () => useSyncExternalStore(listen, () => now);

/** Today's constants, for as long as nobody chose anything else. */
const USUAL_SCENE: Record<Look, Scene> = {
  light: { cell: "#dedacd", section: "#c9c4b3", shadow: "#000000", cool: "#a9bdff", warm: "#ffd9a0", edge: "#a9bbff", pool: "#22366c", measure: "#2e54ff" },
  dark: { cell: "#2c4076", section: "#3f5796", shadow: "#000000", cool: "#a9bdff", warm: "#ffd9a0", edge: "#a9bbff", pool: "#22366c", measure: "#2e54ff" },
};
export function useScene(dark: boolean): Scene {
  const all = useThemes();
  const look: Look = dark ? "dark" : "light";
  const { id, theme } = onIn(look, all);
  const [usual, colours] = [isUsual(id, look), theme[look]];
  const scene = useMemo(() => (usual ? USUAL_SCENE[look] : workOut(colours, look).scene), [usual, colours, look]);
  // With each new colour the shadow and the pool of light are made anew, with memory of their own. So they wait until the hand lets go.
  const [settled, setSettled] = useState(scene);
  if (!all.drawing && settled !== scene) setSettled(scene);
  return useMemo(() => ({ ...scene, shadow: settled.shadow, pool: settled.pool }), [scene, settled]);
}

// In this browser

function kept(): Themes {
  const themes = (given: unknown) => Object.fromEntries(Object.entries(isObject(given) ? given : {}).flatMap(([id, one]) => {
    const theme = /^(own|plugin)-[\w.-]+$/.test(id) ? themeOrNot(one) : null;
    return theme ? [[id, theme]] : [];
  }));
  const [on, draft] = [read(KEYS.on), read(KEYS.draft)];
  const [theme, from] = isObject(draft) ? [themeOrNot(draft.theme), themeOrNot(draft.from)] : [null, null];
  const id = (look: Look) => (isObject(on) && typeof on[look] === "string" ? on[look] : USUAL[look]);
  return {
    on: { light: id("light"), dark: id("dark") },
    own: themes(read(KEYS.own)),
    plugins: themes(read(KEYS.plugins)),
    draft: theme && from ? { theme, from, touched: Array.isArray((draft as Record<string, unknown>).touched) ? ((draft as { touched: unknown[] }).touched).filter((one): one is string => typeof one === "string") : [] } : null,
    drawing: false,
  };
}

/** Reads again what is kept. For the start, and for the tests. */
export function readAgain() {
  now = kept();
  [undo, before] = [[], null];
  putOn();
  hearing.forEach((tell) => tell());
}

function isObject(given: unknown): given is Record<string, unknown> {
  return typeof given === "object" && given !== null && !Array.isArray(given);
}

function read(key: string): unknown {
  try {
    return JSON.parse(window.localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function keep(key: string, what: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(what));
  } catch {
    // Then it is the usual one next time.
  }
}

function forget(key: string) {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Nothing was kept.
  }
}

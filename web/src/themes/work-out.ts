import { contrast, onTop, reach, thin, toHex, toLch, within, type Lch } from "./oklch";
import type { Colours, Look } from "./theme";

/**
 * From the six colours of a theme to all colours of the page. The steps between them are those of Morning by day and Evening by
 * night, so with their six colours nearly the same comes out as stands in `open-maker.css`, `calm.css` and `dark.css`.
 *
 * Words reach a contrast of 4.5 to 1 against everything they stand on, the large line and what one presses 3 to 1. What
 * doesn't is moved until it does, and `moved` says what that was.
 */
export interface Painted {
  vars: Record<`--${string}`, string>;
  scene: Scene;
  moved: Partial<Record<keyof Colours, "lighter" | "darker">>;
}

/** What the 3D view takes: it has no CSS. */
export interface Scene {
  cell: string;
  section: string;
  shadow: string;
  /** The two lights from behind, at night. */
  cool: string;
  warm: string;
  /** The edges of a dark plastic at night. */
  edge: string;
  /** The light of the lamp on the ground around a design, at night. */
  pool: string;
  measure: string;
}

export const WORDS = 4.5;
export const LARGE = 3;
/** The grid is quiet, but it can be seen. */
const GRID = 1.16;
/** The line under a link, and an empty ring. */
const FAINT = 3;

const known: Record<Look, WeakMap<Colours, Painted>> = { light: new WeakMap(), dark: new WeakMap() };

/** The same six colours give the same answer, which several places ask for with every step of a drag. So it is kept. */
export function workOut(given: Colours, look: Look): Painted {
  const painted = known[look].get(given) ?? (look === "light" ? byDay : byNight)(given);
  known[look].set(given, painted);
  return painted;
}

const lighter = (colour: Lch, by: number, strength = 1): Lch => ({ l: colour.l + by, c: colour.c * strength, h: colour.h });
/** Between two colours, `far` of the way in lightness and `tint` of the way in what colour they have. */
const between = (from: string, to: string, far: number, tint: number): string => {
  const [a, b] = [toLch(from), toLch(to)];
  const at = (colour: Lch) => [colour.c * Math.cos((colour.h * Math.PI) / 180), colour.c * Math.sin((colour.h * Math.PI) / 180)] as const;
  const [x, y] = at(a).map((part, axis) => part + (at(b)[axis]! - part) * tint) as [number, number];
  return toHex({ l: a.l + (b.l - a.l) * far, c: Math.hypot(x, y), h: (Math.atan2(y, x) * 180) / Math.PI });
};

/** The lightness of a colour, held between two. Only then is it written anew: what fits stays as it was given. */
const held = (hex: string, least: number, most: number) => {
  const colour = toLch(hex);
  return colour.l >= least && colour.l <= most ? hex : toHex({ ...colour, l: within(colour.l, least, most) });
};

function byDay(given: Colours): Painted {
  const ground = held(given.ground, 0.8, 0.99);
  const [g, light] = [toLch(ground), held(given.light, 0.68, 0.96)];
  const paper = held(given.paper, Math.max(0.9, g.l), 1);
  const step = (by: number, strength: number) => toHex(lighter(g, by, strength));
  const [stage, tile, tileOver, deep, groove] = [step(-0.018, 1.2), between(ground, paper, 0.16, 0.16), step(-0.027, 1.4), step(-0.043, 1.5), step(-0.076, 1.5)];
  const write = "#ffffff";
  const pressed = toHex({ l: 0.22, c: within(g.c * 0.8, 0, 0.03), h: g.h });
  const s = toLch(light);
  const mark = toHex({ l: 0.923, c: within(s.c * 0.57, 0, 0.1), h: s.h });
  const all = [ground, paper, stage, tile, tileOver, deep, write, ...[ground, paper, stage, tile].map((under) => onTop(pressed, 0.09, under))];

  const text = reach(given.text, [...all, groove, mark], WORDS, "darker");
  const accent = reach(given.accent, all, LARGE, "darker");
  const { onAccent, accentOver } = pressable(accent, write, text);
  const shadow = toHex({ l: 0.213, c: within(g.c * 1.4, 0, 0.04), h: g.h });
  const cobalt = reach("#2e54ff", all, LARGE, "darker");
  const grid = reach(given.grid, [stage], GRID, "darker");

  return {
    moved: said(given, { ground, paper, text, accent, light, grid }),
    scene: { cell: grid, section: toHex(lighter(toLch(grid), -0.068, 1.35)), shadow: toHex({ l: 0.16, c: within(g.c * 1.6, 0, 0.04), h: g.h }), cool: "#a9bdff", warm: "#ffd9a0", edge: "#a9bbff", pool: "#22366c", measure: cobalt },
    vars: {
      "--ground": ground,
      "--paper": paper,
      "--stage": stage,
      "--tile": tile,
      "--tile-over": tileOver,
      "--deep": deep,
      "--card": tile,
      "--field": "transparent",
      "--write": write,
      "--on-stage": paper,
      "--pop": paper,
      "--pop-tile": tile,
      "--box-ground": tile,
      "--chat-ground": tile,
      "--chat-write": write,
      "--chat-over": deep,
      "--under-thumb": deep,
      "--wall": deep,
      "--wall-over": groove,
      "--rule": step(-0.037, 1.5),
      "--groove": groove,
      "--over": thin(pressed, 0.05),
      "--on": thin(pressed, 0.09),
      "--pale": thin(pressed, 0.09),
      "--ink": text,
      "--body": reach(between(text, ground, 0.179, 0.1), all, WORDS, "darker"),
      "--soft": reach(between(text, ground, 0.368, 0.12), all, WORDS, "darker"),
      "--faint": reach(between(text, ground, 0.68, 0.9), [ground, paper, stage, tile], FAINT, "darker"),
      "--forest": accent,
      "--headline": accent,
      "--on-forest": onAccent,
      "--forest-over": accentOver,
      "--olive": reach(accent, all, WORDS, "darker"),
      "--cobalt": cobalt,
      "--halo": thin(cobalt, 0.22),
      "--blue": reach("#2448e6", all, WORDS, "darker"),
      "--red": reach("#c02a1f", all, WORDS, "darker"),
      "--caret": cobalt,
      "--mark": mark,
      "--sun": light,
      "--sun-halo": toHex({ l: 0.937, c: within(s.c * 0.5, 0, 0.09), h: s.h }),
      ...lamp(light),
      "--pen": reach(toHex({ l: 0.479, c: within(g.c * 1.67, 0.008, 0.05), h: g.h }), [ground, paper, stage], LARGE, "darker"),
      "--sketch-paper": paper,
      "--behind": thin(shadow, 0.34),
      "--low": `0 1px 2px ${thin(shadow, 0.06)}, 0 4px 14px ${thin(shadow, 0.06)}`,
      "--lifted": `0 20px 48px -12px ${thin(shadow, 0.26)}, 0 3px 10px ${thin(shadow, 0.07)}`,
      "--float": `0 16px 38px -14px ${thin(shadow, 0.24)}, 0 2px 6px ${thin(shadow, 0.05)}`,
      "--under-write": `0 10px 30px -10px ${thin(shadow, 0.28)}, 0 1px 6px ${thin(shadow, 0.09)}`,
    },
  };
}

function byNight(given: Colours): Painted {
  const ground = held(given.ground, 0.13, 0.3);
  const [g, light] = [toLch(ground), held(given.light, 0.68, 0.96)];
  const paper = held(given.paper, g.l, 0.36);
  const p = toLch(paper);
  const step = (by: number, strength: number) => toHex({ l: Math.min(p.l + by, 0.5), c: within(p.c * strength, 0, 0.1), h: p.h });
  const stage = toHex(lighter(g, 0.011, 1.17));
  const [onStage, box, tile, pop, write] = [step(0.023, 1.2), step(0.032, 1.22), step(0.044, 1.27), step(0.054, 1.4), step(0.06, 1.47)];
  const [chat, tileOver, popTile, chatWrite, groove, chatOver] = [step(0.085, 1.6), step(0.092, 1.6), step(0.101, 1.72), step(0.115, 1.8), step(0.128, 1.9), step(0.14, 1.97)];
  const [wall, wallOver] = [step(0.164, 2.2), step(0.224, 2.8)]; // only names in the full colour of the words stand on them
  const pressed = toHex({ l: 0.879, c: within(g.c * 2, 0, 0.06), h: g.h });
  const s = toLch(light);
  const all = [ground, paper, stage, onStage, box, tile, pop, write, chat, tileOver, popTile, chatWrite, groove, chatOver, ...[ground, paper, stage, onStage, tile, pop].map((under) => onTop(pressed, 0.11, under))];

  const text = reach(given.text, [...all, wall, wallOver], WORDS, "lighter");
  const accent = reach(given.accent, all, LARGE, "lighter");
  const a = toLch(accent);
  const { onAccent, accentOver } = pressable(accent, toHex({ l: 0.179, c: within(a.c * 0.18, 0, 0.03), h: a.h }), text);
  const cobalt = reach("#7391ff", all, LARGE, "lighter");
  const grid = reach(given.grid, [stage], GRID, "lighter");
  const cool = toHex({ l: 0.807, c: within(g.c * 3.2, 0.015, 0.096), h: g.h });

  return {
    moved: said(given, { ground, paper, text, accent, light, grid }),
    scene: { cell: grid, section: toHex(lighter(toLch(grid), 0.085, 1.1)), shadow: "#000000", cool, warm: toHex({ l: 0.9, c: within(s.c * 0.5, 0, 0.085), h: s.h }), edge: cool, pool: step(0.153, 2.4), measure: cobalt },
    vars: {
      "--ground": ground,
      "--paper": paper,
      "--stage": stage,
      "--tile": tile,
      "--tile-over": tileOver,
      "--deep": tileOver,
      "--card": tile,
      "--field": "transparent",
      "--write": write,
      "--on-stage": onStage,
      "--pop": pop,
      "--pop-tile": popTile,
      "--box-ground": box,
      "--chat-ground": chat,
      "--chat-write": chatWrite,
      "--chat-over": chatOver,
      "--under-thumb": step(0.215, 2.3),
      "--wall": wall,
      "--wall-over": wallOver,
      "--rule": step(0.08, 1.45),
      "--groove": groove,
      "--over": thin(pressed, 0.06),
      "--on": thin(pressed, 0.11),
      "--pale": chatWrite,
      "--ink": text,
      "--body": reach(between(text, ground, 0.115, 0.6), all, WORDS, "lighter"),
      "--soft": reach(between(text, ground, 0.331, 1.4), all, WORDS, "lighter"),
      "--faint": reach(between(text, ground, 0.55, 1.7), [ground, paper, stage, tile], FAINT, "lighter"),
      "--forest": accent,
      "--headline": accent,
      "--on-forest": onAccent,
      "--forest-over": accentOver,
      "--olive": reach(accent, all, WORDS, "lighter"),
      "--cobalt": cobalt,
      "--halo": thin(cobalt, 0.22),
      "--blue": reach("#92a9ff", all, WORDS, "lighter"),
      "--red": reach("#ff8a7a", all, WORDS, "lighter"),
      "--caret": cobalt,
      "--mark": reach(toHex({ l: 0.465, c: within(s.c * 0.5, 0, 0.085), h: s.h }), [text], WORDS, "darker"),
      "--sun": light,
      "--sun-halo": thin(light, 0.24),
      ...lamp(light),
      "--pen": toHex({ l: 0.877, c: within(g.c, 0, 0.03), h: g.h }),
      "--sketch-paper": box,
      "--behind": thin(toHex({ l: 0.13, c: within(g.c * 0.8, 0, 0.03), h: g.h }), 0.6),
      "--low": "0 1px 2px rgb(0 0 0 / 0.2), 0 6px 18px rgb(0 0 0 / 0.22)",
      "--lifted": "0 22px 50px -12px rgb(0 0 0 / 0.62), 0 3px 10px rgb(0 0 0 / 0.24)",
      "--float": "0 18px 40px -14px rgb(0 0 0 / 0.6), 0 2px 8px rgb(0 0 0 / 0.2)",
      "--under-write": "0 14px 36px -10px rgb(0 0 0 / 0.5), 0 2px 6px rgb(0 0 0 / 0.18)",
    },
  };
}

/** What stands on a button of the accent, which may be any colour, and what the button turns to under the pointer. Both can be read. */
function pressable(accent: string, usual: string, other: string) {
  const onAccent = [usual, other].find((one) => contrast(one, accent) >= WORDS) ?? [reach(usual, [accent], WORDS, "lighter"), reach(usual, [accent], WORDS, "darker")].sort((a, b) => contrast(b, accent) - contrast(a, accent))[0]!;
  const a = toLch(accent);
  const accentOver = [0.012 + 0.09 * (1 - a.l), -0.05].map((by) => toHex({ ...a, l: a.l + by })).find((one) => contrast(one, onAccent) >= WORDS && one !== accent) ?? accent;
  return { onAccent, accentOver };
}

/** The lamp and the print head: its light, the brass, its eyes, and the drop at the nozzle. */
function lamp(light: string) {
  const { l, c, h } = toLch(light);
  return { "--lamp": toHex({ l, c: c * 0.86, h: h + 2 }), "--brass": toHex({ l: l - 0.065, c: c * 0.7, h: h - 3 }), "--eyes": toHex({ l: Math.min(l + 0.05, 0.97), c: c * 0.84, h: h + 4 }), "--drop": toHex({ l: l - 0.03, c, h: h - 6 }), "--moon": toHex({ l: 0.935, c: Math.min(c * 0.45, 0.08), h }) };
}

function said(given: Colours, used: Colours): Painted["moved"] {
  const moved: Painted["moved"] = {};
  for (const field of Object.keys(used) as (keyof Colours)[]) {
    if (used[field] === given[field]) continue;
    moved[field] = toLch(used[field]).l > toLch(given[field]).l ? "lighter" : "darker";
  }
  return moved;
}

import { describe, expect, it } from "vitest";
import css from "../open-maker.css?raw";
import calm from "../start/calm.css?raw";
import dark from "../start/dark.css?raw";
import eye from "../start/eye.css?raw";
import { contrast, fromHsv, hexOf, onTop, partsOf, toHex, toHsv, toLch } from "./oklch";
import { READY, THEIR_OWN } from "./ready";
import sizes from "../sizes.css?raw";
import { FIELDS, LOOKS, type Colours, type Look } from "./theme";
import { LARGE, WORDS, workOut, type Painted } from "./work-out";

const GROUNDS = ["--ground", "--paper", "--stage", "--on-stage", "--pop", "--pop-tile", "--tile", "--tile-over", "--deep", "--write", "--box-ground", "--chat-ground", "--chat-write", "--chat-over"];
/** What stands on what, and how well it has to be told from it. Everything that the page writes or lets one press is here. */
const PAIRS: [string[], string[], number][] = [
  [["--ink", "--body", "--soft", "--blue", "--red", "--olive"], GROUNDS, WORDS],
  [["--ink"], ["--groove", "--mark"], WORDS],
  [["--on-forest"], ["--forest", "--forest-over"], WORDS],
  [["--paper", "--pop"], ["--olive"], WORDS],
  [["--headline", "--forest", "--cobalt"], GROUNDS, LARGE],
  [["--caret"], ["--write", "--tile", "--paper", "--chat-write"], LARGE],
  [["--faint"], ["--ground", "--paper"], LARGE],
  [["--ink"], ["--wall", "--wall-over"], WORDS],
  [["--pen"], ["--ground", "--paper"], LARGE],
];

/** A see-through colour as it looks on what lies under it. */
function seen({ vars }: Painted, name: string, under = "--paper"): string {
  const value = vars[name as `--${string}`]!;
  const parts = /^rgb\((\d+) (\d+) (\d+) \/ ([\d.]+)\)$/.exec(value);
  return parts ? onTop(hexOf(parts.slice(1, 4).map((one) => Number(one) / 255)), Number(parts[4]), vars[under as `--${string}`]!) : value;
}

function unread(painted: Painted): string[] {
  const found: string[] = [];
  const look = (one: string, name: string, other: string, on: string, least: number) => {
    const has = contrast(one, other);
    if (has < least) found.push(`${name} ${one} on ${on} ${other}: ${has.toFixed(2)}`);
  };
  for (const [words, grounds, least] of PAIRS) for (const word of words) for (const ground of grounds) look(seen(painted, word), word, seen(painted, ground), ground, least);
  // Where the pointer is, and where one is.
  for (const word of ["--ink", "--body", "--soft"]) for (const over of ["--over", "--on"]) for (const under of ["--ground", "--paper", "--stage", "--tile", "--pop"]) look(seen(painted, word), word, seen(painted, over, under), `${over} over ${under}`, WORDS);
  look(painted.scene.cell, "the grid", painted.vars["--stage"]!, "--stage", 1.15);
  look(painted.scene.measure, "a measure", painted.vars["--stage"]!, "--stage", LARGE);
  return found;
}

/** The same "random" ones each time, so that a red test stays red. */
function chance(seed: number) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 2 ** 32;
    return state / 2 ** 32;
  };
}

describe("the themes that come with Open Maker", () => {
  it("are eight, each for day and night", () => expect(Object.values(READY).map(({ name }) => name)).toEqual(["Morning", "Evening", "Garden", "Clay", "Lagoon", "Plum", "Paper", "Slate"]));

  for (const [id, theme] of Object.entries(READY)) for (const look of LOOKS) {
    it(`${id} can be read in ${look}, and nothing had to be moved for it`, () => {
      const painted = workOut(theme[look], look);
      expect(unread(painted)).toEqual([]);
      expect(painted.moved).toEqual({});
      expect(Object.values(painted.vars).join()).not.toMatch(/#000000/);
      for (const field of ["--ground", "--paper", "--ink"]) expect(toLch(painted.vars[field as "--ink"]!).l).toBeGreaterThan(0.15);
    });
  }
});

describe("any six colours", () => {
  it("can be read, 200 times by chance", () => {
    const next = chance(20261224);
    const wrong: string[] = [];
    for (let round = 0; round < 200; round += 1) {
      const colours = Object.fromEntries(FIELDS.map((field) => [field, hexOf([next(), next(), next()])])) as unknown as Colours;
      for (const look of LOOKS) wrong.push(...unread(workOut(colours, look)).map((one) => `${look} ${JSON.stringify(colours)} ${one}`));
    }
    expect(wrong).toEqual([]);
  });

  it("can be read, also the strangest", () => {
    const strange = ["#000000", "#ffffff", "#ff0000", "#00ff00", "#0000ff", "#ffff00", "#00ffff", "#ff00ff", "#808080", "#777777"];
    for (const look of LOOKS) for (const ground of strange) for (const rest of strange) {
      const colours: Colours = { ground, paper: ground, text: rest, accent: rest, light: rest, grid: ground };
      expect(unread(workOut(colours, look)), `${look} ${ground} ${rest}`).toEqual([]);
    }
  });

  it("say what was moved, and leave alone what can be read", () => {
    const { light, dark } = READY.garden!;
    expect(workOut({ ...light, text: "#c8c8c8", accent: "#ffee00" }, "light").moved).toEqual({ text: "darker", accent: "darker" });
    expect(workOut({ ...dark, ground: "#ffffff", text: "#333333" }, "dark").moved).toMatchObject({ ground: "darker", text: "lighter" });
    expect(workOut({ ...light, accent: "#702040" }, "light").vars["--forest"]).toBe("#702040");
  });
});

describe("the names of the colours", () => {
  /** What the stylesheets say, one after the other as the page loads them. */
  const today: Record<Look, Record<string, string>> = { light: {}, dark: {} };
  for (const [, night, not, rules] of [css, calm, dark, eye].join("\n").matchAll(/^:root(\[data-look="dark"\])?(:not\(\[data-look="dark"\]\))? \{([^}]*)\}/gm)) {
    const names = Object.fromEntries([...rules!.matchAll(/(--[\w-]+): ([^;]+);/g)].map(([, name, value]) => [name!, value!]));
    if (night) Object.assign(today.dark, names);
    else Object.assign(today.light, names);
    if (!night && !not) today.dark = { ...names, ...today.dark };
  }

  // Whoever gives the page a new colour in one of these files, has to work it out for the themes, too: in work-out.ts.
  it("are all worked out", () => {
    const unused = ["--line", "--halo"]; // no line at all, and a name that no rule asks for
    for (const look of LOOKS) {
      const { vars } = workOut(READY.morning![look], look);
      expect(Object.keys(today[look]).length).toBeGreaterThan(20);
      expect(Object.keys(today[look]).filter((name) => !unused.includes(name) && !Object.hasOwn(vars, name))).toEqual([]);
    }
  });

  it("are no names of sizes", () => {
    const { vars } = workOut(READY.morning!.light, "light");
    expect(Object.keys(vars).filter((name) => sizes.includes(`${name}:`))).toEqual([]);
  });

  // Were the usual colours changed? Then `ready/morning.json` and `ready/evening.json` say what they are now.
  it("come out of today's six colours nearly as they stand there", () => {
    for (const [look, theme] of [["light", READY.morning!], ["dark", READY.evening!]] as const) {
      const { vars } = workOut(theme[look], look);
      for (const [name, value] of Object.entries(today[look])) {
        if (!/^#[0-9a-f]{6}$/.test(value) || name === "--field") continue; // nothing has a line around it
        if (Object.hasOwn(THEIR_OWN[look], name)) {
          expect(value, name).toBe(THEIR_OWN[look][name]);
          continue;
        }
        const [a, b] = [partsOf(value), partsOf(vars[name as `--${string}`]!)];
        expect(Math.max(...a.map((part, at) => Math.abs(part - b[at]!))), `${look} ${name} ${value}`).toBeLessThan(0.12);
      }
    }
  });
});

describe("the sums", () => {
  it("lead there and back", () => {
    const next = chance(7);
    for (let round = 0; round < 300; round += 1) {
      const hex = hexOf([next(), next(), next()]);
      expect(fromHsv(toHsv(hex))).toBe(hex);
      const [a, b] = [partsOf(hex), partsOf(toHex(toLch(hex)))];
      expect(Math.max(...a.map((part, at) => Math.abs(part - b[at]!)))).toBeLessThan(0.005);
    }
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21);
  });
});

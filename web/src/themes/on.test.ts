import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import first from "../../public/first.js?raw";
import { applyLook, chooseLook } from "../start/look";
import { add, beginChange, beginOwn, canUndo, choose, DRAFT, endChange, onIn, readAgain, remove, saveDraft, setColour, takeFromPlugins, throwAway, undoOne } from "./on";
import { toLch } from "./oklch";
import { READY } from "./ready";
import { workOut } from "./work-out";

const root = document.documentElement;
const worn = () => Object.fromEntries(Array.from(root.style).filter((name) => name.startsWith("--")).map((name) => [name, root.style.getPropertyValue(name)]));
const bare = () => {
  root.removeAttribute("style");
  delete root.dataset.theme;
  delete root.dataset.look;
};
/** The page is loaded again: first `first.js`, then the page itself. */
const reload = () => {
  bare();
  new Function(first)();
  const before = { look: root.dataset.look, theme: root.dataset.theme, colours: worn() };
  readAgain();
  applyLook();
  return before;
};

beforeEach(() => vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("dark"), addEventListener: vi.fn() })));
afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
  bare();
  readAgain();
});

describe("the theme that is on", () => {
  it("is the stylesheets as they stand, until somebody chooses", () => {
    for (const look of ["light", "dark"] as const) {
      chooseLook(look);
      expect([onIn(look).theme.name, worn(), root.dataset.theme]).toEqual([look === "light" ? "Morning" : "Evening", {}, undefined]);
    }
  });

  it("is there after the page was loaded again, and before its first picture", () => {
    chooseLook("dark");
    choose("garden");
    const dark = workOut(READY.garden!.dark, "dark").vars;
    expect(worn()).toEqual(dark);
    expect(reload()).toEqual({ look: "dark", theme: "", colours: dark });
    expect(worn()).toEqual(dark);
    chooseLook("light");
    expect(reload().colours).toEqual(workOut(READY.garden!.light, "light").vars);
  });

  it("is as the computer has it, also in the first picture", () => {
    choose("plum", "dark");
    expect(reload()).toMatchObject({ look: "dark", theme: "" }); // this computer is dark
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: vi.fn() }));
    expect(reload()).toEqual({ look: "light", theme: undefined, colours: {} });
    expect([onIn("light").id, onIn("dark").id]).toEqual(["morning", "plum"]);
  });

  it("goes back to the usual one without leaving a colour behind", () => {
    chooseLook("light");
    choose("clay");
    choose("morning");
    expect([worn(), root.dataset.theme]).toEqual([{}, undefined]);
    choose("evening", "dark");
    expect(reload().colours).toEqual({});
    expect(window.localStorage.getItem("open-maker.theme")).toBeNull();
  });

  it("is the usual one when what is kept is broken", () => {
    chooseLook("light");
    for (const broken of ["{", "7", "[]", '{"light": "constructor", "dark": "__proto__"}', '{"light": {"ground": "url(x)"}}', '{"light": "own-1"}']) {
      for (const key of ["theme", "themes", "theme-draft", "theme-plugins", "theme-first"]) window.localStorage.setItem(`open-maker.${key}`, broken);
      expect(() => reload(), broken).not.toThrow();
      expect([onIn("light").id, onIn("dark").id]).toEqual(["morning", "evening"]);
      expect(root.style.getPropertyValue("--ground")).toBe("");
    }
  });

  it("takes only names of colours from what is kept", () => {
    window.localStorage.setItem("open-maker.look", "light");
    window.localStorage.setItem("open-maker.theme-first", JSON.stringify({ light: { "--ground": "#123456", "background-image": "url(https://example.com)", "--x y": "1" } }));
    expect(reload().colours).toEqual({ "--ground": "#123456" });
    expect(root.style.backgroundImage).toBe("");
  });
});

describe("one's own theme", () => {
  const change = (look: "light" | "dark", field: "accent" | "ground" | "text" | "light", ...colours: string[]) => {
    beginChange();
    for (const colour of colours) setColour(look, field, colour);
    endChange();
  };

  it("shows at once, and the other look follows until it is touched", () => {
    chooseLook("light");
    choose("lagoon");
    beginOwn();
    change("light", "accent", "#aa3377", "#cc2266");
    expect(root.style.getPropertyValue("--forest")).toBe("#cc2266");
    const followed = onIn("dark").theme.dark.accent;
    expect(Math.abs(toLch(followed).h - toLch("#cc2266").h)).toBeLessThan(4);
    expect(workOut(onIn("dark").theme.dark, "dark").moved).toEqual({});
    change("dark", "accent", "#99ddff");
    change("light", "accent", "#227744");
    expect([onIn("light").theme.light.accent, onIn("dark").theme.dark.accent]).toEqual(["#227744", "#99ddff"]);
  });

  it("takes cards and grid along with the ground", () => {
    beginOwn();
    change("light", "ground", "#cfe0ff");
    const { ground, paper, grid } = onIn("light").theme.light;
    expect(ground).toBe("#cfe0ff");
    expect(toLch(paper).l).toBeGreaterThan(toLch(ground).l);
    expect(toLch(grid).l).toBeLessThan(toLch(ground).l);
  });

  it("goes back a whole drag at a time, as far as the theme it began from", () => {
    chooseLook("light");
    choose("slate");
    beginOwn();
    change("light", "text", "#333333", "#222222", "#111111");
    change("light", "light", "#ff9900");
    undoOne();
    expect([onIn("light").theme.light.text, onIn("light").theme.light.light]).toEqual(["#111111", READY.slate!.light.light]);
    undoOne();
    expect([onIn("light").id, onIn("dark").id, canUndo()]).toEqual(["slate", "slate", false]);
    undoOne();
    expect(onIn("light").id).toBe("slate");
  });

  it("can be thrown away", () => {
    choose("paper");
    beginOwn();
    change("light", "accent", "#aa0000");
    throwAway();
    expect([onIn("light").id, onIn("dark").id]).toEqual(["paper", "paper"]);
    expect(window.localStorage.getItem("open-maker.theme-draft")).toBeNull();
  });

  it("is kept unsaved, and saved it gets a name of its own", () => {
    beginOwn();
    change("light", "accent", "#aa0000");
    reload();
    expect([onIn("light").id, onIn("light").theme.light.accent]).toEqual([DRAFT, "#aa0000"]);
    expect(saveDraft("<b>")).toBeNull();
    const id = saveDraft("Garden")!;
    reload();
    expect([onIn("light").id, onIn("light").theme.name, onIn("dark").id]).toEqual([id, "Garden 2", id]);
    beginOwn();
    change("light", "accent", "#00aa00");
    expect(saveDraft("garden 2")).toBe(id); // the same name again is the same theme, changed
    expect(onIn("light").theme.light.accent).toBe("#00aa00");
  });

  it("comes from a file only once, and gives way to the usual one when it is gone", () => {
    const dune = { ...READY.clay!, name: "Dune", by: "Somebody" };
    const id = add(dune);
    expect(add({ ...dune })).toBe(id);
    expect(onIn(add({ ...dune, by: "Somebody else" }) === id ? "dark" : "light").theme.name).toBe("Dune 2");
    choose(id);
    remove(id);
    expect([onIn("light").id, onIn("dark").id]).toEqual(["morning", "evening"]);
  });
});

describe("a theme from a plugin", () => {
  const card = (more: object) => ({ name: "dunes", installed: true, theme: { ...READY.clay!, name: "Dunes" }, ...more });

  it("is there while the plugin is on", () => {
    takeFromPlugins([card({}), { name: "threads", installed: true }]);
    choose("plugin-dunes");
    reload();
    expect(onIn("light").theme.name).toBe("Dunes");
    takeFromPlugins([card({ on: false })]);
    expect(onIn("light").id).toBe("morning");
    takeFromPlugins([card({ on: true })]);
    expect(onIn("light").theme.name).toBe("Dunes");
    takeFromPlugins([card({ installed: false })]);
    expect(onIn("light").id).toBe("morning");
  });

  it("is looked at here once more", () => {
    takeFromPlugins([card({ theme: { ...READY.clay!, css: "*{}" } })]);
    choose("plugin-dunes");
    expect(onIn("light").id).toBe("morning");
  });
});

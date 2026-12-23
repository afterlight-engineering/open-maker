import { describe, expect, it } from "vitest";
import css from "./sizes.css?raw";
import { READY } from "./themes/ready";
import { workOut } from "./themes/work-out";

const sheet = css.replace(/\/\*[\s\S]*?\*\//g, "");
/** The sizes of one kind of screen, as the sheet says them. */
const sizes = (from: string) => {
  const block = sheet.slice(sheet.indexOf(from)).split(/:root[^{]*\{/)[1]!.split("}")[0]!;
  return Object.fromEntries([...block.matchAll(/(--[a-z0-9-]+): ([\d.]+)px/g)].map(([, name, size]) => [name!, Number(size)]));
};
const laptop = sizes(":root");
const large = sizes("(min-width: 1800px)");
const larger = sizes("(min-width: 2560px)");

describe("the sizes of the window", () => {
  it("grow together from one kind of screen to the next: letters, signs, buttons, air and panels", () => {
    const grows = Object.keys(laptop).filter((name) => name !== "--hair");
    expect(Object.keys(large).sort()).toEqual(grows.sort());
    expect(Object.keys(larger).sort()).toEqual(grows);
    for (const name of grows) {
      expect([name, large[name]! >= laptop[name]! && larger[name]! >= large[name]! && larger[name]! > laptop[name]!]).toEqual([name, true]);
      // Nothing runs ahead or stays behind: everything is about 8 : 7, and then 9 : 7. A pixel more or less is for the grid of the screen.
      if (name !== "--text-title") {
        expect([name, Math.abs(large[name]! - (laptop[name]! * 8) / 7) <= Math.max(1.2, laptop[name]! * 0.04)]).toEqual([name, true]);
        expect([name, Math.abs(larger[name]! - (laptop[name]! * 9) / 7) <= Math.max(1.6, laptop[name]! * 0.04)]).toEqual([name, true]);
      }
    }
  });

  it("put a sign into the middle of its button on whole pixels, so that it is sharp", () => {
    for (const screen of [laptop, large, larger]) {
      for (const holder of ["--press", "--tool", "--row"]) expect((screen[holder]! - screen["--icon"]!) % 2).toBe(0);
      expect((screen["--bar"]! - screen["--tool"]!) % 2).toBe(0);
      expect((screen["--thumb"]! - screen["--icon"]!) % 2).toBe(0);
    }
  });
});

describe("the names of the sizes", () => {
  it("belong to sizes alone: a colour of the same name would undo one of the two, and nobody would see why", () => {
    const sheets = import.meta.glob("./**/*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    const theirs = Object.entries(sheets).filter(([path]) => !path.endsWith("/sizes.css")).flatMap(([path, text]) => [...text.matchAll(/(--[a-z0-9-]+)\s*:/g)].map(([, name]) => `${name} in ${path}`));
    const painted = Object.keys({ ...workOut(READY.garden!.light, "light"), ...workOut(READY.garden!.dark, "dark") });
    const ours = new Set(Object.keys(laptop));
    expect([...theirs, ...painted].filter((one) => ours.has(one.split(" ")[0]!))).toEqual([]);
  });
});

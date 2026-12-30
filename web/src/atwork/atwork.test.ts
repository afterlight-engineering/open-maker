import { describe, expect, it } from "vitest";
import type { Said, Version } from "../api/types";
import { doingOf } from "./doing";
import { reach } from "./figures";
import { chance, draft, HOW_MANY, lampAt } from "./sheet";

const SHEETS = Array.from({ length: 160 }, (_, i) => draft(chance(i * 7919)));

describe("the sketches", () => {
  it("stay on the ground in front of the lamp, and last about as long as one likes to watch", () => {
    for (const sheet of SHEETS) {
      for (const { points, begins, takes } of sheet.strokes) {
        expect(points.every(([x, z]) => Math.abs(x) < 74 && Math.abs(z) < 74)).toBe(true);
        expect(Number.isFinite(begins) && takes > 0).toBe(true);
      }
      expect(sheet.ends).toBeGreaterThan(6);
      expect(sheet.ends).toBeLessThan(24);
      expect(sheet.high).toBeGreaterThan(8);
    }
  });

  it("are not twice the same, and never the same kind twice in a row", () => {
    const said = SHEETS.map((sheet) => sheet.strokes.map(({ along }) => along.at(-1)!.toFixed(2)).join());
    expect(new Set(said).size).toBe(SHEETS.length);
    const is = chance(5);
    const kinds = new Set<number>();
    let before = -1;
    for (let i = 0; i < 60; i += 1) {
      const { kind } = draft(is, [0, 0], before);
      expect(kind).not.toBe(before);
      kinds.add((before = kind));
    }
    expect(kinds.size).toBe(HOW_MANY);
  });

  it("come from the light: it is at each line's end when that is drawn, and never jumps", () => {
    for (const sheet of SHEETS.slice(0, 40)) {
      for (const stroke of sheet.strokes.filter((one) => !one.hidden)) {
        const { at } = lampAt(sheet, stroke.begins + stroke.takes - 1e-4);
        const end = stroke.points.at(-1)!;
        expect(Math.hypot(at[0] - end[0], at[1] - end[1])).toBeLessThan(0.6);
      }
      let last = lampAt(sheet, 0).at;
      for (let t = 0; t < sheet.ends; t += 1 / 60) {
        const { at } = lampAt(sheet, t);
        expect(Math.hypot(at[0] - last[0], at[1] - last[1])).toBeLessThan(11);
        last = at;
      }
    }
  });
});

describe("the arm", () => {
  it("reaches what it can reach, and bends without breaking for what it can't", () => {
    for (const [out, up] of [[80, 20], [20, 60], [110, 0], [400, 10], [0.01, 1]] as const) {
      const { shoulder, elbow } = reach(out, up);
      expect(Number.isFinite(shoulder) && Number.isFinite(elbow)).toBe(true);
      const at = [68 * Math.cos(shoulder) + 62 * Math.cos(shoulder + elbow), 68 * Math.sin(shoulder) + 62 * Math.sin(shoulder + elbow)] as const;
      if (Math.hypot(out, up) < 129 && Math.hypot(out, up) > 12) expect(Math.hypot(at[0] - out, at[1] - up)).toBeLessThan(0.01);
    }
  });
});

describe("what it says", () => {
  const ai = (more: Partial<Said>): Said[] => [{ who: "you", text: "A cup" }, { who: "ai", text: "", ...more }];
  const now = (talk: Said[], more: Partial<{ working: boolean; drawing: boolean; version: Version | null }> = {}) => doingOf({ talk, working: true, drawing: false, version: null, ...more });

  it("is only what the AI really does", () => {
    expect(now(ai({}))).toMatchObject({ doing: "thinking", first: true });
    expect(now(ai({ text: "I’ll take 80 mm. Then I begin with the" }))).toMatchObject({ doing: "saying", says: "I’ll take 80 mm." });
    expect(now(ai({ lines: [{ says: "Read “threads” of the plugin text-to-cad", status: "done" }] }))).toMatchObject({ doing: "reading", says: "Read “threads” of the plugin text-to-cad" });
    expect(now(ai({ text: "I look.", lines: [{ says: "Web search: “R70 bulb”", status: "done", links: [] }] }))).toMatchObject({ doing: "reading", says: "Web search: “R70 bulb”" });
    expect(now(ai({ text: "I begin.", lines: [{ says: "Drawing", status: "now" }] }))).toMatchObject({ doing: "drawing" });
    expect(now(ai({ lines: [{ says: "The shape is not a closed solid, so it cannot be printed.", status: "failed" }] }))).toMatchObject({ doing: "failed", says: "Trying another way" });
    expect(now(ai({ lines: [{ says: "That was too much for one drawing. Making it simpler", status: "failed" }] }))).toMatchObject({ doing: "failed", says: "Making it simpler" });
    expect(now(ai({ lines: [{ says: "Looked at version 1 from four sides", status: "done" }] }), { version: {} as Version })).toMatchObject({ doing: "looking", first: false });
  });

  it("keeps the sketch up until the design is really on the page", () => {
    const drawn = ai({ text: "I begin.", lines: [{ says: "Version 1: 20 × 20 × 20 mm, drawn in 2 s", status: "done" }] });
    expect(now(drawn)).toMatchObject({ doing: "drawing", first: true });
    expect(now(drawn, { version: {} as Version }).doing).toBe("saying");
  });

  it("is friendly when there is nothing to see in the end", () => {
    expect(now(ai({ trouble: "It ended." }), { working: false })).toMatchObject({ doing: "waiting", says: "That didn’t work. What happened stands in the chat." });
    expect(now(ai({ questions: [{ question: "How wide?" }] }), { working: false })).toMatchObject({ doing: "asking", says: "Your AI has a question for you. It stands in the chat." });
    expect(now(ai({}), { working: false }).says).toBe("Nothing is drawn yet. Say what you would like.");
    expect(now([], { working: false }).doing).toBe("nothing");
    expect(now(ai({ text: "Done." }), { working: false, version: {} as Version }).doing).toBe("nothing");
  });

  it("tells a drawing by hand from the AI's", () => {
    expect(now([], { working: false, drawing: true })).toMatchObject({ doing: "drawing", hand: true });
    expect(now(ai({ lines: [{ says: "Drawing", status: "now" }] })).hand).toBe(false);
  });
});

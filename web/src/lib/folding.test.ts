import { describe, expect, it } from "vitest";
import type { Version } from "../api/types";
import { news, sizesOf, type Seen } from "./folding";

const version = (number: number, ...names: string[]) => ({ number, schema: Object.fromEntries(names.map((name) => [name, { label: name, min: 1, max: 9, step: 1 }])) }) as unknown as Version;
const one = version(1, "width");
const rest = { design: "a", version: one, working: false, asks: false };
const seen: Seen = { design: "a", sizes: sizesOf(one), began: null, asks: false };

describe("a panel that was folded away", () => {
  it("stays away while the person moves sliders, goes back, or looks at another version", () => {
    for (const number of [2, 1, 5]) expect(news(seen, { ...rest, version: version(number, "width") })).toMatchObject({ adjust: false, chat: false });
  });

  it("comes back with another design", () => {
    expect(news(seen, { ...rest, design: "b" })).toMatchObject({ adjust: true, chat: true });
    expect(news(seen, { ...rest, design: null, version: null })).toMatchObject({ adjust: true, chat: true });
  });

  it("comes back once when the AI is done, and only if it changed something", () => {
    const begun = news(seen, { ...rest, working: true });
    expect(begun).toMatchObject({ adjust: false, seen: { began: 1 } });
    const drew = news(begun.seen, { ...rest, working: true, version: version(2, "width") });
    expect(drew).toMatchObject({ adjust: false, seen: { began: 1 } });
    const done = news(drew.seen, { ...rest, version: version(2, "width") });
    expect(done).toMatchObject({ adjust: true, chat: false });
    expect(news(done.seen, { ...rest, version: version(2, "width") }).adjust).toBe(false);
    expect(news(begun.seen, rest).adjust).toBe(false);
  });

  it("comes back when there are other things to set", () => {
    expect(news(seen, { ...rest, version: version(2, "width", "lid") }).adjust).toBe(true);
  });

  it("brings the chat back when the AI has a question", () => {
    const asked = news(seen, { ...rest, working: true, asks: true });
    expect(asked.chat).toBe(true);
    expect(news(asked.seen, { ...rest, working: true, asks: true }).chat).toBe(false);
  });
});

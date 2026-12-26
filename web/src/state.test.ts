import { heard } from "./state";

it("a quiet line about who answers belongs to the answer, and the words come after it", () => {
  const nothing = { talk: [{ who: "you", text: "A box" }] } as unknown as Parameters<typeof heard>[0];
  const now = [{ kind: "model", name: "Brio" } as const, { kind: "note", says: "Brio goes on from here." } as const, { kind: "text", piece: "I draw it." } as const, { kind: "after", says: "And Ada from there." } as const].reduce(heard, nothing);
  expect(now.talk).toEqual([{ who: "you", text: "A box" }, { who: "ai", text: "I draw it.", model: "Brio", note: "Brio goes on from here.", after: "And Ada from there." }]);
});

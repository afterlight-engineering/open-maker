import { describe, expect, it } from "vitest";
import { evenColumns } from "./rows";

const room = (most: number, fewest = 1) => ({ most, fewest });

describe("rows of pictures", () => {
  it("keep pictures at one size, with as small a hole as there can be", () => {
    const columns = (count: number, most: number, fewest = 1) => Number(/repeat\((\d+)/.exec(String(evenColumns(count, room(most, fewest)).gridTemplateColumns))![1]);
    expect([columns(9, 4), columns(8, 4), columns(15, 7), columns(15, 6), columns(10, 4), columns(3, 6), columns(2, 4, 2)]).toEqual([3, 4, 5, 5, 4, 6, 4]);
  });

  it("say nothing before they are measured", () => {
    expect(evenColumns(4, room(0))).toEqual({});
  });
});

import { describe, expect, it } from "vitest";
import { evenColumns, fullRows, rowsOf } from "./rows";

const room = (most: number, fewest = 1) => ({ most, fewest });

describe("rows without a hole", () => {
  it("are as even as they can be, and never longer than what fits", () => {
    expect([rowsOf(4, 3), rowsOf(5, 3), rowsOf(7, 3), rowsOf(8, 5), rowsOf(15, 7), rowsOf(3, 5), rowsOf(0, 3)]).toEqual([[2, 2], [3, 2], [3, 2, 2], [4, 4], [5, 5, 5], [3], []]);
    for (let fit = 1; fit < 9; fit += 1) {
      for (let count = 1; count < 40; count += 1) {
        const rows = rowsOf(count, fit);
        expect(rows.reduce((all, one) => all + one, 0)).toBe(count);
        expect(Math.max(...rows)).toBeLessThanOrEqual(fit);
        expect(Math.max(...rows) - Math.min(...rows)).toBeLessThanOrEqual(1);
      }
    }
  });

  it("fill the grid to its end, row by row", () => {
    for (const [count, most] of [[4, 3], [5, 3], [7, 4], [11, 5], [8, 5]] as const) {
      const { grid, one } = fullRows(count, room(most));
      const columns = Number(/repeat\((\d+)/.exec(String(grid.gridTemplateColumns))![1]);
      const spans = Array.from({ length: count }, (_, at) => Number(String(one(at).gridColumn).split(" ")[1]));
      let at = 0;
      for (const row of rowsOf(count, most)) {
        expect(spans.slice(at, at + row).reduce((all, one) => all + one, 0)).toBe(columns);
        at += row;
      }
    }
  });

  it("keep pictures at one size, with as small a hole as there can be", () => {
    const columns = (count: number, most: number, fewest = 1) => Number(/repeat\((\d+)/.exec(String(evenColumns(count, room(most, fewest)).gridTemplateColumns))![1]);
    expect([columns(9, 4), columns(8, 4), columns(15, 7), columns(15, 6), columns(10, 4), columns(3, 6), columns(2, 4, 2)]).toEqual([3, 4, 5, 5, 4, 6, 4]);
  });

  it("don't draw one or two over the whole width, and say nothing before they are measured", () => {
    expect(fullRows(2, room(5, 3)).grid.gridTemplateColumns).toBe("repeat(3, minmax(0, 1fr))");
    expect(fullRows(4, room(0)).grid).toEqual({});
  });
});

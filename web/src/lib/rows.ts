import { useCallback, useState, type CSSProperties } from "react";
import { size } from "./sizes";

/**
 * How many stand in each row, so that no row has a hole at its end: as many as fit, and the rows as even as they can be.
 * Four where three would fit become two and two. Five become three and two, and the two are a little wider.
 */
export function rowsOf(count: number, fit: number): number[] {
  if (count < 1) return [];
  const rows = Math.ceil(count / Math.max(1, fit));
  const [least, more] = [Math.floor(count / rows), count % rows];
  return Array.from({ length: rows }, (_, row) => least + (row < more ? 1 : 0));
}

const WIDEST = 2; // times the least width: one or two alone don't grow over the whole page

/** How many can stand beside each other in a grid: at most, and at least, so that none becomes too wide. */
export interface Room {
  most: number;
  fewest: number;
}

/** What the grid gets as its `ref`, and the room in it. `least` is the least width of one, a size of sizes.css. Until it is measured there is room for none, and the style sheet says how many. */
export function useRoom(least: `--${string}`) {
  const [room, setRoom] = useState<Room>({ most: 0, fewest: 0 });
  const measure = useCallback((grid: HTMLElement | null) => {
    if (!grid || typeof ResizeObserver === "undefined") return;
    const look = () => {
      const [wide, gap, one] = [grid.clientWidth, parseFloat(getComputedStyle(grid).columnGap) || 0, size(least)];
      const now = { most: Math.max(1, Math.floor((wide + gap) / (one + gap))), fewest: Math.max(1, Math.ceil((wide + gap) / (WIDEST * one + gap))) };
      setRoom((is) => (is.most === now.most && is.fewest === now.fewest ? is : now));
    };
    look();
    const eye = new ResizeObserver(look);
    eye.observe(grid);
    return () => eye.disconnect();
  }, [least]);
  return [measure, room] as const;
}

/** The columns of a grid for so many, and how many of them each one takes. */
export function fullRows(count: number, { most, fewest }: Room): { grid: CSSProperties; one: (at: number) => CSSProperties } {
  if (!most || !count) return { grid: {}, one: () => ({}) };
  const rows = count < fewest ? [fewest] : rowsOf(count, most);
  const columns = [...new Set(rows)].reduce((product, one) => (product * one) / common(product, one), 1);
  const ends = rows.map((_, row) => rows.slice(0, row + 1).reduce((sum, one) => sum + one, 0));
  return {
    grid: { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` },
    one: (at) => ({ gridColumn: `span ${columns / rows[ends.findIndex((end) => at < end)]!}` }),
  };
}

/** For pictures, which have to be of one size: as many columns as leave the smallest hole. Nine where four would fit become three times three. */
export function evenColumns(count: number, { most, fewest }: Room): CSSProperties {
  if (!most || !count) return {};
  const least = Math.max(fewest, Math.ceil(most * 0.6));
  const holes = (columns: number) => (columns - (count % columns)) % columns;
  let best = Math.max(most, least);
  for (let columns = best - 1; columns >= least; columns -= 1) if (count > columns && holes(columns) < holes(best)) best = columns;
  return { gridTemplateColumns: `repeat(${best}, minmax(0, 1fr))` };
}

const common = (a: number, b: number): number => (b ? common(b, a % b) : a);

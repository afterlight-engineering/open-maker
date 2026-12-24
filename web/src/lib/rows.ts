import { useCallback, useState, type CSSProperties } from "react";
import { size } from "./sizes";

const WIDEST = 2; // times the least width: so large may a picture become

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

/** For pictures, which have to be of one size: as many columns as leave the smallest hole. Nine where four would fit become three times three. */
export function evenColumns(count: number, { most, fewest }: Room): CSSProperties {
  if (!most || !count) return {};
  const least = Math.max(fewest, Math.ceil(most * 0.6));
  const holes = (columns: number) => (columns - (count % columns)) % columns;
  let best = Math.max(most, least);
  for (let columns = best - 1; columns >= least; columns -= 1) if (count > columns && holes(columns) < holes(best)) best = columns;
  return { gridTemplateColumns: `repeat(${best}, minmax(0, 1fr))` };
}

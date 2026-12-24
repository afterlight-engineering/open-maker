import { useState, type DragEvent } from "react";
import { keyOf, type Where } from "./where";

/** What is dragged from My projects says so, and nothing else can be dropped. */
const DRAGGED = "application/x-open-maker-design";

export const takeAlong = (event: DragEvent, design: string) => {
  event.dataTransfer.setData(DRAGGED, design);
  event.dataTransfer.effectAllowed = "move";
};

export interface Drops {
  /** The folder that a design is held over. */
  over: string | null;
  on: (to: Where) => object;
}

/** Folders that take a design which is dragged onto them. */
export function useDrop(onDrop: (design: string, to: Where) => void): Drops {
  const [over, setOver] = useState<string | null>(null);
  const takes = (event: DragEvent) => event.dataTransfer.types.includes(DRAGGED);
  const hold = (to: Where) => (event: DragEvent) => {
    if (!takes(event)) return;
    event.preventDefault();
    setOver(keyOf(to));
  };
  const leave = (key: string) => setOver((is) => (is === key ? null : is));
  return {
    over,
    on: (to) => ({
      "data-over": over === keyOf(to) || undefined,
      onDragEnter: hold(to),
      onDragOver: hold(to),
      onDragLeave: (event: DragEvent<HTMLElement>) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) leave(keyOf(to));
      },
      onDrop: (event: DragEvent) => {
        if (!takes(event)) return;
        event.preventDefault();
        setOver(null);
        onDrop(event.dataTransfer.getData(DRAGGED), to);
      },
    }),
  };
}

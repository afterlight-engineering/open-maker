import { useRef, useState, type DragEvent } from "react";
import { keyOf, type Where } from "./where";

/** What is dragged from My projects says so, and nothing else can be dropped. */
const DRAGGED = "application/x-open-maker-design";

export interface Drops {
  /** The folder that a design is held over. */
  over: string | null;
  on: (to: Where) => object;
  /** The same for a design in it: what is dropped there goes beside it, and the folder is marked. */
  beside: (to: Where) => object;
  /** For a design: it can be taken along. `home` is where it lies, so nothing happens there. */
  drag: (design: string, home: Where | null) => object;
}

/** Folders that take a design which is dragged onto them. */
export function useDrop(onDrop: (design: string, to: Where) => void): Drops {
  const [over, setOver] = useState<string | null>(null);
  const home = useRef<string | null>(null);
  /** A folder can lie in the open one, which takes something as well: the inner one hears of it, and no other. */
  const takes = (event: DragEvent, to: Where) => {
    if (!event.dataTransfer.types.includes(DRAGGED)) return false;
    event.stopPropagation();
    return home.current !== keyOf(to);
  };
  const hold = (to: Where) => (event: DragEvent) => {
    if (!takes(event, to)) return;
    event.preventDefault();
    setOver(keyOf(to));
  };
  const leave = (key: string) => setOver((is) => (is === key ? null : is));
  const beside = (to: Where) => ({
    onDragEnter: hold(to),
    onDragOver: hold(to),
    onDragLeave: (event: DragEvent<HTMLElement>) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) leave(keyOf(to));
    },
    onDrop: (event: DragEvent) => {
      if (!takes(event, to)) return;
      event.preventDefault();
      setOver(null);
      onDrop(event.dataTransfer.getData(DRAGGED), to);
    },
  });
  return {
    over,
    beside,
    on: (to) => ({ "data-over": over === keyOf(to) || undefined, ...beside(to) }),
    drag: (design, from) => ({
      draggable: true,
      onDragStart: (event: DragEvent) => {
        event.dataTransfer.setData(DRAGGED, design);
        event.dataTransfer.effectAllowed = "move";
        home.current = from && keyOf(from);
      },
      onDragEnd: () => {
        home.current = null;
        setOver(null);
      },
    }),
  };
}

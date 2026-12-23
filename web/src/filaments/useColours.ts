import { useEffect } from "react";
import type { Design, DesignInList } from "../api/types";
import { colourOf, paint, useColour } from "../lib/colours";
import type { Paint } from "./look";

/**
 * What the open design is shown in. The truth lies in the design's own file. This browser only remembers the first colour of each
 * design, for the small pictures, and learns from here what an AI or another window has painted. A design from before there
 * were filaments has nothing in its file, and keeps what the browser remembers.
 */
export function useColours(design: Design | null, designs: Pick<DesignInList, "id" | "colour">[] | null): Paint {
  const open = design?.id ?? null;
  const remembered = useColour(open);
  const its = design?.filament?.hexes[0];
  useEffect(() => {
    if (open && its && its !== remembered) paint(open, its);
  }, [open, its, remembered]);
  useEffect(() => {
    for (const { id, colour } of designs ?? []) if (colour && id !== open && colourOf(id) !== colour) paint(id, colour);
  }, [designs, open]);
  return design?.filament ?? { hexes: [remembered], finish: "" };
}

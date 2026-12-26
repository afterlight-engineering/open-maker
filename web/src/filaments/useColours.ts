import { useEffect } from "react";
import type { Design, DesignInList } from "../api/types";
import { allOf, colourOf, mainOf, paint, useColour } from "../lib/colours";
import type { Paint } from "./look";

/**
 * What the open design is shown in. The truth lies in the design's own file. This browser only remembers the first colour of each
 * filament, for the small pictures, and learns from here what an AI or another window has painted. A design from before there
 * were filaments has nothing in its file, and keeps what the browser remembers. `parts` are the ones of the version that is shown.
 */
/** What one buys is shown in a grey of its own, so that nobody takes it for something to print, or in the colour its program says it has, like a white puck light. */
export const BOUGHT: Paint = { hexes: ["#9aa0a6"], finish: "matte" };

export function useColours(design: Design | null, designs: Pick<DesignInList, "id" | "colour" | "dressed">[] | null, parts: { name: string; bought?: string | undefined; colour?: { hex: string } | undefined }[] = []): Paint {
  const open = design?.id ?? null;
  const remembered = useColour(open);
  const main = design?.filament?.hexes[0] ?? mainOf(remembered);
  const its = design?.filament || design?.dressed ? allOf(main, Object.fromEntries(Object.entries(design.dressed ?? {}).map(([part, { hexes }]) => [part, hexes[0]!]))) : null;
  useEffect(() => {
    if (open && its && its !== remembered) paint(open, its);
  }, [open, its, remembered]);
  useEffect(() => {
    for (const { id, colour, dressed } of designs ?? []) {
      const all = allOf(colour ?? mainOf(colourOf(id)), dressed);
      if ((colour || dressed) && id !== open && colourOf(id) !== all) paint(id, all);
    }
  }, [designs, open]);
  const bought = Object.fromEntries(parts.filter(({ bought }) => bought).map(({ name, colour }) => [name, colour ? { ...BOUGHT, hexes: [colour.hex] } : BOUGHT]));
  const dressed = parts.some(({ name, bought }) => !bought && design?.dressed?.[name]) ? design!.dressed : undefined;
  return { ...(design?.filament ?? { hexes: [main], finish: "" }), parts: Object.keys(bought).length ? { ...dressed, ...bought } : dressed };
}

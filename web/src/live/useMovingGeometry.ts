import { useEffect, useState } from "react";
import type { BuiltRevision } from "../api/types";
import { percentOf } from "../byhand/edits";
import { blender, partGeometry, stretched, usePartGeometry, type PartGeometry } from "../viewer/geometry";
import { dense, useHeldAdjustment, useMoving, type Shown } from "./live";

/**
 * The shape of the version, and the one on the screen: the same, unless a hand is on a slider. `larger`: how much larger *Size* made the
 * mesh of that one than the version's. What the server says about how its parts move is about the version.
 */
export function useMovingGeometry(built: BuiltRevision | null): { own: PartGeometry | null; geometry: PartGeometry | null; adjusting: boolean; denseDragging: boolean; larger: number } {
  const own = usePartGeometry(built);
  const version = built?.of ?? null;
  const shown = useMoving(version);
  const held = useHeldAdjustment(version);
  const [blend] = useState(blender);
  const blending = shown && ("from" in shown.stand || (shown.stand.axial && "move" in shown.stand.axial));
  useEffect(() => {
    if (!blending) blend.clear();
  }, [blend, blending]);
  const moment = shown ? shape(shown, blend) : null;
  const surface = moment?.surface;
  const edges = moment?.edges;
  useEffect(
    () => () => {
      surface?.dispose(); // what the graphics card holds of it; it gets it again when the shape comes back
      edges?.dispose();
    },
    [surface, edges],
  );
  // Base this on the saved mesh so switching between rough and fine responses never resizes the canvas mid-drag.
  const denseDragging = held && version !== null && dense(version);
  return { own, geometry: moment ?? own, adjusting: held || shown?.settled === false, denseDragging, larger: shown ? shown.stand.percent / percentOf(built?.of?.edits) : 1 };
}

function shape({ stand }: Shown, blend: ReturnType<typeof blender>): PartGeometry {
  let part = "from" in stand ? blend.at(stand.from, stand.to, stand.share)
    : stand.axial && "move" in stand.axial ? blend.estimate(stand.mesh, stand.axial.move) : partGeometry(stand.mesh);
  if ("parts" in stand && stand.parts) part = { ...part, parts: stand.parts };
  return stand.stretch.every((by) => by === 1) ? part : stretched(part, stand.stretch);
}

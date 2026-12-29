import { useEffect, useState } from "react";
import type { BuiltRevision } from "../api/types";
import { percentOf } from "../byhand/edits";
import { blender, partGeometry, stretched, usePartGeometry, type PartGeometry } from "../viewer/geometry";
import { useMoving, type Shown } from "./live";

/**
 * The shape of the version, and the one on the screen: the same, unless a hand is on a slider. `larger`: how much larger *Size* made the
 * mesh of that one than the version's. What the server says about how its parts move is about the version.
 */
export function useMovingGeometry(built: BuiltRevision | null): { own: PartGeometry | null; geometry: PartGeometry | null; larger: number } {
  const own = usePartGeometry(built);
  const shown = useMoving(built?.of ?? null);
  const [blend] = useState(blender);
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
  return { own, geometry: moment ?? own, larger: shown ? shown.stand.percent / percentOf(built?.of?.edits) : 1 };
}

function shape({ stand }: Shown, blend: ReturnType<typeof blender>): PartGeometry {
  let part = "from" in stand ? blend.at(stand.from, stand.to, stand.share) : partGeometry(stand.mesh);
  if ("parts" in stand && stand.parts) part = { ...part, parts: stand.parts };
  return stand.stretch.every((by) => by === 1) ? part : stretched(part, stand.stretch);
}

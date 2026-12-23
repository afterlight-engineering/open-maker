import { useEffect, useState } from "react";
import type { BuiltRevision } from "../api/types";
import { blender, partGeometry, stretched, usePartGeometry, type PartGeometry } from "../viewer/geometry";
import { useMoving, type Shown } from "./live";

/** The shape of the version, and the one on the screen: the same, unless a hand is on a slider. */
export function useMovingGeometry(built: BuiltRevision | null): { own: PartGeometry | null; geometry: PartGeometry | null } {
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
  return { own, geometry: moment ?? own };
}

function shape({ stand }: Shown, blend: ReturnType<typeof blender>): PartGeometry {
  if ("from" in stand) return blend.at(stand.from, stand.to, stand.share);
  const part = partGeometry(stand.mesh);
  return stand.stretch.every((by) => by === 1) ? part : stretched(part, stand.stretch);
}

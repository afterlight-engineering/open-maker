import { useEffect, useState } from "react";
import type { BuiltRevision } from "../api/types";
import { percentOf } from "../byhand/edits";
import { blender, partGeometry, stretched, usePartGeometry, type PartGeometry } from "../viewer/geometry";
import { same } from "./follow";
import { dense, useHeldAdjustment, useMoving, type Shown } from "./live";

/**
 * The shape of the version, and the one on the screen: the same, unless a hand is on a slider. `larger`: how much larger *Size* made the
 * mesh of that one than the version's. What the server says about how its parts move is about the version.
 */
export function useMovingGeometry(built: BuiltRevision | null, plain = false): { own: PartGeometry | null; geometry: PartGeometry | null; adjusting: boolean; previewing: boolean; denseDragging: boolean; larger: number } {
  const own = usePartGeometry(built);
  const version = built?.of ?? null;
  const shown = useMoving(version);
  const held = useHeldAdjustment(version);
  const [blend] = useState(blender);
  const blending = shown && ("from" in shown.stand || (shown.stand.axial && "move" in shown.stand.axial));
  useEffect(() => {
    if (!blending) blend.clear();
  }, [blend, blending]);
  // A size change still shows an estimate after release. Expanding it and
  // rendering its shadow then would compete with the final drawing. Uniform
  // scaling of the saved shape is already exact, so restore that at once.
  const previewing = held || (shown?.settled === false && version !== null && !same(shown.sizes, version.sizes));
  const denseDragging = previewing && version !== null && dense(version);
  const moment = shown ? shape(shown, blend, denseDragging && plain) : null;
  const surface = moment?.surface;
  const edges = moment?.edges;
  useEffect(
    () => () => {
      surface?.dispose(); // what the graphics card holds of it; it gets it again when the shape comes back
      edges?.dispose();
    },
    [surface, edges],
  );
  return { own, geometry: moment ?? own, adjusting: held || shown?.settled === false, previewing, denseDragging, larger: shown ? shown.stand.percent / percentOf(built?.of?.edits) : 1 };
}

function shape({ stand }: Shown, blend: ReturnType<typeof blender>, indexed: boolean): PartGeometry {
  const estimate = indexed ? blend.indexed : blend.estimate;
  let part = "from" in stand ? blend.at(stand.from, stand.to, stand.share)
    : stand.axial && "move" in stand.axial ? estimate(stand.mesh, stand.axial.move) : partGeometry(stand.mesh);
  if ("parts" in stand && stand.parts) part = { ...part, parts: stand.parts };
  return stand.stretch.every((by) => by === 1) ? part : stretched(part, stand.stretch);
}

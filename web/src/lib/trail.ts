/** Which versions of a design were on the screen, one after the other. Undo and Redo walk along it. */
export interface Trail {
  design: string | null;
  seen: number[];
  at: number;
}

export const NO_TRAIL: Trail = { design: null, seen: [], at: -1 };

/** The trail once this version is on the screen. `made` are all versions there are, for a design that was just opened. */
export function walk(trail: Trail, design: string, made: number[], shown: number): Trail {
  if (trail.design !== design) return { design, seen: made, at: made.indexOf(shown) };
  if (trail.seen[trail.at] === shown) return trail;
  if (trail.seen[trail.at - 1] === shown) return { ...trail, at: trail.at - 1 };
  if (trail.seen[trail.at + 1] === shown) return { ...trail, at: trail.at + 1 };
  return { design, seen: [...trail.seen.slice(0, trail.at + 1), shown], at: trail.at + 1 };
}

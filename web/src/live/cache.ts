import type { Drawn } from "./follow";

/** Approximate payload and expanded positions/normals, excluding renderer and object overhead.
 * Keep the newest even if it alone exceeds this preview budget. The saved version lives separately. */
export function retained(newestFirst: readonly Drawn[], budget = 64 * 1024 ** 2) {
  const kept: Drawn[] = [];
  for (const one of newestFirst) {
    const cost = 8 * one.mesh.vertices.length + (8 + 3 * 4 * 2) * one.mesh.indices.length;
    if (kept.length && cost > budget) continue;
    kept.push(one);
    budget -= cost;
    if (budget <= 0 || kept.length === 8) break;
  }
  return kept;
}

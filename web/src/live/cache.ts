import { percentIn, same, type Drawn } from "./follow";

const matches = (a: Drawn, b: Drawn) => percentIn(a) === percentIn(b) && same(a.sizes, b.sizes) && same(b.sizes, a.sizes);

/** Approximate payload and expanded positions/normals, excluding renderer and object overhead.
 * Keep the newest even if it alone exceeds this preview budget. The saved version lives separately. */
export function retained(newestFirst: readonly Drawn[], budget = 64 * 1024 ** 2) {
  // A scrub can produce many rough answers between two releases. Keep the
  // active drawing, then favour exact releases for Undo and backtracking.
  const latest = newestFirst[0];
  if (!latest) return [];
  const finals = newestFirst.filter((one) => !one.rough);
  const active = finals.find((one) => matches(one, latest)) ?? latest;
  const kept: Drawn[] = [];
  for (const one of [active, ...finals, ...newestFirst.filter((item) => item.rough)]) {
    if (kept.some((earlier) => matches(earlier, one))) continue;
    const cost = 8 * one.mesh.vertices.length + (8 + 3 * 4 * 2) * one.mesh.indices.length;
    if (kept.length && cost > budget) continue;
    kept.push(one);
    budget -= cost;
    if (budget <= 0 || kept.length === 8) break;
  }
  return kept;
}

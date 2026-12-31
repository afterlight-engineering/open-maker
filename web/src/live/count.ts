import type { Mesh, Size } from "../api/types";
import type { Drawn, Stand } from "./follow";

// Bound the cost of a temporary display mesh. Dense designs keep the existing fallback.
const MAX_INDICES = 30_000;
const last = new WeakMap<Mesh, { count: number; percent: number; stand: Stand }>();

// Only an estimate created below may share a drawing's immutable viewer buffers.
const prefixes = new WeakMap<Mesh, Mesh>();
export const prefixSource = (mesh: Mesh) => prefixes.get(mesh);

/** Only remove trailing parts when actual drawings agree that this count appends
 * stationary pieces. Never create a placement or enter an estimate in the CAD cache. */
export function countEstimate(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>): Stand | null {
  const names = Object.keys(wanted);
  const [key, second] = names.filter((name) => schema[name]?.kind === "count");
  if (!key || second || drawn.length < 2) return null;
  const count = wanted[key]!, size = schema[key]!;
  if (!Number.isSafeInteger(count) || count < 1 || count < size.min || count > size.max) return null;
  const samples = drawn.filter(({ sizes }) => Object.keys(sizes).length === names.length && names.every((name) => name === key || sizes[name] === wanted[name]));
  if (samples.length < 2) return null;
  const longest = samples.reduce((a, b) => a.sizes[key]! > b.sizes[key]! ? a : b);
  const { mesh, percent = 100 } = longest;
  const total = longest.sizes[key]!;
  if (!(percent > 0) || !Number.isFinite(percent) || total <= count || !samples.some((one) => one.sizes[key]! < total)) return null;
  for (const one of samples) {
    const n = one.sizes[key]!;
    if ((one.percent ?? 100) !== percent || !n || one.mesh.parts?.length !== n || !staticPrefix(one.mesh, mesh)) return null;
  }
  const cached = last.get(mesh);
  if (cached?.count === count && cached.percent === percent) return cached.stand;
  const parts = mesh.parts!.slice(0, count);
  const indices = mesh.indices.slice(0, 3 * parts.reduce((sum, part) => sum + part.triangles, 0));
  let end = 0;
  for (const index of indices) end = Math.max(end, index + 1);
  const vertices = mesh.vertices.slice(0, end * 3);
  const size_mm = [0, 1, 2].map((axis) => {
    let low = Infinity, high = -Infinity;
    for (let i = axis; i < vertices.length; i += 3) {
      low = Math.min(low, vertices[i]!);
      high = Math.max(high, vertices[i]!);
    }
    return (high - low) * 100 / percent;
  });
  const stand: Stand = { mesh: { vertices, indices, parts }, size_mm, percent, stretch: [1, 1, 1] };
  prefixes.set(stand.mesh, mesh);
  last.set(mesh, { count, percent, stand });
  return stand;
}

// The server numbers vertices in first-use order, separately for each part.
function staticPrefix({ parts, indices, vertices }: Mesh, full: Mesh): boolean {
  if (!parts || !full.parts || indices.length > MAX_INDICES || vertices.length > 3 * indices.length) return false;
  const names = new Set<string>();
  let at = 0, next = 0;
  for (const [i, part] of parts.entries()) {
    const other = full.parts[i];
    if (!other || part.opens || part.on || part.bends || !part.name || names.has(part.name)) return false;
    names.add(part.name);
    if (part.name !== other.name || part.lies_on !== other.lies_on || part.triangles !== other.triangles ||
      part.size_mm.length !== 3 || !part.size_mm.every((side, axis) => side === other.size_mm[axis])) return false;
    const start = next, limit = at + 3 * part.triangles;
    if (!Number.isSafeInteger(part.triangles) || part.triangles <= 0 || limit > indices.length) return false;
    for (; at < limit; at++) {
      const index = indices[at]!;
      if (index !== full.indices[at] || !Number.isInteger(index) || index < start || index > next) return false;
      if (index === next) next++;
    }
  }
  return at === indices.length && next * 3 === vertices.length && vertices.every((x, i) => Number.isFinite(x) && x === full.vertices[i]);
}

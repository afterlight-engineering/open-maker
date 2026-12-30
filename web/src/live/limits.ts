import type { Size, Version } from "../api/types";

/** Each limit uses the other slider's actual value, even if that slider has a limit of its own. */
export function maximum(size: Size, sizes: Version["sizes"]) {
  const from = size.max_from && sizes[size.max_from];
  if (typeof from !== "number") return size.max;
  const limit = (size.max_factor ?? 1) * from + (size.max_offset ?? 0);
  return Math.min(size.max, size.kind === "count" ? Math.floor(limit + 1e-12) : limit);
}

/** Match the drawing worker's tolerance for decimal arithmetic. Counts are exact. */
export function exceeds(schema: Version["schema"], sizes: Version["sizes"]) {
  return Object.entries(schema).find(([name, size]) => {
    if (!size.max_from) return false;
    const value = sizes[name]!;
    const max = maximum(size, sizes);
    return value - max > (size.kind === "count" ? 0 : 1e-12 * Math.max(1, Math.abs(value), Math.abs(max)));
  });
}

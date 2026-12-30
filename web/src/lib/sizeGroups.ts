import type { Size } from "../api/types";

type Entry = [string, Size];
const titles = ["Dimensions", "Appearance", "Structure"] as const;

// A program may have short English keys and labels in the maker's language, or the other way round.
// Prefer a specific description like "rib depth" over "depth". An arbitrary angle can be a functional dimension.
const structure = /\b(walls?|floor thickness|base thickness|clearance|tolerance|gaps?|fits?|holes?|slots?|threads?|teeth|supports?|reinforcements?|stiffeners?)\b/i;
const appearance = /\b(twist|spiral|rib depth|ripples?|flutes?|waves?|petals?|facets?|texture|pattern|decoration|ornament)\b/i;

function group([name, size]: Entry) {
  const words = `${name} / ${size.label}`.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]+/g, " ");
  if (structure.test(words)) return "Structure";
  if (appearance.test(words)) return "Appearance";
  return size.kind === "count" ? "Structure" : "Dimensions";
}

/** Keep the original order within each group. Short forms don't need headings. */
export function sizeGroups(sizes: Entry[]) {
  if (sizes.length < 3) return [];
  const entries: Record<(typeof titles)[number], Entry[]> = { Dimensions: [], Appearance: [], Structure: [] };
  for (const size of sizes) entries[group(size)].push(size);
  const groups = titles.filter((title) => entries[title].length).map((title) => ({ title, sizes: entries[title] }));
  return groups.length > 1 ? groups : [];
}

import type { Filament, Mesh } from "../api/types";
import { massOf, type Point } from "./mass";

/**
 * What a printed piece weighs. A print is not solid: it has a skin of a few lines, and inside a loose pattern that the slicer calls infill.
 * So both are guessed, and every answer is a range. The plastic is that of the filament that was chosen.
 */

/** What its maker says about it. Without that, as with something that is only a colour, it counts as plain PLA. */
export type Plastic = Partial<Pick<Filament, "hexes" | "material" | "density">>;

/**
 * In g per cm³, from data sheets, for filaments whose maker doesn't say it. The words are looked for in this order.
 * https://wiki.polymaker.com/polymaker-products/polymaker-filaments/technical-data-at-a-glance and, for TPU,
 * https://grobotronics.com/images/datasheets/eSUN_eTPU-95A-Filament_TDS_V4.0.pdf
 */
const PLASTICS = [["PETG", 1.27], ["ABS", 1.04], ["ASA", 1.07], ["TPU", 1.21], ["PLA", 1.24]] as const;
const PLA = 1.24;

export const densityOf = ({ material = "", density }: Plastic): number => density || (PLASTICS.find(([name]) => material.toUpperCase().includes(name))?.[1] ?? PLA);

/** What a design is printed in, and the parts of it that have their own. */
export type Printed = Plastic & { parts?: Record<string, Plastic> | undefined };

/** The densities of its parts, one after the other as words, so that nothing is reckoned anew while they stay the same. And " in PLA", if it is one for all. */
export function printedIn(parts: { name: string }[] | undefined, filament: Printed): { dense: string; called: string } {
  const each: Plastic[] = parts && parts.length > 1 ? parts.map(({ name }) => filament.parts?.[name] ?? filament) : [filament];
  const names = new Set(each.map(({ material }) => material || "PLA"));
  return { dense: each.map(densityOf).join(" "), called: names.size === 1 ? ` in ${[...names][0]}` : "" };
}

/** Guesses: the skin in mm, two lines of a nozzle of 0.4 mm or up to three, and how much of the inside is plastic. */
const [LEAST, USUAL, MOST] = [[0.8, 0.1], [0.9, 0.15], [1.3, 0.2]] as const;

export interface Weight {
  /** Our best guess, in grams. It lies between the other two. */
  grams: number;
  from: number;
  to: number;
  /** Where one could balance it on a finger. */
  centre: Point;
  /** See `Mass.spread`. */
  spread: readonly number[];
}

export function weigh(mesh: Mesh, density = PLA): Weight {
  const { volume, area, centre, skin, spread } = massOf(mesh);
  const grams = ([thick, filled]: readonly [number, number]) => {
    const outside = Math.min(volume, area * thick);
    return ((outside + (volume - outside) * filled) / 1000) * density;
  };
  const usual = grams(USUAL);
  // The filling is spread evenly through the inside. What the skin has on top of that lies at the surface.
  const [thick, filled] = USUAL;
  const extra = area * thick < volume ? ((1 - filled) * area * thick * density) / 1000 / usual : 0;
  return { grams: usual, from: grams(LEAST), to: grams(MOST), centre: centre.map((value, axis) => value + (skin[axis]! - value) * extra) as unknown as Point, spread };
}

/** Several that hold together as one. */
export function together(all: readonly Pick<Weight, "grams" | "centre" | "spread">[]): Pick<Weight, "grams" | "centre" | "spread"> {
  const grams = all.reduce((sum, one) => sum + one.grams, 0) || 1e-6;
  const centre = [0, 1, 2].map((axis) => all.reduce((sum, one) => sum + one.centre[axis]! * one.grams, 0) / grams) as unknown as Point;
  const spread = [0, 0, 0, 0, 0, 0];
  for (const one of all) {
    const away = one.centre.map((value, axis) => value - centre[axis]!);
    for (let i = 0, slot = 0; i < 3; i++) for (let j = i; j < 3; j++, slot++) spread[slot]! += (one.grams / grams) * (one.spread[slot]! + away[i]! * away[j]!);
  }
  return { grams, centre, spread };
}

/** 7.3 is 7, 73.4 is 73, 734 is 730: nobody should read more into a guess than it knows. */
export function roughly(value: number): number {
  if (value < 1) return Number(value.toFixed(1));
  const step = 10 ** Math.max(0, Math.floor(Math.log10(value)) - 1);
  return Math.round(value / step) * step;
}

/** "56 to 78 g" */
export const saysWeight = ({ from, to }: Pick<Weight, "from" | "to">): string => (roughly(from) === roughly(to) ? `${roughly(to)} g` : `${roughly(from)} to ${roughly(to)} g`);

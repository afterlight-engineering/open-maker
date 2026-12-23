import type { Filament } from "../api/types";

export const FINISHES: Record<Filament["finish"], string> = { "": "", matte: "matte", silk: "silk", glossy: "glossy", clear: "see-through", glitter: "glitter", marble: "marble", glow: "glows in the dark" };

/** "Bambu Lab · PLA Matte · Desert Tan" */
export const nameOf = (one: Pick<Filament, "maker" | "line" | "name">) => [one.maker, one.line, one.name].filter(Boolean).join(" · ");

const degrees = (from: number[]) => `${from.join("–")} °C`;

/** What its maker says about printing it. What the data doesn't have isn't there. */
export const valuesOf = (one: Filament) =>
  [FINISHES[one.finish], one.nozzle ? `nozzle ${degrees(one.nozzle)}` : "", one.bed ? `bed ${degrees(one.bed)}` : ""].filter(Boolean).join(", ") || "No temperatures in the data";

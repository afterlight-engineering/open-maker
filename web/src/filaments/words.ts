import type { Filament } from "../api/types";

/** "Bambu Lab · PLA Matte · Desert Tan" */
export const nameOf = (one: Pick<Filament, "maker" | "line" | "name">) => [one.maker, one.line, one.name].filter(Boolean).join(" · ");

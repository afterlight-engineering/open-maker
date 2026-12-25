import { ask } from "../api/client";

/** One of My lithophanes. `open_maker/lithophanes.py` is the other side of this. */
export interface Lithophane {
  id: string;
  name: string;
  made_at: string;
  /** The panel it was made for, as lithophane-geometry.v1 says it. */
  geometry: Record<string, string | number>;
  framing: Framing;
  /** Whether it fits the panel of this design. One made for another lamp is shown, and can't be chosen here. */
  fits: boolean;
  says: string;
}

/** How the photo sits in the panel's window. Empty: its middle. */
export type Framing = Record<string, number | boolean>;

/** The photo of a version, by the name of its size in PARAMS. */
export interface Whose {
  design: string;
  number: number;
  photo: string;
}

export const lithophanes = {
  of: (whose: Whose) => ask<{ lithophanes: Lithophane[] }>("/api/lithophanes", whose),
  /** A picture that was brought (`bring.file`), as a lithophane for this panel. */
  add: (whose: Whose, file: string) => ask<{ lithophane: Lithophane; lithophanes: Lithophane[] }>("/api/lithophanes/add", { ...whose, file }),
  remove: (whose: Whose, id: string) => ask<{ lithophanes: Lithophane[] }>("/api/lithophanes/remove", { ...whose, id }),
};

/** What it looks like lit. Its address changes when it does. */
export const litPicture = (one: Lithophane) => `/api/lithophanes/${one.id}.png?at=${encodeURIComponent(one.made_at + JSON.stringify(one.framing))}`;

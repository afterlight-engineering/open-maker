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

/** How the photo sits in the panel's window (`FRAMING` in lithophanes.py). */
export interface Framing {
  /** The middle of the frame on the photo, from its left and its top, 0 to 1. */
  x: number;
  y: number;
  /** 1 to 4. At 1 the frame is as large as it can be. */
  zoom: number;
  /** The frame takes all of the photo, and the sides are filled with its background. */
  fill: boolean;
  /** A near-white background becomes an even mid-grey. */
  grey: boolean;
  /** Levels: this dark becomes black, this light white. */
  low: number;
  high: number;
}

export const FIRST: Framing = { x: 0.5, y: 0.5, zoom: 1, fill: false, grey: false, low: 0, high: 1 };

/** What a framing looks like lit, before it is kept. */
export interface Look {
  /** A picture, as an address of its own. */
  lit: string;
  framing: Framing;
  /** Of the panel's window, width by height. */
  aspect: number;
  /** Where the frame lies on the photo, 0 to 1 of its width and height. */
  frame: { left: number; top: number; width: number; height: number };
}

/** Where the frame lies on a photo of this many pixels, in pixels, as lithophanes.py works it out. */
export function frameOf(width: number, height: number, aspect: number, framing: Framing) {
  const wide = (framing.fill ? Math.max : Math.min)(width, height * aspect) / framing.zoom;
  const high = wide / aspect;
  let middle = framing.x * width;
  let centre = framing.y * height;
  if (!framing.fill) {
    middle = Math.min(Math.max(middle, wide / 2), width - wide / 2);
    centre = Math.min(Math.max(centre, high / 2), height - high / 2);
  }
  return { left: middle - wide / 2, top: centre - high / 2, width: wide, height: high };
}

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
  look: (whose: Whose, id: string, framing: Framing) => ask<Look>("/api/lithophanes/look", { ...whose, id, framing }),
  /** Framed so from now on. `anew`: as another lithophane beside this one, which stays as it is for the versions that have it. */
  change: (whose: Whose, id: string, framing: Framing, anew: boolean) => ask<{ lithophane: Lithophane; lithophanes: Lithophane[] }>("/api/lithophanes/change", { ...whose, id, framing, anew }),
  remove: (whose: Whose, id: string) => ask<{ lithophanes: Lithophane[] }>("/api/lithophanes/remove", { ...whose, id }),
};

/** What it looks like lit. Its address changes when it does. */
export const litPicture = (one: Lithophane) => `/api/lithophanes/${one.id}.png?at=${encodeURIComponent(one.made_at + JSON.stringify(one.framing))}`;

/** The photo itself, to frame it. */
export const photoOf = (one: Lithophane) => `/api/lithophanes/${one.id}/photo`;

import { useEffect, useMemo } from "react";
import { DataTexture, Float32BufferAttribute, LinearFilter, SRGBColorSpace, Color, type BufferGeometry } from "three";
import type { Filament } from "../api/types";
import type { PartGeometry } from "../viewer/geometry";
import { lit } from "./lit";

/** What a design is shown in: a filament, or only a colour. `parts`: those that have their own, by name. */
export type Paint = Pick<Filament, "hexes" | "finish"> & { parts?: Record<string, Paint> | undefined };

/** How light falls on it. Plain is what every design had before. */
const SURFACES: Record<Filament["finish"], { roughness: number; metalness: number; opacity?: number; glows?: number }> = {
  "": { roughness: 0.7, metalness: 0 },
  matte: { roughness: 1, metalness: 0 },
  silk: { roughness: 0.3, metalness: 0.08 },
  glossy: { roughness: 0.4, metalness: 0.04 },
  clear: { roughness: 0.3, metalness: 0, opacity: 0.52 },
  glitter: { roughness: 0.45, metalness: 0.14 },
  marble: { roughness: 0.8, metalness: 0 },
  glow: { roughness: 0.8, metalness: 0, glows: 0.28 },
};
const STEPS = 64;

/** The material of the design in the large view. `key` changes when three.js has to build it anew. */
export function useMaterial(paint: Paint, { surface, box }: PartGeometry, dimmed: boolean) {
  const colours = paint.hexes.join(" ");
  const gradient = useMemo(() => {
    const hexes = colours.split(" ");
    if (hexes.length < 2) return null;
    stand(surface, box.min.z, box.max.z);
    return texture(hexes);
  }, [colours, surface, box]);
  useEffect(() => () => gradient?.dispose(), [gradient]);
  const { roughness, metalness, opacity = 1, glows = 0 } = SURFACES[paint.finish] ?? SURFACES[""];
  const seen = opacity * (dimmed ? 0.5 : 1);
  const colour = gradient ? "#ffffff" : lit(paint.hexes[0]!);
  return { key: gradient ? colours : "plain", color: colour, map: gradient, roughness, metalness, transparent: seen < 1, opacity: seen, emissive: glows && !gradient ? colour : "#000000", emissiveIntensity: glows };
}

/** Says for each corner how high it lies, from 0 at the bed to 1 at the top: there the texture has its colour. */
function stand(surface: BufferGeometry, low: number, high: number) {
  if (surface.getAttribute("uv")) return;
  const corners = surface.getAttribute("position");
  const at = new Float32Array(corners.count * 2);
  for (let one = 0; one < corners.count; one++) at.set([0.5, (corners.getZ(one) - low) / (high - low || 1)], one * 2);
  surface.setAttribute("uv", new Float32BufferAttribute(at, 2));
}

function texture(hexes: string[]): DataTexture {
  const colours = hexes.map((hex) => new Color().setStyle(lit(hex), SRGBColorSpace).convertLinearToSRGB());
  const pixels = new Uint8Array(STEPS * 4);
  for (let step = 0; step < STEPS; step++) {
    const place = (step / (STEPS - 1)) * (colours.length - 1);
    const from = Math.min(Math.floor(place), colours.length - 2);
    const mixed = colours[from]!.clone().lerp(colours[from + 1]!, place - from);
    pixels.set([mixed.r * 255, mixed.g * 255, mixed.b * 255, 255].map(Math.round), step * 4);
  }
  const made = new DataTexture(pixels, 1, STEPS);
  made.colorSpace = SRGBColorSpace;
  made.magFilter = made.minFilter = LinearFilter;
  made.needsUpdate = true;
  return made;
}

/** A round sample of it, for a CSS `background`. What is see-through shows squares behind it, silk has a light on it. */
export function sample({ hexes, finish }: Paint): string {
  const plain = hexes.length > 1 ? `linear-gradient(135deg, ${hexes.join(", ")})` : `linear-gradient(${hexes[0]}, ${hexes[0]})`;
  switch (finish) {
    case "silk":
    case "glossy":
      return `radial-gradient(circle at 32% 26%, rgb(255 255 255 / 0.8), transparent ${finish === "silk" ? 52 : 34}%), ${plain}`;
    case "clear": {
      const thin = hexes.length > 1 ? `linear-gradient(135deg, ${hexes.map((hex) => `${hex}a6`).join(", ")})` : `linear-gradient(${hexes[0]}a6, ${hexes[0]}a6)`;
      return `${thin}, repeating-conic-gradient(var(--soft) 0 25%, var(--paper) 0 50%) 50% / 9px 9px`;
    }
    case "glitter":
      return `radial-gradient(circle at 28% 34%, #fff 0 1.1px, transparent 1.6px), radial-gradient(circle at 62% 24%, #fff 0 0.8px, transparent 1.3px), radial-gradient(circle at 70% 62%, #fff 0 1.1px, transparent 1.6px), radial-gradient(circle at 40% 72%, #fff 0 0.8px, transparent 1.3px), ${plain}`;
    case "marble":
      return `radial-gradient(circle at 30% 38%, rgb(0 0 0 / 0.5) 0 0.9px, transparent 1.4px), radial-gradient(circle at 66% 30%, rgb(0 0 0 / 0.5) 0 0.7px, transparent 1.2px), radial-gradient(circle at 58% 70%, rgb(0 0 0 / 0.5) 0 1px, transparent 1.5px), ${plain}`;
    case "glow":
      return `radial-gradient(circle, rgb(255 255 255 / 0.75), transparent 72%), ${plain}`;
    default:
      return plain;
  }
}

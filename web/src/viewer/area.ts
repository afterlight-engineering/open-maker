import { Vector3 } from "three";
import type { Facing, Limits } from "../api/types";

export interface ScreenRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface AreaHit {
  /** Model coordinates (mm, Z up). */
  point: Vector3;
  /** Surface normal in model coordinates. */
  normal: Vector3;
}

export interface AreaSummary {
  min: [number, number, number];
  max: [number, number, number];
  facing: Facing;
}

const AXIS = /^([+-])([XYZ])$/;
const CLEAR_FACING = 0.75; // the averaged normal must lean this far toward one axis
const TENTH = (value: number) => Math.round(value * 10) / 10;
const CROP_PADDING_PX = 24;
const MAX_IMAGE_PX = 640;
const JPEG_QUALITY = 0.85;

/** The server's facings ("top" → "+Z") as unit vectors; "mixed" names no axis and is skipped. */
function facingAxes(facings: Limits["facings"]): Array<[Facing, Vector3]> {
  return Object.entries(facings).flatMap(([name, axis]) => {
    const match = AXIS.exec(axis ?? "");
    if (!match) return [];
    const vector = new Vector3();
    vector.setComponent("XYZ".indexOf(match[2]!), match[1] === "-" ? -1 : 1);
    return [[name as Facing, vector]];
  });
}

/** To which side it looks, or "mixed" when that isn't clear. */
export function facingOf(normal: Vector3 | null, facings: Limits["facings"]): Facing {
  if (!normal) return "mixed";
  return facingAxes(facings).reduce<[Facing, number]>((best, [name, axis]) => (normal.dot(axis) > best[1] ? [name, normal.dot(axis)] : best), ["mixed", CLEAR_FACING])[0];
}

/** The box and dominant facing of the visible surface the person selected; null when nothing was hit. */
export function summarise(hits: AreaHit[], facings: Limits["facings"]): AreaSummary | null {
  if (hits.length === 0) return null;
  const low = hits[0]!.point.clone();
  const high = low.clone();
  const normal = new Vector3();
  for (const hit of hits) {
    low.min(hit.point);
    high.max(hit.point);
    normal.add(hit.normal);
  }
  const facing = facingOf(normal.normalize(), facings);
  return { min: [TENTH(low.x), TENTH(low.y), TENTH(low.z)], max: [TENTH(high.x), TENTH(high.y), TENTH(high.z)], facing };
}

/** A grid of sample positions across the rectangle; a click samples a small patch around the point. */
export function samplePoints(rect: ScreenRect, step = 8, maxPerAxis = 32): Array<[number, number]> {
  const columns = Math.min(maxPerAxis, Math.max(3, Math.ceil(rect.width / step)));
  const rows = Math.min(maxPerAxis, Math.max(3, Math.ceil(rect.height / step)));
  const points: Array<[number, number]> = [];
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      points.push([rect.x + ((column + 0.5) / columns) * rect.width, rect.y + ((row + 0.5) / rows) * rect.height]);
    }
  }
  return points;
}

/** JPEG of the rendered view around the selection, at most 640 px on its long side. */
export function cropView(canvas: HTMLCanvasElement, rect: ScreenRect): string {
  const scale = canvas.width / Math.max(1, canvas.clientWidth);
  const x = Math.max(0, (rect.x - CROP_PADDING_PX) * scale);
  const y = Math.max(0, (rect.y - CROP_PADDING_PX) * scale);
  const width = Math.min(canvas.width - x, (rect.width + CROP_PADDING_PX * 2) * scale);
  const height = Math.min(canvas.height - y, (rect.height + CROP_PADDING_PX * 2) * scale);
  const fit = Math.min(1, MAX_IMAGE_PX / Math.max(width, height));
  const out = document.createElement("canvas");
  out.width = Math.max(1, Math.round(width * fit));
  out.height = Math.max(1, Math.round(height * fit));
  const pen = out.getContext("2d");
  if (pen) {
    pen.fillStyle = "#f0ecdf";
    pen.fillRect(0, 0, out.width, out.height);
    pen.drawImage(canvas, x, y, width, height, 0, 0, out.width, out.height);
  }
  return out.toDataURL("image/jpeg", JPEG_QUALITY);
}

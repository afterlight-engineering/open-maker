import { CanvasTexture, SRGBColorSpace } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

/** The print surface is the top of the sheet. A second plane here would fight it for depth. */
export function springSheet(width: number, thickness: number, depth: number) {
  const sheet = new RoundedBoxGeometry(width, thickness * 0.2, depth, 2, thickness * 0.08);
  sheet.translate(0, -thickness * 0.1, 0);
  const { start, count } = sheet.groups[2]!; // +Y face
  const end = start + count;
  sheet.clearGroups();
  sheet.addGroup(0, start, 0);
  sheet.addGroup(start, count, 1);
  sheet.addGroup(end, sheet.getAttribute("position").count - end, 0);
  return sheet;
}

/** Millimetres on the real build surface. Markings are inset, never deducted from the printable area. */
export function paintPlate(c: CanvasRenderingContext2D, width: number, depth: number) {
  const margin = Math.min(6, width / 18, depth / 18);
  const right = width - margin;
  const front = depth - margin;
  c.fillStyle = "#45494b";
  c.fillRect(0, 0, width, depth);
  const lines = (span: number, across: boolean) => {
    const count = Math.floor((span / 2 - margin) / 10);
    for (let i = -count; i <= count; i++) {
      const p = span / 2 + i * 10;
      c.strokeStyle = i % 5 ? "#ffffff36" : "#ffffff64";
      c.lineWidth = i % 5 ? 0.23 : 0.34;
      c.beginPath();
      c.moveTo(across ? margin : p, across ? p : margin);
      c.lineTo(across ? right : p, across ? p : front);
      c.stroke();
    }
  };
  lines(width, false);
  lines(depth, true);
  c.strokeStyle = "#ffffff80";
  c.lineWidth = 0.28;
  c.strokeRect(margin, margin, right - margin, front - margin);
  c.strokeStyle = "#faf9f3";
  c.lineWidth = margin * 0.15;
  for (const x of [margin, right]) for (const y of [margin, front]) {
    c.beginPath();
    c.moveTo(x + (x === margin ? 2 : -2) * margin, y);
    c.lineTo(x, y);
    c.lineTo(x, y + (y === margin ? 2 : -2) * margin);
    c.stroke();
  }
  c.fillStyle = "#faf9f3";
  c.font = `600 ${margin * 0.6}px sans-serif`;
  c.fillText("BUILD PLATE", margin, depth - margin * 0.29);
  c.textAlign = "right";
  c.fillText(`${width} × ${depth} mm`, right, depth - margin * 0.29);
  c.fillStyle = "#ffb85f";
  c.fillRect(width / 2 - margin, depth - margin * 0.65, margin * 2, margin * 0.23);
}

export function plateMap(width: number, depth: number) {
  const canvas = document.createElement("canvas");
  const scale = 1536 / Math.max(width, depth);
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(depth * scale));
  const context = canvas.getContext("2d")!;
  context.scale(canvas.width / width, canvas.height / depth);
  paintPlate(context, width, depth);
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  map.anisotropy = 8;
  return map;
}

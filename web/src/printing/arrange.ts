import type { PlateLayout, PlateOverview } from "./usePlates";

type Box = { index: number; w: number; d: number };
type Row = { boxes: Box[]; w: number; d: number };

// Preserve each object's plate and orientation. Lay deep parts out first, trying
// a compact group, then wider rows if that would run off the back of the bed.
function rowsOf(boxes: Box[], width: number, gap: number) {
  const rows: Row[] = [];
  for (const box of boxes) {
    const row = rows.find((one) => one.w + gap + box.w <= width);
    if (row) {
      row.boxes.push(box);
      row.w += gap + box.w;
    } else rows.push({ boxes: [box], w: box.w, d: box.d });
  }
  return rows;
}

/** Suggest positions only. The same server checks run on arranged and dragged parts. */
export function arrange({ size: [width, depth], placements, exclusions = [], spacing = 5 }: Pick<PlateOverview, "size" | "placements" | "exclusions" | "spacing">, margin: number) {
  const beds = new Map<number, Box[]>();
  const next: PlateLayout = [];
  const span = (side: number) => Math.ceil((side / 2 + margin) * 1000) / 500;
  for (const [index, part] of placements.entries()) {
    if (!part.size) return;
    const boxes = beds.get(part.plate) ?? [];
    boxes.push({ index, w: span(part.size[0]), d: span(part.size[1]) });
    beds.set(part.plate, boxes);
  }
  for (const [plate, boxes] of beds) {
    boxes.sort((a, b) => b.d - a.d || b.w - a.w);
    const compact = 1.45 * Math.sqrt(boxes.reduce((sum, box) => sum + (box.w + spacing) * (box.d + spacing), 0));
    let fitted = false;
    for (const limit of new Set([Math.min(width, compact), width])) {
      const rows = rowsOf(boxes, limit, spacing);
      const w = Math.max(...rows.map((row) => row.w));
      const d = rows.reduce((sum, row) => sum + row.d + spacing, -spacing);
      if (w > width || d > depth) continue;
      // Prefer the centre, then shift the group just clear of a reserved zone.
      const dx = (width - w) / 2, dy = (depth - d) / 2;
      const xs = [dx, ...exclusions.flatMap(([a,, b]) => [a - w, b])];
      const ys = [dy, ...exclusions.flatMap(([, a,, b]) => [a - d, b])];
      let best = Infinity, left = dx, front = dy;
      for (const x of xs) for (const y of ys) {
        if (x < 0 || y < 0 || x + w > width || y + d > depth) continue;
        const distance = Math.hypot(x - dx, y - dy);
        if (distance >= best || exclusions.some(([a,b,c,e]) => x < c && x + w > a && y < e && y + d > b)) continue;
        best = distance;
        left = x;
        front = y;
      }
      if (!Number.isFinite(best)) continue;
      for (const row of rows) {
        let x = left + (w - row.w) / 2;
        for (const box of row.boxes) {
          next[box.index] = { name: placements[box.index]!.name, plate,
            x: Math.round((x + box.w / 2) * 1000) / 1000, y: Math.round((front + row.d / 2) * 1000) / 1000 };
          x += box.w + spacing;
        }
        front += row.d + spacing;
      }
      fitted = true;
      break;
    }
    if (!fitted) return;
  }
  return next;
}

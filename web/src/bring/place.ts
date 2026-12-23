/** Where a list stands that belongs to a button: always whole in the window, and as high as there is room for. */

export interface Edges {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export interface Spot {
  left: number;
  top: number;
  maxHeight: number;
  /** The corner that it grows out of. */
  from: string;
}

const EDGE = 8; // to the window
const GAP = 8; // to the button
const LEAN = 6; // the first line of a second list stands beside the line that opened it
const between = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

/** Above or below: where it fits, and where neither is enough, on the side with more room. */
export function aboveOrBelow(at: Edges, size: { width: number; height: number }, window: { width: number; height: number }, rather: "above" | "below"): Spot {
  const room = { above: at.top - GAP - EDGE, below: window.height - at.bottom - GAP - EDGE };
  const other = rather === "above" ? "below" : "above";
  const side = size.height <= room[rather] ? rather : size.height <= room[other] || room[other] > room[rather] ? other : rather;
  const height = Math.min(size.height, room[side]);
  return { left: between(at.left, EDGE, Math.max(EDGE, window.width - size.width - EDGE)), top: side === "above" ? at.top - GAP - height : at.bottom + GAP, maxHeight: Math.max(0, room[side]), from: side === "above" ? "24px 100%" : "24px 0" };
}

/** The second list: to the right of the first one, or to its left. In a narrow window it stands over it. */
export function toTheSide(line: Edges, list: Edges, size: { width: number; height: number }, window: { width: number; height: number }): Spot {
  const right = list.right + LEAN;
  const left = list.left - LEAN - size.width;
  const maxHeight = window.height - 2 * EDGE;
  const height = Math.min(size.height, maxHeight);
  return {
    left: right + size.width + EDGE <= window.width ? right : left >= EDGE ? left : between(line.left + 24, EDGE, Math.max(EDGE, window.width - size.width - EDGE)),
    top: between(line.top - LEAN, EDGE, window.height - EDGE - height),
    maxHeight,
    from: "0 24px",
  };
}

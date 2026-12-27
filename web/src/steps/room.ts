import { size } from "../lib/sizes";
import type { Room } from "../viewer/View";

/** So much of the picture the design keeps beside the card. With less, the card lies on it. */
const ENOUGH = 240;

/** On a phone it lies below, over so much of the picture. The same number stands in small.css. */
const BELOW = 0.44;

/** What is left of the room when the card stands at its right. As wide as the card is in steps.css. */
export function roomForSteps(room: Room, width: number): Room {
  if (room.held === "below") {
    const bottom = Math.round(BELOW * window.innerHeight) + size("--tool") + 3 * size("--x8");
    return { ...room, bottom, sheet: bottom - room.bottom + (room.sheet ?? 0) };
  }
  const right = (room.right || size("--gap")) + size("--side") + size("--gap");
  return width - room.left - right < ENOUGH ? room : { ...room, right };
}

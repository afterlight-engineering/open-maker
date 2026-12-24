import { size } from "../lib/sizes";
import type { Room } from "../viewer/View";

/** So much of the picture the design keeps beside the card. With less, the card lies on it. */
const ENOUGH = 240;

/** What is left of the room when the card stands at its right. As wide as the card is in steps.css. */
export function roomForSteps(room: Room, width: number): Room {
  const right = (room.right || size("--gap")) + size("--side") + size("--gap");
  return width - room.left - right < ENOUGH ? room : { ...room, right };
}

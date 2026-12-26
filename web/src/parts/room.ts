import { size } from "../lib/sizes";
import type { Room } from "../viewer/View";

/** So much of the picture the design needs beside the card, on a laptop. With less, the card begins folded, and lies on it when it is opened. */
const ENOUGH = 620;

/** The card with more colours stands on the picture. From this width on the design moves aside for it. */
export const roomToPick = (picking: boolean, width: number) => (picking && width >= 1280 ? 360 : 0);

/** Where the card stands, and what is left of the room for the design beside it. As wide as the card is in parts.css. */
export function roomBeside(room: Room, width: number, shown: boolean): { room: Room; left: number; narrow: boolean; none: boolean } {
  const [card, gap] = [size("--side-least"), size("--x12")];
  const free = width - room.left - room.right;
  const narrow = free < ENOUGH || room.held !== undefined;
  const left = room.left || size("--gap"); // under "Adjust", when that is folded
  return { room: shown && !narrow ? { ...room, left: left + card + gap } : room, left, narrow, none: free < card + 2 * gap };
}

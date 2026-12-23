/** Whether a dark tick is seen better on it than a white one. */
export const pale = (hex: string) => [0.299, 0.587, 0.114].reduce((sum, share, at) => sum + share * parseInt(hex.slice(1 + 2 * at, 3 + 2 * at), 16), 0) > 150;

const BLACK = 44;

/**
 * From plain black no light comes back, and one would see no edge of the design. Black plastic is never that dark, so the
 * darkest colours are lifted a little here, and all others stay as they are.
 */
export function lit(hex: string): string {
  const channels = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));
  const lift = BLACK * (1 - Math.max(...channels) / 255) ** 2;
  return `#${channels.map((one) => Math.min(255, Math.round(one + lift)).toString(16).padStart(2, "0")).join("")}`;
}

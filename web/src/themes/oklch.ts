/** Colours as the eye sees them: how light (0 to 1), how strong (0 to about 0.3), and which hue (0 to 360). In OKLCH a step is a step, whatever the hue. */
export interface Lch {
  l: number;
  c: number;
  h: number;
}

const HEX = /^#[0-9a-f]{6}$/;
export const isHex = (given: unknown): given is string => typeof given === "string" && HEX.test(given.toLowerCase());

export const within = (value: number, least: number, most: number) => Math.min(Math.max(value, least), most);
const linear = (part: number) => (part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4);
const curved = (part: number) => (part <= 0.0031308 ? part * 12.92 : 1.055 * part ** (1 / 2.4) - 0.055);

export const partsOf = (hex: string) => [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16) / 255) as [number, number, number];
export const hexOf = (parts: readonly number[]) => `#${parts.map((part) => Math.round(within(part, 0, 1) * 255).toString(16).padStart(2, "0")).join("")}`;

export function toLab(hex: string) {
  const [r, g, b] = partsOf(hex).map(linear) as [number, number, number];
  const x = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const y = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const z = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const [a, blue] = [1.9779984951 * x - 2.428592205 * y + 0.4505937099 * z, 0.0259040371 * x + 0.7827717662 * y - 0.808675766 * z];
  return { l: 0.2104542553 * x + 0.793617785 * y - 0.0040720468 * z, a, b: blue };
}

export function toLch(hex: string): Lch {
  const { l, a, b } = toLab(hex);
  return { l, c: Math.hypot(a, b), h: ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360 };
}

function toLinear({ l, c, h }: Lch): number[] {
  const [a, b] = [c * Math.cos((h * Math.PI) / 180), c * Math.sin((h * Math.PI) / 180)];
  const [x, y, z] = [(l + 0.3963377774 * a + 0.2158037573 * b) ** 3, (l - 0.1055613458 * a - 0.0638541728 * b) ** 3, (l - 0.0894841775 * a - 1.291485548 * b) ** 3];
  return [4.0767416621 * x - 3.3077115913 * y + 0.2309699292 * z, -1.2684380046 * x + 2.6097574011 * y - 0.3413193965 * z, -0.0041960863 * x - 0.7034186147 * y + 1.707614701 * z];
}

/** A screen can't show every strength at every lightness. What it can't is made weaker, and keeps its lightness and its hue. */
export function toHex(colour: Lch): string {
  const l = within(colour.l, 0, 1);
  const shown = (c: number) => {
    const parts = toLinear({ l, c, h: colour.h });
    return parts.every((part) => part >= -0.0005 && part <= 1.0005) ? parts : null;
  };
  let [parts, least, most] = [shown(colour.c), 0, colour.c];
  for (let step = 0; !parts && step < 12; step += 1) {
    const middle = (least + most) / 2;
    if (shown(middle)) least = middle;
    else most = middle;
  }
  parts ??= toLinear({ l, c: least, h: colour.h });
  return hexOf(parts.map((part) => curved(Math.max(part, 0))));
}

const brightness = (hex: string) => {
  const [r, g, b] = partsOf(hex).map(linear) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const apart = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
/** From 1 (the same) to 21 (black on white), as the rules for reading on screens count it. */
export const contrast = (one: string, other: string) => apart(brightness(one), brightness(other));

/** The colour itself when it can be told from everything it stands on, or else the nearest one of its hue that can: lighter or darker, as `way` says. */
export function reach(colour: string, on: readonly string[], ratio: number, way: "lighter" | "darker"): string {
  const grounds = on.map(brightness);
  const does = (hex: string) => {
    const bright = brightness(hex);
    return grounds.every((ground) => apart(bright, ground) >= ratio);
  };
  if (does(colour)) return colour;
  const from = toLch(colour);
  let found = way === "lighter" ? "#ffffff" : "#000000";
  let [near, far] = [from.l, way === "lighter" ? 1 : 0];
  for (let step = 0; step < 10; step += 1) {
    const l = (near + far) / 2;
    const hex = toHex({ ...from, l });
    if (does(hex)) [found, far] = [hex, l];
    else near = l;
  }
  return found;
}

/** `over`, so and so much of it, on top of `under`. */
export const onTop = (over: string, much: number, under: string) => {
  const [a, b] = [partsOf(over), partsOf(under)];
  return hexOf(a.map((part, at) => part * much + b[at]! * (1 - much)));
};

/** With a see-through part, as CSS writes it. */
export const thin = (hex: string, much: number) => `rgb(${partsOf(hex).map((part) => Math.round(part * 255)).join(" ")} / ${much})`;

/** What a picker works with: strength from left to right, brightness from bottom to top, and a bar of hues. */
export interface Hsv {
  h: number;
  s: number;
  v: number;
}

export function toHsv(hex: string): Hsv {
  const [r, g, b] = partsOf(hex);
  const [most, least] = [Math.max(r, g, b), Math.min(r, g, b)];
  const far = most - least;
  const h = far === 0 ? 0 : most === r ? ((g - b) / far + 6) % 6 : most === g ? (b - r) / far + 2 : (r - g) / far + 4;
  return { h: h * 60, s: most === 0 ? 0 : far / most, v: most };
}

export function fromHsv({ h, s, v }: Hsv): string {
  return hexOf([5, 3, 1].map((n) => {
    const k = (n + h / 60) % 6;
    return v - v * s * Math.max(0, Math.min(k, 4 - k, 1));
  }));
}

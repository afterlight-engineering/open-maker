/** Read once for each kind of screen: asking the browser costs a little. */
const read = new Map<string, number>();
if (typeof window !== "undefined") window.addEventListener("resize", () => read.clear());

/** What no style sheet says, as in a test. */
const NONE = 240;

/** A size of `sizes.css`, in pixels, as it is on this screen: `size("--side")`. */
export function size(name: `--${string}`): number {
  const known = read.get(name);
  if (known !== undefined) return known;
  const says = parseFloat(getComputedStyle(document.documentElement).getPropertyValue(name));
  if (Number.isNaN(says)) return NONE;
  read.set(name, says);
  return says;
}

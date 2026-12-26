import { useCallback, useEffect, useState, useSyncExternalStore, type RefCallback } from "react";
import type { Room } from "../viewer/View";
import { size } from "./sizes";

/** A phone, or a tablet that is held upright. `small.css` and `sizes.css` say the same, and a test compares them. */
export const SMALL = "(max-width: 699px), (max-width: 1023px) and (pointer: coarse)";
/** A phone that is held sideways: there is no room below the design, only beside it. */
export const SIDEWAYS = "(orientation: landscape) and (max-height: 499px)";

/** Where the sheet with Adjust and the chat comes from. `null`: the window is large enough for both of them, and there is no sheet. */
export type Small = "below" | "beside" | null;

const listen = (tell: () => void) => {
  window.addEventListener("resize", tell);
  return () => window.removeEventListener("resize", tell);
};
const fits = (query: string) => window.matchMedia?.(query).matches === true;

/** A phone, however it is held, and no tablet. */
const PHONE = `(max-width: 699px), ${SIDEWAYS} and (pointer: coarse)`;
export const usePhone = () => useSyncExternalStore(listen, () => fits(PHONE));

export const useSmall = (): Small => useSyncExternalStore(listen, () => (!fits(SMALL) ? null : fits(SIDEWAYS) ? "beside" : "below"));

/** Less than this is no keyboard, but a bar of the browser that comes or goes. */
const A_KEYBOARD = 120;

/** So much of the window is under the keyboard of a phone. The window ends above it, for a browser only lays it over the page (`--keys` and `--pan` in small.css). */
export function useKeyboard(small: Small): number {
  const [keys, setKeys] = useState(0);
  useEffect(() => {
    const seen = window.visualViewport;
    if (!small || !seen) return;
    const { style, clientHeight } = document.documentElement;
    const put = (high: number, pan: number) => {
      setKeys(high);
      style.setProperty("--keys", `${high}px`);
      style.setProperty("--pan", `${pan}px`);
    };
    const look = () => {
      const covered = Math.round((document.documentElement.clientHeight || clientHeight) - seen.height);
      const open = covered > A_KEYBOARD && seen.scale < 1.01; // whoever looks closer with two fingers sees less of it, too
      put(open ? covered : 0, open ? Math.round(seen.offsetTop) : 0);
    };
    look();
    seen.addEventListener("resize", look);
    seen.addEventListener("scroll", look);
    return () => {
      seen.removeEventListener("resize", look);
      seen.removeEventListener("scroll", look);
      put(0, 0);
    };
  }, [small]);
  return keys;
}

/** How high something is: measured before anybody sees it, and again whenever it changes. The second one is its `ref`. */
export function useTall(): [number, RefCallback<HTMLElement>] {
  const [tall, setTall] = useState(0);
  const ref = useCallback((it: HTMLElement | null) => {
    if (!it) return;
    const look = () => setTall(it.offsetHeight);
    look();
    const sizes = new ResizeObserver(look);
    sizes.observe(it);
    return () => {
      sizes.disconnect();
      setTall(0);
    };
  }, []);
  return [tall, ref];
}

/** The sheet begins with a little less than half of the room under the bar. */
export const HALF = 0.46;
/** The box of the chat, and one line above it. */
const LEAST = 220;
/** Drawn lower than this, it is put away. */
const AWAY = 150;

const under = (keys: number) => window.innerHeight - keys - size("--bar");
/** `all`: everything under the bar, for a question of the AI. */
export const highOf = (share: number, keys: number, all = false) => (all ? under(keys) : Math.min(under(keys), Math.max(LEAST, Math.round(share * under(keys)))));
/** The design keeps a quarter in any case. */
export const MOST = 0.75;
/** What somebody made of it with a finger: a share of the window, so that it fits when the phone is turned. `null`: away with it. */
export const shareOf = (high: number, keys: number) => (high < AWAY ? null : Math.min(MOST, high / under(keys)));

/** What the sheet leaves to the design, or what stays below while it is away. `high`: how high the open sheet is. `tall`: the same for what stays, as it was measured. */
export function roomInSmall(small: Exclude<Small, null>, open: boolean, high: number, keys: number, tall = 0): Room {
  const [tool, air] = [size("--tool"), size("--x8")];
  const tools = tool + 3 * air;
  const all = { left: 0, right: 0, top: size("--bar") + air, held: small };
  if (small === "beside") return { ...all, right: open ? asideOf(window.innerWidth) + size("--gap") : 0, bottom: open ? air : tools };
  const bottom = open ? high + keys + air : tall + tools;
  return { ...all, bottom, sheet: bottom - tools }; // so with each other height the design is as large as it fits
}

/** As wide as it is in small.css. */
const asideOf = (width: number) => Math.min(size("--chat"), 0.48 * width);

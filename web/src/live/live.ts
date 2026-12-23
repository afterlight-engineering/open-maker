import { useEffect, useRef, useSyncExternalStore } from "react";
import { api } from "../api/client";
import type { Version } from "../api/types";
import { follow, same, slopesFrom, type Drawn, type Slopes, type Stand } from "./follow";

/**
 * The design moves while a hand is on a slider. The first answer is a guess, on the screen with the next picture: what is there is
 * stretched. Meanwhile the real shape is drawn, for the last size and no other, and takes the place of the guess.
 * A version is made only when the hand lets go.
 */
interface Moving {
  /** The version that the hand began with, and the last one that came of it. */
  from: Version;
  last: Version;
  wanted: Record<string, number>;
  /** The newest first. */
  drawn: Drawn[];
  /** Sizes that can't be drawn. */
  refused: Record<string, number>[];
  /** The hand is still on it. */
  held: boolean;
}

type Asked = { sizes: Record<string, number>; since: number; stop: AbortController };

const KEEP = 8;
/** Whoever has waited for so long may ask for a newer size on top. Then the older one is given up, if it isn't nearly done. */
const SLOW = 1000;
/** But not with each step of the hand. */
const PAUSE = 250;

let moving: Moving | null = null;
let turn = 0; // goes up with each change, so that everybody looks again
let asked: Asked[] = [];
let again = 0;
/** The version whose sliders a hand is near, and what was drawn of it to see how it moves. */
let near: { version: Version; name: string | null; here: boolean; drawn: Drawn[]; tried: Set<string> } | null = null;
/** What each size of this code does to the design. It holds for every version of the same code. */
let learned: { code: string; slopes: Slopes } = { code: "", slopes: {} };
const hearing = new Set<() => void>();

function changed() {
  turn += 1;
  for (const tell of hearing) tell();
}

const listen = (tell: () => void) => {
  hearing.add(tell);
  return () => void hearing.delete(tell);
};
const belongs = (version: Version | null): version is Version => Boolean(moving && version && moving.from.design === version.design && [moving.from.number, moving.last.number].includes(version.number));
const all = () => ({ ...moving!.from.sizes, ...moving!.wanted });

function learn(code: string, slopes: Slopes) {
  learned = { code, slopes: { ...(learned.code === code ? learned.slopes : {}), ...slopes } };
}

/**
 * A hand is near the slider of this size, and may take it. So it is drawn a little larger already: that opens the box, and shows how
 * the design moves with it. After that come the other sizes, for as long as the hand stays.
 */
export function comeNear(version: Version, name: string) {
  if (!version.ours) return;
  const alone = !near?.here;
  near = near?.version === version ? { ...near, name, here: true } : { version, name, here: true, drawn: [], tried: new Set() };
  if (alone) void study();
}

export const goAway = () => void (near && (near.here = false));

async function study() {
  while (near?.here && !moving) {
    const { version, name, tried, drawn } = near;
    const next = [name, ...Object.keys(version.schema)].find((one) => one && !tried.has(one) && !(learned.code === version.code && learned.slopes[one]));
    if (!next) return;
    tried.add(next);
    const { min, max, step } = version.schema[next]!;
    const [now, by] = [version.sizes[next]!, Math.max(1, Math.round((max - min) / 10 / step)) * step];
    const sizes = { ...version.sizes, [next]: Number((now + by <= max ? now + by : now - by).toFixed(4)) };
    if (sizes[next]! < min) continue;
    const { mesh, size_mm } = await api.moving(version.design, version.number, sizes, new AbortController().signal).catch(() => ({ mesh: null, size_mm: [] }));
    if (!mesh || !size_mm) continue;
    const one = { sizes, mesh, size_mm, rough: true };
    learn(version.code, slopesFrom(one, [version]));
    drawn.push(one);
    helps(version, one);
  }
}

/** A drawing that came while the hand was already moving on. */
function helps(version: Version, one: Drawn) {
  if (!moving || moving.from !== version) return;
  moving = { ...moving, drawn: [...moving.drawn, one] };
  changed();
}

/** The hand is at this size now. */
export function move(version: Version, name: string, value: number) {
  if (!version.ours) return;
  if (!belongs(version) || version.number !== moving!.last.number) {
    forget(false);
    moving = { from: version, last: version, wanted: {}, drawn: [version, ...(near?.version === version ? near.drawn : [])], refused: [], held: true };
  }
  moving = { ...moving!, held: true, wanted: { ...moving!.wanted, [name]: value } };
  changed();
  ask();
}

/** Back to the version itself. */
export function forget(tell = true) {
  if (!moving) return;
  moving = null;
  window.clearTimeout(again);
  for (const one of asked) one.stop.abort();
  asked = [];
  if (tell) changed();
}

function ask() {
  window.clearTimeout(again);
  if (!moving) return;
  const sizes = all();
  if ([...moving.drawn, ...asked].some((one) => same(sizes, one.sizes)) || moving.refused.some((one) => same(sizes, one))) return;
  const [first, second] = asked;
  const now = performance.now();
  const wait = Math.max(first ? first.since + SLOW - now : 0, second ? second.since + PAUSE - now : 0);
  if (wait > 0) {
    again = window.setTimeout(ask, wait);
    return;
  }
  second?.stop.abort(); // it was only waiting for its turn
  void send(moving, sizes);
}

async function send(mine: Moving, sizes: Record<string, number>) {
  const one: Asked = { sizes, since: performance.now(), stop: new AbortController() };
  asked = [...asked.slice(0, 1), one];
  try {
    const { mesh, size_mm } = await api.moving(mine.from.design, mine.from.number, sizes, one.stop.signal);
    if (moving?.from === mine.from && mesh && size_mm) {
      const one = { sizes, mesh, size_mm, rough: true };
      learn(mine.from.code, slopesFrom(one, moving.drawn));
      moving = { ...moving, drawn: [one, ...moving.drawn].slice(0, KEEP) };
      changed();
    }
  } catch {
    // The version that comes of it says what is wrong. Here the guess stays.
    if (moving?.from === mine.from && !one.stop.signal.aborted) moving = { ...moving, refused: [...moving.refused, sizes] };
  }
  asked = asked.filter((other) => other !== one);
  ask();
}

/** The versions that came of a slider here. Whatever else changes a size, somebody else did. */
const byHand = new Set<string>();
const nameOf = (version: Pick<Version, "design" | "number">) => `${version.design}/${version.number}`;
export const madeByHand = (version: Version) => byHand.has(nameOf(version));

type Make = (sizes: Record<string, number>, from: number) => Promise<Version | null>;
let making = false;

/** The hand let go, and one version comes of it. Whoever moves on in the meantime gets the next one after that. */
async function letGo(make: Make) {
  if (!moving) return;
  moving = { ...moving, held: false };
  if (making) return;
  making = true;
  while (moving && !moving.held && !same(all(), moving.last.sizes)) {
    const { from, last, wanted }: Moving = moving;
    const version = await make(wanted, last.number);
    if (version) byHand.add(nameOf(version));
    if (moving?.from !== from) break;
    if (!version) {
      forget();
      break;
    }
    moving = { ...moving, last: version, drawn: [version, ...moving.drawn].slice(0, KEEP) };
    changed();
  }
  making = false;
}

export interface Shown {
  sizes: Record<string, number>;
  size_mm: readonly number[];
  stand: Stand;
}

/** What is on the screen for this version while somebody moves a slider, and `null` when nobody does. */
export function useMoving(version: Version | null): Shown | null {
  useSyncExternalStore(listen, () => turn);
  useEffect(() => {
    if (!moving || making) return;
    if (!belongs(version)) forget();
    else if (!moving.held && version.number === moving.last.number) moving = null; // the version itself is there now
  });
  if (!belongs(version) || same(all(), version.sizes)) return null;
  const stand = follow(moving!.drawn, moving!.from.schema, all(), learned.code === version.code ? learned.slopes : {});
  return { sizes: all(), size_mm: stand.size_mm, stand };
}

/** The sizes of a design in somebody's hand. */
export function useSizes(version: Version, make: Make) {
  const shown = useMoving(version);
  const now = useRef(make);
  useEffect(() => {
    now.current = make;
  });
  const coming = useRef(0);
  useEffect(() => {
    if (!version.ours || learned.code === version.code) return;
    learn(version.code, {});
    api.moves(version.design, version.number).then(({ slopes }) => { if (learned.code === version.code) learn(version.code, slopes); }, () => undefined); // without it, that is found out as soon as a hand comes near
    // eslint-disable-next-line react-hooks/exhaustive-deps -- a new version of the same code moves in the same way
  }, [version.code]);
  useEffect(() => () => { window.clearTimeout(coming.current); goAway(); }, []);
  return {
    sizes: shown?.sizes ?? version.sizes,
    size_mm: shown?.size_mm ?? version.size_mm,
    /** For the place of one size. Whoever only crosses it is not meant. */
    near: (name: string) => ({
      onPointerEnter: () => {
        window.clearTimeout(coming.current);
        coming.current = window.setTimeout(() => comeNear(version, name), 150);
      },
      onPointerLeave: () => window.clearTimeout(coming.current),
      onFocus: () => comeNear(version, name),
    }),
    move: (name: string, value: number) => move(version, name, value),
    done: (name: string, value: number) => {
      move(version, name, value);
      return letGo((sizes, from) => now.current(sizes, from));
    },
  };
}

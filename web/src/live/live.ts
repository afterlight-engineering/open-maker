import { useEffect, useLayoutEffect, useMemo, useRef, useSyncExternalStore } from "react";
import { api, Trouble } from "../api/client";
import type { BuiltRevision, Change, SizeValue, Version } from "../api/types";
import { follow, same, slopesFrom, type Drawn, type Sizes, type Slopes, type Stand } from "./follow";
import { AS_SAVED, here, isNothing, NO_STEPS, sameChange, since, step, without, type Steps } from "./steps";

/**
 * The design moves while a hand is on a slider. The first answer is a guess, on the screen with the next picture: what is there is
 * stretched. Meanwhile the real shape is drawn, for the last size and no other, and takes the place of the guess. When the hand lets
 * go, it is drawn once more, as finely as a version.
 *
 * No version comes of it until somebody saves. Until then each step is written down beside the version that it belongs to, so nothing
 * is lost when the page goes, and Undo and Redo walk along the steps.
 */
interface Moving {
  /** The version that is on the screen. */
  from: Version;
  /** What was changed of it, also in the middle of a movement. */
  now: Change;
  /** The newest first. */
  drawn: Drawn[];
  /** Sizes that can't be drawn. */
  refused: Sizes[];
  /** The hand is still on it. */
  held: boolean;
}

type Asked = { sizes: Sizes; fine: boolean; since: number; stop: AbortController };

const KEEP = 8;
/** Whoever has waited for so long may ask for a newer size on top. Then the older one is given up, if it isn't nearly done. */
const SLOW = 1000;
/** But not with each step of the hand. */
const PAUSE = 250;

let moving: Moving | null = null;
let turn = 0; // goes up with each change, so that everybody looks again
let asked: Asked[] = [];
let again = 0;
/** The steps of each version that somebody changed, by its name. */
const kept = new Map<string, Steps>();
let writing: Promise<void> = Promise.resolve();
let troubled: (error: unknown) => void = () => undefined;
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
const nameOf = (version: Pick<Version, "design" | "number">) => `${version.design}/${version.number}`;
const belongs = (version: Version | null): version is Version => Boolean(moving && version && nameOf(moving.from) === nameOf(version));
const stepsOf = (version: Version) => kept.get(nameOf(version)) ?? NO_STEPS;
const all = () => ({ ...moving!.from.sizes, ...moving!.now.sizes });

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
    const next = [name, ...Object.keys(version.schema)].find((one) => one && !version.schema[one]?.choices && !version.schema[one]?.text && !tried.has(one) && !(learned.code === version.code && learned.slopes[one]));
    if (!next) return;
    tried.add(next);
    const { min, max, step } = version.schema[next]!;
    const now = version.sizes[next];
    if (typeof now !== "number") continue;
    const by = Math.max(1, Math.round((max - min) / 10 / step)) * step;
    const sizes = { ...version.sizes, [next]: Number((now + by <= max ? now + by : now - by).toFixed(4)) };
    if (Number(sizes[next]) < min) continue;
    const { mesh, size_mm } = await api.moving(version.design, version.number, sizes, false, new AbortController().signal).catch(() => ({ mesh: null, size_mm: [] }));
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

/** From here on it is about this version, as it was left. */
function begin(version: Version) {
  if (belongs(version)) return;
  drop();
  moving = { from: version, now: here(stepsOf(version)), drawn: [version, ...(near?.version === version ? near.drawn : [])], refused: [], held: false };
}

function drop() {
  moving = null;
  window.clearTimeout(again);
  for (const one of asked) one.stop.abort();
  asked = [];
}

/** The hand is here now: at a size, or at a joint. */
function set(version: Version, more: Partial<Change>) {
  begin(version);
  const { now } = moving!;
  moving = { ...moving!, held: true, now: since(version, { sizes: { ...now.sizes, ...more.sizes }, bent: { ...now.bent, ...more.bent } }) };
  changed();
  ask();
}

/** A choice was pressed. No hand stays on it, so it is one step at once, drawn finely, and there is no rough guess in between. */
function pick(version: Version, sizes: Sizes) {
  begin(version);
  moving = { ...moving!, held: true, now: since(version, { sizes: { ...moving!.now.sizes, ...sizes }, bent: moving!.now.bent }) };
  letGo();
}

/** The hand let go: that is one step. */
export function letGo() {
  if (!moving?.held) return;
  moving = { ...moving, held: false };
  take(step(stepsOf(moving.from), moving.now));
}

/** Now one stands here in the steps. It is written down at once, one after the other, so that the last one is the one that stays. */
function take(steps: Steps) {
  const { from } = moving!;
  const before = here(stepsOf(from));
  kept.set(nameOf(from), steps);
  moving = { ...moving!, held: false, now: here(steps) };
  const { now } = moving;
  if (from.ours && !sameChange(before, now)) writing = writing.then(() => api.unsaved(from.design, from.number, now)).then(() => undefined, (error: unknown) => troubled(error));
  changed();
  ask();
}

function ask() {
  window.clearTimeout(again);
  if (!moving) return;
  const [sizes, fine] = [all(), !moving.held];
  const does = (one: { sizes: Sizes }, finely: boolean) => same(sizes, one.sizes) && (finely || !fine);
  if (moving.drawn.some((one) => does(one, !one.rough)) || asked.some((one) => does(one, one.fine)) || moving.refused.some((one) => same(sizes, one))) return;
  const [first, second] = asked;
  const now = performance.now();
  const wait = Math.max(first && !fine ? first.since + SLOW - now : 0, second ? second.since + PAUSE - now : 0);
  if (wait > 0) {
    again = window.setTimeout(ask, wait);
    return;
  }
  second?.stop.abort(); // it was only waiting for its turn
  void send(moving.from, sizes, fine);
}

async function send(from: Version, sizes: Sizes, fine: boolean) {
  const one: Asked = { sizes, fine, since: performance.now(), stop: new AbortController() };
  asked = [...asked.slice(0, 1), one];
  let given = true;
  try {
    const { mesh, size_mm } = await api.moving(from.design, from.number, sizes, fine, one.stop.signal);
    given = Boolean(mesh && size_mm);
    if (moving?.from === from && mesh && size_mm) {
      const real = { sizes, mesh, size_mm, rough: !fine };
      learn(from.code, slopesFrom(real, moving.drawn));
      moving = { ...moving, drawn: [real, ...moving.drawn].slice(0, KEEP) };
      changed();
    }
  } catch (error) {
    if (moving?.from === from && !one.stop.signal.aborted) {
      moving = { ...moving, refused: [...moving.refused, sizes] };
      if (fine && !moving.held && same(all(), sizes) && !(error instanceof Trouble && error.silent)) {
        take(without(stepsOf(from))); // back to the last sizes that could be drawn, and somebody is told
        troubled(error);
      }
    }
  }
  asked = asked.filter((other) => other !== one);
  if (given) ask();
  else again = window.setTimeout(ask, PAUSE); // somebody else wanted a newer one: not again without a breath
}

/** Who is told when something can't be drawn or written down. */
export const onTrouble = (tell: typeof troubled) => void (troubled = tell);

/** A version comes onto the screen, with what the server knows that was changed on it. The steps that led there are known here only. */
export function bring(version: Version, unsaved: Change | undefined) {
  const now = unsaved ? since(version, unsaved) : AS_SAVED;
  if (!sameChange(here(stepsOf(version)), now)) kept.set(nameOf(version), step(NO_STEPS, now));
}

/** All that was changed is written down. Whoever asks the server for a design waits for that. */
export const written = () => writing;

/** What would be saved now, or `null` when nothing was changed. */
export function toSave(version: Version): Change | null {
  if (belongs(version)) letGo();
  const now = here(stepsOf(version));
  return version.ours && !isNothing(now) ? now : null;
}

/** The versions that came of a hand here. Whatever else changes a size, somebody else did. */
const byHand = new Set<string>();
export const madeByHand = (version: Version) => byHand.has(nameOf(version));

/** It is a version of its own now, and the one before is as it was. */
export function saved(before: Version, made: Version) {
  byHand.add(nameOf(made));
  kept.delete(nameOf(before));
}

/** As if nobody had touched anything. For tests. */
export function forget() {
  drop();
  kept.clear();
  changed();
}

window.addEventListener("pagehide", letGo);

/** What one can do with everything that was changed on this version. */
export interface Changes {
  unsaved: boolean;
  undo?: (() => void) | undefined;
  redo?: (() => void) | undefined;
  reset: () => void;
}

export function useChanges(version: Version | null): Changes {
  useSyncExternalStore(listen, () => turn);
  if (!version?.ours) return { unsaved: false, reset: () => undefined };
  const steps = stepsOf(version);
  const go = (to: Steps) => () => {
    begin(version);
    take(to);
  };
  return {
    unsaved: !isNothing(belongs(version) ? moving!.now : here(steps)),
    undo: steps.at > 0 ? go({ ...steps, at: steps.at - 1 }) : undefined,
    redo: steps.at < steps.all.length - 1 ? go({ ...steps, at: steps.at + 1 }) : undefined,
    reset: go(step(steps, AS_SAVED)), // a step like any other, so it can be undone, too
  };
}

export interface Shown {
  sizes: Sizes;
  size_mm: readonly number[];
  stand: Stand;
}

/** What is on the screen for this version while its sizes are others, and `null` when they are its own. */
export function useMoving(version: Version | null): Shown | null {
  useSyncExternalStore(listen, () => turn);
  useLayoutEffect(() => {
    if (belongs(version)) return;
    if (moving) drop();
    if (!version || isNothing(here(stepsOf(version)))) return;
    begin(version); // it was left with something unsaved
    changed();
    ask();
  });
  if (!belongs(version) || same(all(), version.sizes)) return null;
  const stand = follow(moving!.drawn, moving!.from.schema, all(), learned.code === version.code ? learned.slopes : {});
  return { sizes: all(), size_mm: stand.size_mm, stand };
}

/** The sizes of the last drawing of this version as fine as a version: what its server keeps, so pictures of it come without drawing again. */
export function useFinely(version: Version): Sizes {
  useSyncExternalStore(listen, () => turn);
  const fine = belongs(version) ? moving!.drawn.filter((one) => !one.rough) : [];
  return (fine.find((one) => same(one.sizes, all())) ?? fine[0])?.sizes ?? version.sizes; // the sizes on the screen, or the last ones until they are drawn
}

/** The version with the sizes that are on the screen, for whoever points at a spot on it. `null` until it is drawn as finely as a version. */
export function useSeen(built: BuiltRevision | null): BuiltRevision | null {
  const shown = useMoving(built?.of ?? null);
  const others = shown !== null;
  const real = shown && moving?.drawn.find((one) => !one.rough && same(shown.sizes, one.sizes));
  return useMemo(() => (!built || !others ? built : real ? { ...built, mesh: real.mesh, revision: `${built.revision} ${JSON.stringify(real.sizes)}` } : null), [built, others, real]);
}

/** How the joints stand that somebody bent, by the names of their parts. */
export function useBent(version: Version | null) {
  useSyncExternalStore(listen, () => turn);
  return {
    bent: version ? (belongs(version) ? moving!.now : here(stepsOf(version))).bent : AS_SAVED.bent,
    bend: (name: string, degrees: number) => version && set(version, { bent: { [name]: degrees } }),
  };
}

/** The sizes of a design in somebody's hand. */
export function useSizes(version: Version) {
  const shown = useMoving(version);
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
    move: (name: string, value: number) => version.ours && set(version, { sizes: { [name]: value } }),
    /** A choice was pressed, or words were written: one step, drawn at once. */
    choose: (name: string, value: SizeValue) => version.ours && pick(version, { [name]: value }),
    /** Several at once, as one step: a lithophane, and the size it was made at. */
    chooseAll: (sizes: Record<string, SizeValue>) => version.ours && pick(version, sizes),
    done: (name: string, value: number) => {
      if (version.ours) set(version, { sizes: { [name]: value } });
      letGo();
    },
  };
}

import { useEffect, useLayoutEffect, useMemo, useRef, useSyncExternalStore } from "react";
import { api, Trouble } from "../api/client";
import type { BuiltRevision, Change, Version } from "../api/types";
import { atPercent, percentOf } from "../byhand/edits";
import { isHosted } from "../lib/hosted";
import { retained } from "./cache";
import { prefixSource } from "./count";
import { drawnAt, follow, percentIn, same, slopesFrom, type Drawn, type Slopes, type Stand } from "./follow";
import { exceeds } from "./limits";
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
  /** Extra drawings for this version. The saved mesh already lives on `from`. */
  drawn: Drawn[];
  /** What can't be drawn. */
  refused: (Wanted & { fine: boolean })[];
  /** The hand is still on it. */
  held: boolean;
}

/** The numbers of the sliders, and how large all of it is. */
type Wanted = { sizes: Record<string, number>; percent: number };
type Asked = Wanted & { fine: boolean; since: number; stop: AbortController };

/** Whoever has waited for so long may ask for a newer size on top. Then the older one is given up, if it isn't nearly done. */
const SLOW = 1000;
/** But not with each step of the hand. */
const PAUSE = 250;
// On dense shapes a speculative rebuild can occupy the worker for seconds after release.
export const dense = (version: Version) => version.mesh.indices.length >= 300_000;
const STILL = 400;
/** On a server each question goes through the internet. So while the hand is on a slider there is this much between two. */
const APART = 400;

let moving: Moving | null = null;
let turn = 0; // goes up with each change, so that everybody looks again
let asked: Asked[] = [];
let again = 0;
let quietAt = 0;
let pauseFrame: number | null = null;
let last = -APART; // when a rough one was asked for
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
const belongs = (version: Version | null): version is Version => Boolean(moving && version && (moving.from === version || (
  nameOf(moving.from) === nameOf(version) && moving.from.code === version.code && moving.from.made_at === version.made_at &&
  equal(its(moving.from), its(version)) && same(version.sizes, moving.from.sizes)
)));
const stepsOf = (version: Version) => kept.get(nameOf(version)) ?? NO_STEPS;
const all = (): Wanted => ({ sizes: { ...moving!.from.sizes, ...moving!.now.sizes }, percent: percentOf(moving!.now.edits ?? moving!.from.edits) });
const its = (version: Version): Wanted => ({ sizes: version.sizes, percent: percentOf(version.edits) });
const equal = (a: Wanted, b: Wanted) => a.percent === b.percent && same(a.sizes, b.sizes);
const asDrawn = (version: Version): Drawn => drawnAt(percentOf(version.edits), { sizes: version.sizes, mesh: version.mesh, size_mm: version.size_mm });
const exact = (one: Drawn, wanted: Wanted) => !one.rough && equal(wanted, { sizes: one.sizes, percent: percentIn(one) });

function learn(code: string, slopes: Slopes) {
  learned = { code, slopes: { ...(learned.code === code ? learned.slopes : {}), ...slopes } };
}

/**
 * A hand is near the slider of this size, and may take it. So it is drawn a little larger already: that opens the box, and shows how
 * the design moves with it. After that come the other sizes, for as long as the hand stays.
 */
export function comeNear(version: Version, name: string) {
  if (!version.ours || dense(version)) return;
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
    if (sizes[next]! < min || exceeds(version.schema, sizes)) continue;
    const { mesh, size_mm } = await api.moving(version.design, version.number, sizes, false, new AbortController().signal).catch(() => ({ mesh: null, size_mm: [] }));
    if (!mesh || !size_mm || near?.version !== version) continue;
    const one = drawnAt(percentOf(version.edits), { sizes, mesh, size_mm, rough: true });
    learn(version.code, slopesFrom(one, [asDrawn(version)]));
    if (!moving) drawn.splice(0, drawn.length, ...retained([one, ...drawn]));
    helps(version, one);
  }
}

/** A drawing that came while the hand was already moving on. */
function helps(version: Version, one: Drawn) {
  if (!moving || moving.from !== version) return;
  moving = { ...moving, drawn: retained([...moving.drawn, one]) };
  changed();
}

/** From here on it is about this version, as it was left. */
function begin(version: Version) {
  if (belongs(version)) return;
  drop();
  const known = near?.version === version ? near.drawn.splice(0) : [];
  moving = { from: version, now: here(stepsOf(version)), drawn: known, refused: [], held: false };
}

function stopPause() {
  if (pauseFrame !== null) window.cancelAnimationFrame(pauseFrame);
  pauseFrame = null;
}

function drop() {
  stopPause();
  moving = null;
  quietAt = 0;
  window.clearTimeout(again);
  for (const one of asked) one.stop.abort();
  asked = [];
}

/** The hand is here now: at a size, at a joint, or at how large all of it is. */
function set(version: Version, more: Partial<Change>) {
  begin(version);
  // Don't retry a rejected request in a loop. A new gesture may explicitly try it again.
  if (!moving!.held) moving = { ...moving!, refused: [] };
  const { now } = moving!;
  moving = { ...moving!, held: true, now: since(version, { sizes: { ...now.sizes, ...more.sizes }, bent: { ...now.bent, ...more.bent }, edits: more.edits ?? now.edits }) };
  changed();
  // When two matching assemblies bracket this size, the viewer can
  // interpolate between them. A pause or release still asks for a real draw.
  if (dense(version) || (version.mesh.parts?.length && betweenDrawings(shownFor(version).stand))) {
    // A stalled frame can hold up the next slider input for longer than the
    // whole pause. Let any one frame count for at most a quarter of it.
    window.clearTimeout(again);
    stopPause();
    let previous = performance.now();
    let remaining = STILL;
    function frame() {
      const now = performance.now();
      remaining -= Math.min(now - previous, STILL / 4);
      previous = now;
      if (remaining > 0) pauseFrame = window.requestAnimationFrame(frame);
      else {
        pauseFrame = null;
        ask();
      }
    }
    pauseFrame = window.requestAnimationFrame(frame);
    return;
  }
  stopPause();
  ask();
}

/** The hand let go: that is one step. */
export function letGo() {
  if (!moving?.held) return;
  moving = { ...moving, held: false };
  take(step(stepsOf(moving.from), moving.now));
}

/** Now one stands here in the steps. It is written down at once, one after the other, so that the last one is the one that stays. */
function take(steps: Steps) {
  stopPause();
  const { from } = moving!;
  const before = here(stepsOf(from));
  kept.set(nameOf(from), steps);
  moving = { ...moving!, held: false, now: here(steps) };
  const { now, drawn } = moving;
  const wanted = all();
  const hit = drawn.find((one) => exact(one, wanted));
  if (hit && hit !== drawn[0]) moving.drawn = [hit, ...drawn.filter((one) => one !== hit)];
  if (from.ours && !sameChange(before, now)) writing = writing.then(() => api.unsaved(from.design, from.number, now)).then(() => undefined, (error: unknown) => troubled(error));
  changed();
  ask();
}

function ask() {
  window.clearTimeout(again);
  if (!moving || pauseFrame !== null) return;
  const [wanted, fine] = [all(), !moving.held];
  // While the hand is on it, all of it larger or smaller needs no drawing: what is there is stretched, and that is exact.
  const does = (one: Wanted, finely: boolean) => (fine ? finely && equal(wanted, one) : same(wanted.sizes, one.sizes));
  if (does(its(moving.from), true)) return; // the saved mesh survives preview eviction
  if (moving.drawn.some((one) => does({ sizes: one.sizes, percent: percentIn(one) }, !one.rough)) || asked.some((one) => does(one, one.fine)) || moving.refused.some((one) => does(one, one.fine))) return;
  const [first, second] = asked;
  const now = performance.now();
  const wait = fine ? 0 : Math.max(quietAt - now, first ? first.since + SLOW - now : 0, second ? second.since + PAUSE - now : 0, isHosted() ? last + APART - now : 0);
  if (wait > 0) {
    again = window.setTimeout(ask, wait);
    return;
  }
  second?.stop.abort(); // it was only waiting for its turn
  void send(moving.from, wanted, fine);
}

/** A rough one always comes in the size of the version, so that the server can go on in the box that is open. */
async function send(from: Version, wanted: Wanted, fine: boolean) {
  const { sizes, percent } = wanted;
  const one: Asked = { ...wanted, fine, since: performance.now(), stop: new AbortController() };
  asked = [...asked.slice(0, 1), one];
  if (!fine) {
    last = one.since;
    // Rebuilding every part for every input competes with drawing them.
    // The local estimate still follows each input and release bypasses the wait.
    if ((from.mesh.parts?.length ?? 0) > 1 && !dense(from)) quietAt = one.since + 125;
  }
  let given = true;
  try {
    const { mesh, size_mm } = await api.moving(from.design, from.number, sizes, fine, one.stop.signal, fine && percent !== percentOf(from.edits) ? atPercent(percent) : undefined);
    given = Boolean(mesh && size_mm);
    if (moving?.from === from && !one.stop.signal.aborted && mesh && size_mm && (fine || !dense(from) || (moving.held && same(all().sizes, sizes)))) {
      const real = drawnAt(fine ? percent : percentOf(from.edits), { sizes, mesh, size_mm, rough: !fine });
      learn(from.code, slopesFrom(real, [...moving.drawn, asDrawn(from)]));
      const current = equal(all(), wanted);
      moving = { ...moving, drawn: retained(current ? [real, ...moving.drawn] : [...moving.drawn, real]) };
      changed();
    }
  } catch (error) {
    // A previous release can fail while a newer gesture is back on the same
    // value. Let the new release retry it, even if the hand hasn't moved again.
    if (moving?.from === from && !one.stop.signal.aborted && !(fine && moving.held)) {
      // A failed coarse mesh must not suppress the independent final build on release.
      moving = { ...moving, refused: [...moving.refused.slice(-7), { ...wanted, fine }] };
      if (fine && !moving.held && equal(all(), wanted) && !(error instanceof Trouble && error.silent)) {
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

/** The same as a question only. A hand that is still moving isn't told to let go. */
export const isUnsaved = (version: Version) => version.ours && !isNothing(belongs(version) ? moving!.now : here(stepsOf(version)));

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
  last = -APART;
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
    unsaved: isUnsaved(version),
    undo: steps.at > 0 ? go({ ...steps, at: steps.at - 1 }) : undefined,
    redo: steps.at < steps.all.length - 1 ? go({ ...steps, at: steps.at + 1 }) : undefined,
    reset: go(step(steps, AS_SAVED)), // a step like any other, so it can be undone, too
  };
}

export interface Shown extends Wanted {
  size_mm: readonly number[];
  stand: Stand;
  settled: boolean;
}

/** How large all of it is on the screen, in percent of what its program draws. */
export function usePercent(version: Version | null): number {
  useSyncExternalStore(listen, () => turn);
  const own = percentOf(version?.edits);
  return belongs(version) ? all().percent : own;
}

// The request queue, dimensions and viewer share one estimate per input.
// Every new draw, edit or release
// replaces Moving. Keep no reference to it after a reset or design change.
const shownNow = new WeakMap<Moving, { version: Version; learned: typeof learned; shown: Shown }>();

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
  if (!belongs(version) || equal(all(), its(version))) return null;
  return shownFor(version);
}

function betweenDrawings(stand: Stand) {
  if ("mesh" in stand) return Boolean(prefixSource(stand.mesh));
  const first = stand.from.parts, second = stand.to.parts;
  return stand.share > 0 && stand.share < 1 && first && second && first.length > 1 && first.length === second.length &&
    first.every(({ name, triangles }, i) => name === second[i]!.name && triangles === second[i]!.triangles);
}

function shownFor(version: Version): Shown {
  const cached = shownNow.get(moving!);
  if (cached?.version === version && cached.learned === learned) return cached.shown;
  const wanted = all();
  const known = moving!.drawn;
  const withSaved = [...known, asDrawn(version)];
  const stand = follow(withSaved, moving!.from.schema, wanted.sizes, learned.code === version.code ? learned.slopes : {}, wanted.percent);
  const settled = !moving!.held && known.some((one) => exact(one, wanted));
  const shown = { ...wanted, size_mm: stand.size_mm, stand, settled };
  shownNow.set(moving!, { version, learned, shown });
  return shown;
}

/** Both size and joint sliders use the same live adjustment. */
export function useHeldAdjustment(version: Version | null) {
  return useSyncExternalStore(listen, () => belongs(version) && moving!.held);
}

/** The version with the sizes that are on the screen, for whoever points at a spot on it. `null` until it is drawn as finely as a version. */
export function useSeen(built: BuiltRevision | null): BuiltRevision | null {
  const shown = useMoving(built?.of ?? null);
  const others = shown !== null;
  const real = shown && moving?.drawn.find((one) => exact(one, shown));
  return useMemo(() => (!built || !others ? built : real ? { ...built, mesh: real.mesh, revision: `${built.revision} ${JSON.stringify(real.sizes)} ${percentIn(real)}` } : null), [built, others, real]);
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
    preview: shown?.settled === false,
    size_mm: shown?.size_mm ?? version.size_mm,
    /** How large all of it is, against what its program draws. */
    percent: (shown ?? its(version)).percent,
    grow: (percent: number) => version.ours && set(version, { edits: atPercent(percent) }),
    grown: (percent: number) => {
      if (version.ours) set(version, { edits: atPercent(percent) });
      letGo();
    },
    /** For the place of one size. Whoever only crosses it is not meant. */
    near: (name: string) => ({
      onPointerEnter: () => {
        window.clearTimeout(coming.current);
        coming.current = window.setTimeout(() => comeNear(version, name), 150);
      },
      onPointerLeave: () => window.clearTimeout(coming.current),
      onFocus: () => comeNear(version, name),
    }),
    together: (sizes: Version["sizes"]) => {
      if (!version.ours || exceeds(version.schema, sizes)) return;
      begin(version);
      const next = since(version, { ...moving!.now, sizes });
      moving!.refused = [];
      take(step(stepsOf(version), next));
    },
    move: (name: string, value: number) => version.ours && set(version, { sizes: { [name]: value } }),
    done: (name: string, value: number) => {
      if (version.ours) set(version, { sizes: { [name]: value } });
      letGo();
    },
  };
}

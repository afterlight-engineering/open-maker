import { Box3, Vector3 } from "three";
import type { Paint } from "../filaments/look";
import type { Version } from "../api/types";
import type { Beside, PlaceName } from "./place";
import { boxOf } from "./ways";
import type { Dress, Effect, On, Scenario, Solid, When } from "./theatre";
import type { Track } from "./tracks";
import type { Ways } from "./ways";

type Points = [second: number, value: number][];

/** A scene as the server has checked it. `open_maker/scene/says.py` is the other side of it. */
export interface Asked {
  says: string;
  light: "night" | "day" | null;
  seconds: number;
  moved_by: string | null;
  speed: Points | null;
  /** One round as it goes, in the size's own values. */
  one_round?: Points;
  also?: { size: string; over: Points };
  place?: PlaceName;
  beside?: Beside[];
  /** `false`: the design is a lamp itself. */
  room_lamp?: boolean;
  camera: { around?: Points; height?: Points; distance?: Points };
  effects: AskedEffect[];
}

interface AskedEffect {
  kind: Effect["kind"];
  strength: number;
  part?: string | null;
  at?: number[][];
  size?: number;
  towards?: number[];
  colours?: string[];
  twinkles?: boolean;
  open?: [string, string];
  during?: Points;
}

/** What a design is shown in, and its parts that have a filament of their own. */
export type Painted = Paint & { parts?: Record<string, Paint> | undefined };

const dress = ({ hexes, finish }: Paint): Dress => ({ hex: hexes[0]!, finish });

export const dressed = (colour: Painted): Pick<Scenario, "colour" | "parts"> => ({
  colour: dress(colour),
  parts: Object.fromEntries(Object.entries(colour.parts ?? {}).map(([part, one]) => [part, dress(one)])),
});

/** Rounds in a second: as calm as a hand turns a crank. */
const CALM = 0.15;
const LONG = 20;
/** Larger than this it stands on the floor. In mm. */
const ON_A_DESK = 420;

/** The places there are, as somebody chooses them. */
export const PLACES: Record<PlaceName, string> = { desk: "Desk", sill: "Window sill", floor: "Floor" };

/**
 * As somebody sees it who sits there, or stands before what is on the floor. The camera stands still: whoever wants to see
 * another side turns it by hand.
 */
const SEEN: Record<PlaceName, Record<"round" | "high" | "near" | "side" | "up" | "open", number>> = {
  desk: { round: 20, high: 13, near: 1.5, side: 0.25, up: -0.06, open: 0 },
  sill: { round: 14, high: 9, near: 1.5, side: 0.1, up: 0, open: 0 },
  floor: { round: 18, high: 15, near: 1.5, side: 0, up: 0.1, open: 0 },
};
const BY: Record<PlaceName, Beside[]> = { desk: ["mug", "books", "glasses"], sill: ["succulent", "mug", "books"], floor: [] };

/** What there is before anybody has said a word: the design where one would put it, by day, beside things that everybody knows the size of. */
export function plain(colour: Painted, night: boolean, ways: Ways | null, size: number[] = [], place: PlaceName = Math.max(0, ...size) > ON_A_DESK ? "floor" : "desk"): Scenario {
  return {
    ...dressed(colour),
    light: night ? "night" : "day",
    long: LONG,
    loops: true,
    speed: ways ? CALM : 0,
    from: ways?.stands ?? 0,
    place,
    beside: BY[place],
    // from further away what is small on the floor, or one would not see that it stands there
    camera: place === "floor" ? { ...SEEN.floor, near: Math.min(2.8, Math.max(SEEN.floor.near, 650 / Math.max(1, ...size))) } : SEEN[place],
  };
}

/** Beside a lamp of theirs, ours steps aside. The AI may say so too, in whatever language they talk. */
export const isLamp = (title: string) => /\b(lamp|lantern|night ?light|luminaire)s?\b/i.test(title);

/** How large it is as it stands there, bent at its joints. In mm. */
export function reachOf(solids: Solid[]): number[] {
  const all = new Box3();
  for (const one of solids) all.union(boxOf(one));
  return all.isEmpty() ? [] : all.getSize(new Vector3()).toArray();
}

/** One entry holds for the whole scene. */
const track = (points: Points): Track => (points.length === 1 ? points[0]![1] : points);

/** The scene that somebody asked for. Whatever it doesn't say is as in the plain one. */
export function asked(scene: Asked, colour: Painted, night: boolean, ways: Ways | null, solids: Solid[], version: Version, place: PlaceName | undefined = scene.place): Scenario {
  const usual = plain(colour, night, ways, reachOf(solids), place);
  const { speed, also, camera, beside } = scene;
  const by = version.schema[ways?.size ?? ""];
  const round = by && scene.one_round && ways?.size === scene.moved_by ? scene.one_round.map(([at, is]): [number, number] => [at, (is - by.min) / (by.max - by.min || 1)]) : undefined;
  // whole rounds, so that the last picture is the first
  const long = round ? Math.max(1, Math.round(scene.seconds / round.at(-1)![0])) * round.at(-1)![0] : scene.seconds;
  const other = also && ways?.second === also.size ? version.schema[also.size] : undefined;
  const { near } = usual.camera as { near: number };
  return {
    ...usual,
    light: scene.light ?? usual.light,
    long,
    speed: ways && speed ? track(speed) : 0,
    ...(round ? { round } : {}),
    ...(beside ? { beside } : {}),
    ...(other ? { second: track(also!.over.map(([at, is]) => [at, (is - other.min) / (other.max - other.min || 1)])) } : {}),
    camera: {
      ...usual.camera,
      ...(camera.around ? { round: track(camera.around) } : {}), ...(camera.height ? { high: track(camera.height) } : {}),
      ...(camera.distance ? { near: track(camera.distance.map(([at, is]) => [at, is * near])) } : {}),
    },
    effects: scene.effects.map((one) => effect(one, solids)).filter((one) => one !== null),
  };
}

function effect(one: AskedEffect, solids: Solid[]): Effect | null {
  const { kind, strength, part = null, size = 60, towards, colours, twinkles = false } = one;
  if (kind === "snow") return { kind, strength };
  if (kind === "glow") return part || solids.length === 1 ? { kind, part: part ?? solids[0]!.part, strength, twinkles, ...(colours ? { hexes: colours } : {}) } : null;
  // what is on a bent arm goes along with it, also when nobody said which part it is on
  const own = part || (one.at?.length && solids.some(({ bent }) => bent)) ? nearest(solids, part, one.at?.[0]) : null;
  const at = one.at?.length ? one.at : own ? [topOf(own)] : [];
  if (!at.length) return null;
  const on: On | undefined = own ? [own.part, own.k] : undefined;
  let when: When | undefined = one.during ? { during: track(one.during) } : undefined;
  if (one.open) {
    const both = one.open.map((name) => nearest(solids, name, at[0]));
    if (both[0] && both[1]) when = { open: [[both[0].part, both[0].k], [both[1].part, both[1].k]] };
  }
  const more = { ...(on ? { on } : {}), ...(when ? { when } : {}), size, strength };
  if (kind === "lights") return { kind, at, hexes: colours ?? ["#ffb347", "#ff5a3c", "#ffd27a", "#57b8ff", "#7de08a"], twinkles, ...more };
  if (kind === "smoke" || kind === "steam") return { kind, at, ...more };
  return { kind, at: at[0]!, ...more, ...(towards ? { towards } : {}) };
}

/** A part can be several solids that move differently. The one that lies nearest to the place is meant. */
function nearest(solids: Solid[], part: string | null, place: number[] | undefined): Solid | null {
  const its = solids.filter((one) => part === null || one.part === part);
  if (!place || its.length < 2) return its[0] ?? null;
  const far = ({ corners }: Solid) => {
    let least = Infinity;
    for (let at = 0; at < corners.length; at += 3) least = Math.min(least, (corners[at]! - place[0]!) ** 2 + (corners[at + 1]! - place[1]!) ** 2 + (corners[at + 2]! - place[2]!) ** 2);
    return least;
  };
  return its.map((one) => [far(one), one] as const).reduce((best, one) => (one[0] < best[0] ? one : best))[1];
}

/** Its middle, seen from above, and its highest point. */
function topOf({ corners }: Solid): number[] {
  const [low, high] = [[Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity]];
  corners.forEach((value, at) => {
    low[at % 3] = Math.min(low[at % 3]!, value);
    high[at % 3] = Math.max(high[at % 3]!, value);
  });
  return [(low[0]! + high[0]!) / 2, (low[1]! + high[1]!) / 2, high[2]!];
}

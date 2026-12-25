import type { Mesh, OurDesign, Size, Version } from "../api/types";
import type { About } from "../parts/about";
import type { PartOfDesign } from "../parts/pose";
import type { Step } from "../steps/said";
import { readShape } from "./shape";

/**
 * What `api/client.ts` is for the app, this is for the window on our website: there is no server behind it, and files answer.
 * `tools/try_out.py` writes them, and `vite.try.config.js` puts this in the place of the other one.
 */
export interface Trial extends OurDesign {
  /** The sizes that have a slider here, and where each one stops. */
  sizes: Record<string, Size>;
  /** Every shape there is, by its sizes: "40 2.5". */
  shapes: Record<string, { file: string; size_mm: number[]; parts?: PartOfDesign[] }>;
  /** Only of a design in several parts. */
  about?: About;
  steps?: Step[];
}

export class Trouble extends Error {
  constructor(message: string, readonly silent = false, readonly code = "") {
    super(message);
  }
}

export const said = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** For `Guard.tsx`: which design is open stands in the address alone. */
export const forget = () => null;

const [AT_ONCE, LATER] = [700, 3000];
/** So many shapes stay at hand. */
const KEEP = 12;

let late = 0;
const hearing = new Set<() => void>();
const isLate = (more: number) => {
  late += more;
  for (const tell of hearing) tell();
};
/** Whether something doesn't come, for whoever tells people. */
export const lost = {
  listen: (tell: () => void) => {
    hearing.add(tell);
    return () => void hearing.delete(tell);
  },
  now: () => late > 0,
};

const aWhile = (time: number) => new Promise<void>((go) => {
  const on = () => {
    window.clearTimeout(timer);
    window.removeEventListener("online", on);
    go();
  };
  const timer = window.setTimeout(on, time);
  window.addEventListener("online", on);
});

/** A file of ours, all of it. While the connection is lost it is tried again and again, so whatever waits for it goes on by itself. */
async function got(file: string): Promise<ArrayBuffer> {
  for (let tries = 1; ; tries++) {
    const answer = await fetch(import.meta.env.BASE_URL + file).catch(() => null);
    const content = answer?.ok ? await answer.arrayBuffer().catch(() => null) : null;
    const gone = answer !== null && answer.status >= 400 && answer.status < 500;
    if (tries > 2 && (content || gone)) isLate(-1);
    if (content) return content;
    if (gone) throw new Trouble("This isn’t here any more. Load the page again.");
    if (tries === 2) isLate(1);
    await aWhile(tries === 1 ? AT_ONCE : LATER);
  }
}

let listed: Promise<Trial[]> | null = null;

/** Our designs, in the order of the shelf. */
export function trials(): Promise<Trial[]> {
  listed ??= got("designs.json")
    .then((text) => JSON.parse(new TextDecoder().decode(text)) as { designs: Trial[] })
    .then(({ designs }) => designs.map((one) => ({ ...one, pictures: { day: import.meta.env.BASE_URL + one.pictures.day, night: import.meta.env.BASE_URL + one.pictures.night, shade: import.meta.env.BASE_URL + one.pictures.shade } })));
  listed.catch(() => (listed = null));
  return listed;
}

export const trial = async (name: string) => {
  const one = (await trials()).find((other) => other.name === name);
  if (!one) throw new Trouble("This design isn’t here.");
  return one;
};

export const shapeOf = (one: Trial, sizes: Record<string, number>) => one.shapes[Object.keys(one.sizes).map((name) => sizes[name]).join(" ")];

/** Where the slider of this size stops when somebody moves it to `value`, while the others stay as they are. What wasn't drawn is stepped over. */
export function nearest(one: Trial, sizes: Record<string, number>, name: string, value: number): number {
  const { min, max, step } = one.sizes[name]!;
  const now = sizes[name]!;
  const stops = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, at) => min + at * step)
    .filter((stop) => Math.sign(stop - now) === Math.sign(value - now) && shapeOf(one, { ...sizes, [name]: stop }));
  return stops.sort((a, b) => Math.abs(a - value) - Math.abs(b - value))[0] ?? now;
}

const kept = new Map<string, Promise<Mesh>>();

function mesh(file: string): Promise<Mesh> {
  const before = kept.get(file);
  if (before) return before;
  const comes = got(`shapes/${file}`).then(readShape);
  kept.set(file, comes);
  comes.catch(() => kept.delete(file));
  if (kept.size > KEEP) kept.delete(kept.keys().next().value!);
  return comes;
}

async function drawn(name: string, sizes: Record<string, number>): Promise<{ mesh: Mesh; size_mm: number[] }> {
  const shape = shapeOf(await trial(name), sizes);
  if (!shape) throw new Trouble("This one isn’t here in these sizes.");
  return { mesh: { ...(await mesh(shape.file)), parts: shape.parts ?? [] }, size_mm: shape.size_mm };
}

export const api = {
  /** A design as it begins. */
  open: async (name: string): Promise<Version> => {
    const schema = (await trial(name)).sizes;
    const sizes = Object.fromEntries(Object.entries(schema).map(([size, { value }]) => [size, value]));
    return { design: name, number: 1, why: "", made_at: "", notes: [], sizes, schema, code: name, ours: true, ...(await drawn(name, sizes)) };
  },
  moving: (name: string, _number: number, sizes: Record<string, number>) => drawn(name, sizes),
  moves: () => Promise.resolve({ slopes: {} }),
  /** Nothing is written down: whoever comes back begins anew. */
  unsaved: () => Promise.resolve({}),
};

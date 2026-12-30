import type { Filament } from "../api/types";
import type { Preset, Process } from "./SliceSettings";
import type { Expected } from "./usePrinting";
import type { PlateLayout } from "./usePlates";

// The server owns the result. Store only enough to follow the original ticket
// in this tab and reproduce the exact setup before enabling its download.
const key = "open-maker.slicing.v1";
export interface SliceSession {
  saved?: string;
  colour?: string;
  ticket: string;
  design: string;
  version: number;
  reviewKey: string | undefined;
  inputs: string;
  expected: Expected[] | undefined;
  printer: string;
  target: string;
  slicer: string;
  nozzle: number | undefined;
  material: string;
  brand: string;
  filament: string | undefined;
  picked: Filament | "design" | null;
  plateType: string | undefined;
  plate: number | undefined;
  layout: PlateLayout | undefined;
  plan: { preset: Preset; process: Process; supports: boolean | undefined; brim: boolean | undefined };
}

const versionKey = (design: string, version: number) => key + "/" + design + "/" + version;

type View = "adjust" | "prepare" | "settings" | "preview";

// Navigation belongs to this tab. A saved file can outlive it.
export function lastView(design: string, version: number, setup: string | undefined): View | undefined {
  try {
    const record = sessionStorage.getItem(versionKey(design, version) + "/view");
    if (!record) return;
    const [view, previous] = JSON.parse(record);
    if (view === "settings" && previous !== setup) return "prepare";
    if (view === "adjust" || view === "prepare" || view === "settings" || view === "preview") return view;
  } catch { /* Storage is optional. */ }
}

export function rememberView(design: string, version: number, view: View, setup?: string) {
  try { sessionStorage.setItem(versionKey(design, version) + "/view", JSON.stringify([view, setup])); } catch { /* Storage is optional. */ }
}

export function pendingSlice(design?: string, version?: number): SliceSession | undefined {
  try {
    const live: SliceSession | null = JSON.parse(sessionStorage.getItem(key) ?? "null");
    const saved = design && version && (live?.design !== design || live.version !== version)
      ? JSON.parse(localStorage.getItem(versionKey(design, version)) ?? "null") as SliceSession | null : live;
    if (saved?.ticket && saved.design && saved.printer && saved.slicer && saved.plan?.preset && saved.plan.process && saved.inputs) return saved;
  } catch { /* Session storage may be disabled. */ }
}

export function rememberSlice(session: SliceSession) {
  try { sessionStorage.setItem(key, JSON.stringify(session)); } catch { /* Slicing still works without storage. */ }
}

export function forgetSlice(ticket: string) {
  if (pendingSlice()?.ticket !== ticket) return;
  try { sessionStorage.removeItem(key); } catch { /* Storage may have been disabled mid-slice. */ }
}

export function clearDesignSlices(design: string) {
  const live = pendingSlice();
  if (live?.design === design) forgetSlice(live.ticket);
  const prefix = key + "/" + design + "/";
  try {
    for (const name of Object.keys(sessionStorage)) {
      if (name.startsWith(prefix) && /^\d+\/view$/.test(name.slice(prefix.length))) sessionStorage.removeItem(name);
    }
  } catch { /* The browser may disable session storage. */ }
  try {
    for (const name of Object.keys(localStorage)) {
      if (name.startsWith(prefix) && /^\d+$/.test(name.slice(prefix.length))) localStorage.removeItem(name);
    }
  } catch { /* The browser may disable local storage. */ }
}

export function completeSlice(active: SliceSession, saved: string | false | undefined) {
  if (pendingSlice()?.ticket !== active.ticket) return;
  try {
    if (saved) localStorage.setItem(versionKey(active.design, active.version), JSON.stringify({ ...active, saved }));
  } catch { /* The project file remains available on disk. */ }
  forgetSlice(active.ticket);
}

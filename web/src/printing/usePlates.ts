import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ask } from "../api/client";
import { arrange } from "./arrange";
import { said } from "../state";
import { whenAvailable } from "./usePrinting";

type Size = [number, number, number];
type Placement = { name: string; plate: number; center: Size; axes: number[]; size?: Size; offset?: [number, number] };
export type PlateLayout = { name: string; plate: number; x: number; y: number }[];
export type LayoutAction = { action: "add" | "duplicate" | "move"; plate?: number; object?: string; copy?: number; x?: number; y?: number };
type Point = { x: number; y: number };
type Arrangement = {
  size: Size;
  placements: Placement[];
  exclusions?: [number, number, number, number][];
  spacing?: number;
  edit?: {
    index: number;
    selection: number[];
    actOnSelection: (action: "centre" | "duplicate" | "move") => void;
    clear?: () => void;
    menu?: Point;
    pick: (index: number, menu?: Point, toggle?: boolean) => void;
    place: (plate: number, x: number, y: number, index?: number) => void;
    applyAction: (action: LayoutAction) => void;
    slide: (axis: 0 | 1, value: number) => void;
    arrange: () => void;
    reset: () => void;
    remove: () => void;
    empty: boolean;
    changed: boolean;
    loading: boolean;
    margin: number;
    error?: string;
  };
};
export type PlateOverview = Arrangement & { slicing?: number; selected: number; count: number; locked: boolean; choose: (number: number) => void };

interface Plate {
  plate: number;
  parts: string[];
  supports: boolean;
  brim: boolean;
}

type Listing = { plates: Plate[]; nozzle?: number; arrangement?: Arrangement };

/** So long a size may still change, for example while an arrow key is held, before the server is asked for plates again. */
const SETTLES = 200;

export function usePlates(settings: object | null, paused: boolean) {
  const query = settings && JSON.stringify(settings);
  const [result, setResult] = useState<Listing & { query: string; selected?: Plate; problem?: string; failed?: boolean }>();
  const asked = useRef(false);
  const current = query && result?.query === query ? result : undefined;
  useEffect(() => {
    if (!query || paused || current) return;
    const controller = new AbortController();
    const { signal } = controller;
    const timer = window.setTimeout(() => {
      asked.current = true;
      void whenAvailable(() => ask<Listing>("/api/printing/plates", JSON.parse(query), signal), signal).then((listing) => {
        const { plates } = listing;
        if (!signal.aborted) setResult({ query, ...listing, selected: plates[0], problem: plates.length ? "" : "No parts fit on this printer." });
      }).catch((error: unknown) => { if (!signal.aborted) setResult({ query, plates: [], problem: said(error), failed: true }); });
    }, asked.current ? SETTLES : 0);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [query, paused, current]);
  return {
    nozzle: current?.nozzle, loading: !!query && !paused && !current, problem: current?.problem, plates: current?.plates, selected: current?.selected,
    arrangement: current?.arrangement,
    retry: current?.failed ? () => setResult(undefined) : undefined,
    choose: useCallback((plate: number) => {
      if (current) setResult({ ...current, selected: current.plates.find((one) => one.plate === plate) });
    }, [current]),
  };
}

type Editor = {
  menu?: Point;
  layout?: PlateLayout;
  index?: number;
  selection?: number[];
  empty?: boolean;
  editError?: string;
  moving?: { axis: 0 | 1; value: number };
};

const coordinates = (placements: Placement[]) => placements.map(({ name, plate, center: [x, y] }) => ({ name, plate, x, y }));
const round = (mm: number) => Math.round(mm * 1000) / 1000;

// Try the current position and then the free edges of the other boxes. The server
// checks the final coordinates, including the printer's keep-out zones, before slicing.
function spaceFor(source: Placement, others: Placement[], bed: Size, margin: number, spacing: number) {
  const room = (axis: 0 | 1, other: Placement) => (source.size![axis] + other.size![axis]) / 2 + spacing + 2 * margin;
  function candidates(axis: 0 | 1) {
    const inset = source.size![axis] / 2 + margin;
    const choices = [source.center[axis], ...others.flatMap((one) =>
      [one.center[axis] + room(axis, one), one.center[axis] - room(axis, one)]), inset, bed[axis] - inset];
    return new Set(choices.filter((mm) => mm >= inset && mm <= bed[axis] - inset));
  }
  const across = candidates(0);
  for (const y of candidates(1)) for (const x of across) {
    if (others.every((one) => Math.abs(one.center[0] - x) >= room(0, one) - 0.001 ||
        Math.abs(one.center[1] - y) >= room(1, one) - 0.001)) return { x: round(x), y: round(y) };
  }
}

type Setup = { design: string; number: number; printer: string; slicer: string; nozzle?: number };

export function usePlateEditor(initial: ReturnType<typeof usePlates>, setup: Setup | null, brim: boolean | undefined, width: string | number | undefined, paused: boolean) {
  const key = setup && JSON.stringify([setup.design, setup.number, setup.printer, setup.slicer]);
  const [context, setContext] = useState(key);
  const [state, set] = useState<Editor>({});
  if (key && context !== key) {
    setContext(key);
    set({});
  }

  // A new nozzle, material or surface needs fresh checks, but the same model
  // still has the same coordinates. Never pass a layout to a slicer plugin.
  const { empty, moving, editError } = state;
  const layout = setup ? state.layout : undefined;
  const margin = brim !== false ? Number(width ?? 5) : 0;
  const repack = !!setup && !!initial.selected && (!!layout || (brim !== undefined && initial.plates?.some((one) => one.brim !== brim)) || width !== undefined);
  const revised = usePlates(repack ? { ...setup, brim, process: { brim_width: width }, layout } : null, paused);
  const listing = repack ? revised : initial;
  const base = initial.arrangement;

  // Keep the edited objects visible while checking positions, including a rejected
  // move that the person needs to correct. Only a checked listing can be sliced.
  const preview = useMemo((): Arrangement | undefined => {
    if (listing.arrangement) return listing.arrangement;
    if (!layout || !base) return undefined;
    const byName = new Map(base.placements.map((part) => [part.name, part]));
    if (layout.some((one) => !byName.has(one.name))) return undefined;
    return { ...base, placements: layout.map(({ name, plate, x, y }) => {
      const part = byName.get(name)!;
      return { ...part, plate, center: [x, y, part.center[2]] };
    }) };
  }, [base, layout, listing.arrangement]);
  const placements = preview?.placements;
  const plates = useMemo(() => {
    if (listing.plates?.length || !placements) return listing.plates;
    return Array.from({ length: Math.max(...placements.map((part) => part.plate)) }, (_, i) => ({
      plate: i + 1, parts: placements.filter((part) => part.plate === i + 1).map((part) => part.name), supports: false, brim: brim ?? false,
    }));
  }, [listing.plates, placements, brim]);
  const count = plates?.length ?? 0;
  const index = state.index ?? placements?.findIndex((one) => one.plate === listing.selected?.plate) ?? 0;
  const active = placements?.[index];
  const selected = active ? plates?.find((one) => one.plate === active.plate) : listing.selected;
  const selection = useMemo(() => state.selection?.filter(i => placements?.[i]) ?? [], [state.selection, placements]);
  const clear = useCallback(() => set((previous) => ({ ...previous, selection: [], menu: undefined })), []);
  const pick = useCallback((index: number, menu?: Point, toggle = false) => set(previous => {
    const before = previous.selection ?? [];
    const keep = (menu || previous.menu) && before.includes(index);
    let selection = keep ? before : [index];
    if (toggle) selection = before.includes(index) ? before.filter(i => i !== index) : [...before, index];
    return { ...previous, index: selection.at(-1) ?? index, selection, menu, moving: undefined, editError: "" };
  }), []);
  const choosePlate = listing.choose;
  const choose = useCallback((plate: number) => {
    const at = placements?.findIndex((part) => part.plate === plate) ?? -1;
    if (at >= 0) pick(at);
    else if (!placements?.length) choosePlate(plate);
  }, [placements, pick, choosePlate]);

  function commit(next: PlateLayout, at: number, empty?: boolean, selection = [at]) {
    // Vacated beds have no file. Keep the plate numbers contiguous in both views.
    const used = [...new Set(next.map((one) => one.plate))].sort((a, b) => a - b);
    set({ empty, layout: next.map((one) => ({ ...one, plate: used.indexOf(one.plate) + 1 })), index: at, selection });
  }
  const applyAction = useCallback((action: LayoutAction, sourceIndex = index) => {
    if (!preview || !placements || !active?.size || listing.loading || paused) return "Check the selected plate before editing.";
    const fail = (editError: string) => {
      set({ ...state, menu: undefined, moving: undefined, editError });
      return editError;
    };
    if (action.action === "add") {
      if (empty) return fail("Fill the empty plate before adding another.");
      if (count >= 64) return fail("You can arrange up to 64 plates.");
      set({ ...state, empty: true, editError: "" });
      return;
    }
    const requested = action.object ?? active.name;
    const matches = placements.flatMap((one, i) => one.name.toLowerCase() === requested.toLowerCase() ? [i] : []);
    const at = action.copy || action.object ? matches[(action.copy ?? 1) - 1] : sourceIndex;
    if (at === undefined) return fail("Choose an object that’s on a plate.");
    const source = placements[at]!;
    const copy = action.action === "duplicate";
    if (copy && placements.length >= 64) return fail("There’s room for up to 64 objects.");
    const plate = action.plate ?? (copy && empty ? count + 1 : source.plate);
    if (!copy && plate === count + 1 && placements.filter((one) => one.plate === source.plate).length === 1) {
      return fail("That would leave the original plate empty. Duplicate the object instead.");
    }
    if (plate < 1 || plate > count + 1) return fail("Choose an existing plate or the next one.");
    const next = coordinates(placements);
    const item = { ...next[at]!, plate };
    if (action.x === undefined && action.y === undefined && (copy || plate !== source.plate)) {
      const others = placements.filter((one) => one.plate === plate);
      const point = spaceFor(source, others, preview.size, margin, preview.spacing ?? 5);
      if (!point) return fail("There isn’t room here. Add a plate or move an object.");
      Object.assign(item, point);
    }
    if (action.x !== undefined) item.x = round(action.x);
    if (action.y !== undefined) item.y = round(action.y);
    const position = copy ? next.length : at;
    next[position] = item;
    commit(next, position, empty && plate <= count);
  }, [preview, placements, active, listing.loading, paused, state, empty, count, index, margin]);

  const reset = useCallback(() => set({}), []);
  // Apply a selection in one layout request. Chat edits and position fields
  // still address a specific instance, independent of the viewer selection.
  const actOnSelection = useCallback((action: "duplicate" | "centre" | "move") => {
    if (!preview || !placements || paused || listing.loading) return;
    const copy = action === "duplicate";
    const centre = action === "centre";
    const destination = empty || action === "move" ? count + 1 : undefined;
    if (selection.length <= 1) {
      if (centre) applyAction({ action: "move", x: preview.size[0] / 2, y: preview.size[1] / 2 });
      else applyAction(destination ? { action, plate: destination } : { action });
      return;
    }
    if (copy && placements.length + selection.length > 64) return;
    const next = coordinates(placements);
    const placed = copy ? [...placements] : placements.filter((_, i) => !selection.includes(i));
    const chosen = selection.map(i => placements[i]!);
    const updated: number[] = [];
    for (const i of selection) {
      const part = placements[i]!;
      const plate = centre ? part.plate : destination ?? part.plate;
      const others = placed.filter(one => one.plate === plate);
      let point: Point | undefined;
      if (centre) {
        const group = chosen.filter(one => one.plate === plate);
        const centred = (axis: 0 | 1) => {
          const low = Math.min(...group.map(p => p.center[axis] - p.size![axis] / 2));
          const high = Math.max(...group.map(p => p.center[axis] + p.size![axis] / 2));
          return round(part.center[axis] + (preview.size[axis] - low - high) / 2);
        };
        point = { x: centred(0), y: centred(1) };
      } else point = spaceFor(part, others, preview.size, margin, preview.spacing ?? 5);
      if (!point) {
        set(before => ({ ...before, menu: undefined, editError: "There isn’t room for the selection. Try a new plate." }));
        return;
      }
      placed.push({ ...part, plate, center: [point.x, point.y, part.center[2]] });
      const at = copy ? next.length : i;
      next[at] = { name: part.name, plate, ...point };
      updated.push(at);
    }
    commit(next, updated.at(-1)!, empty && centre, updated);
  }, [preview, placements, paused, listing.loading, empty, count, selection, applyAction, margin]);
  const remove = useCallback(() => {
    if (!placements || !active || paused || listing.loading) return;
    const indices = selection.length ? selection : [index];
    const remaining = coordinates(placements).filter((_, i) => !indices.includes(i));
    if (indices.some(i => !remaining.some(part => part.name === placements[i]!.name))) return;
    commit(remaining, remaining.findIndex(part => part.name === active.name), empty, []);
  }, [placements, active, index, empty, paused, listing.loading, selection]);
  const slide = useCallback((axis: 0 | 1, value: number) => set((before) => ({ ...before, moving: { axis, value } })), []);
  const arrangement = useMemo((): Arrangement | undefined => {
    if (!preview || !active?.size || paused) return preview;
    const placements = moving ? preview.placements.map((one, i) => {
      if (i !== index) return one;
      const center: Size = [...one.center];
      center[moving.axis] = moving.value;
      return { ...one, center };
    }) : preview.placements;
    return { ...preview, placements, edit: {
      arrange: () => {
        const next = arrange(preview, margin);
        if (next) commit(next, index, empty);
        else set((before) => ({ ...before, editError: "No space for this arrangement. Move a part to another plate." }));
      },
      pick, index, clear, selection, actOnSelection, menu: state.menu, applyAction, slide, reset, remove, margin, empty: !!empty, changed: !!layout, loading: listing.loading, error: editError,
      place: (plate, x, y, at) => applyAction({ action: "move", plate, x, y }, at),
    } };
  }, [preview, active, paused, pick, index, clear, selection, actOnSelection, state.menu, moving, applyAction, slide, reset, remove, margin, empty, layout, listing.loading, editError]);
  return {
    ...listing, layout, plates, selected, arrangement, choose, applyAction, pick, index, empty, editError,
    restore: (layout: PlateLayout) => set({ layout }),
    beds: count + Number(!!empty), reset, remove, slide,
  };
}

import { useCallback, useEffect, useMemo, useState } from "react";
import { ask } from "../api/client";
import { arrange } from "./arrange";
import { said } from "../state";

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
    focused?: boolean;
    clear?: () => void;
    menu?: Point;
    pick: (index: number, menu?: Point) => void;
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

export function usePlates(settings: object | null, paused: boolean) {
  const query = settings && JSON.stringify(settings);
  const [result, setResult] = useState<Listing & { query: string; selected?: Plate; problem?: string }>();
  const current = query && result?.query === query ? result : undefined;
  useEffect(() => {
    if (!query || paused || current) return;
    const controller = new AbortController();
    const { signal } = controller;
    void ask<Listing>("/api/printing/plates", JSON.parse(query), signal).then((listing) => {
      const { plates } = listing;
      if (!signal.aborted) setResult({ query, ...listing, selected: plates[0], problem: plates.length ? "" : "No parts fit on this printer." });
    }).catch((error: unknown) => { if (!signal.aborted) setResult({ query, plates: [], problem: said(error) }); });
    return () => controller.abort();
  }, [query, paused, current]);
  return {
    nozzle: current?.nozzle, loading: !!query && !paused && !current, problem: current?.problem, plates: current?.plates, selected: current?.selected,
    arrangement: current?.arrangement,
    choose: useCallback((plate: number) => {
      if (current) setResult({ ...current, selected: current.plates.find((one) => one.plate === plate) });
    }, [current]),
  };
}

type Editor = {
  menu?: Point;
  layout?: PlateLayout;
  index?: number;
  focused?: boolean;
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

export function usePlateEditor(initial: ReturnType<typeof usePlates>, setup: Setup | null, brim: boolean, width: string | number | undefined, paused: boolean) {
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
  const margin = brim ? Number(width ?? 5) : 0;
  const repack = !!setup && !!initial.selected && (!!layout || initial.plates?.some((one) => one.brim !== brim) || width !== undefined);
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
      plate: i + 1, parts: placements.filter((part) => part.plate === i + 1).map((part) => part.name), supports: false, brim,
    }));
  }, [listing.plates, placements, brim]);
  const count = plates?.length ?? 0;
  const index = state.index ?? placements?.findIndex((one) => one.plate === listing.selected?.plate) ?? 0;
  const active = placements?.[index];
  const selected = active ? plates?.find((one) => one.plate === active.plate) : listing.selected;
  const clear = useCallback(() => set((previous) => ({ ...previous, focused: false, menu: undefined })), []);
  const pick = useCallback((index: number, menu?: Point) => set((previous) => ({ ...previous, index, focused: true, menu, moving: undefined, editError: "" })), []);
  const choosePlate = listing.choose;
  const choose = useCallback((plate: number) => {
    const at = placements?.findIndex((part) => part.plate === plate) ?? -1;
    if (at >= 0) pick(at);
    else if (!placements?.length) choosePlate(plate);
  }, [placements, pick, choosePlate]);

  function commit(next: PlateLayout, at: number, empty?: boolean) {
    // Vacated beds have no file. Keep the plate numbers contiguous in both views.
    const used = [...new Set(next.map((one) => one.plate))].sort((a, b) => a - b);
    set({ empty, layout: next.map((one) => ({ ...one, plate: used.indexOf(one.plate) + 1 })), index: at, focused: true });
  }
  const applyAction = useCallback((action: LayoutAction, sourceIndex = index) => {
    if (!preview || !placements || !active?.size || listing.loading || paused) return;
    const fail = (editError: string) => set({ ...state, menu: undefined, moving: undefined, editError });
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
  const remove = useCallback(() => {
    if (!placements || !active || paused || listing.loading) return;
    const remaining = coordinates(placements).filter((_, i) => i !== index);
    const next = remaining.findIndex((part) => part.name === active.name);
    if (next >= 0) commit(remaining, next, empty);
  }, [placements, active, index, empty, paused, listing.loading]);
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
      pick, index, clear, focused: !!state.focused, menu: state.menu, applyAction, slide, reset, remove, margin, empty: !!empty, changed: !!layout, loading: listing.loading, error: editError,
      place: (plate, x, y, at) => applyAction({ action: "move", plate, x, y }, at),
    } };
  }, [preview, active, paused, pick, index, clear, state.focused, state.menu, moving, applyAction, slide, reset, remove, margin, empty, layout, listing.loading, editError]);
  return {
    ...listing, layout, plates, selected, arrangement, choose, applyAction, pick, index, empty, editError,
    beds: count + Number(!!empty), reset, remove, slide,
  };
}

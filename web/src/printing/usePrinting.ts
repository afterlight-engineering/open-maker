import { useCallback, useEffect, useRef, useState } from "react";
import { ask, Trouble } from "../api/client";
import { said } from "../state";
import type { FilamentProfile } from "../filaments/FilamentProfiles";
import type { ProcessOption } from "./SliceSettings";
import { NATIVE_SLICERS, preferredSlicer, type SlicerDevice } from "./devices";

type SlicerInfo = { filaments?: FilamentProfile[]; input: "3mf" | "stl"; options: ProcessOption[] };
type Profiles = { defaults?: Record<string, number | string>; filaments: FilamentProfile[]; layer_height?: { min: number; max: number } };
type Basics = Partial<Record<"layer_height" | "wall_loops" | "sparse_infill_density", number>>;
export type Readback = {
  support_layers?: number;
  status: "match" | "incomplete" | "mismatch"; issues: string[]; settings: Basics;
  layers: number; extruding_layers: number; first_layer_mm?: number; layer_step_mm?: number;
};
export type Slice = { supports?: boolean; readback?: Readback; process?: Basics; plate?: number; plates?: number; parts?: string[]; job: string; filename: string; seconds: number; layers: number; grams: number; warnings: string[] };
type Batch = { batch: string; filename: string; files: Slice[] };
type Running = { state: "waiting" | "running"; plate?: number; plates?: number };
type Expected = { plate: number; parts: string[] };
type Progress = Running | { state: "done"; result: Slice | Batch } | { state: "failed"; error: { message: string; code: string } };

interface Settings {
  layout?: import("./usePlates").PlateLayout | undefined;
  nozzle?: number | undefined;
  design: string;
  number: number;
  material: string;
  colour?: string;
  plate?: number;
  use: string;
  supports: boolean | undefined;
  brim: boolean | undefined;
  process?: Record<string, number | string>;
  filament_profile?: string;
  plate_type?: string;
}

export function useSlicers(initial = "", active = true) {
  const [slicers, setSlicers] = useState<SlicerDevice[]>();
  const [slicer, setSlicer] = useState(initial);
  const [problem, setProblem] = useState("");
  const [scan, setScan] = useState(0);
  const [looking, setLooking] = useState(true);
  function refresh() {
    setLooking(true);
    setProblem("");
    setScan(count => count + 1);
  }
  // Returning from Plugins should pick up a newly enabled slicer without resetting a working setup.
  const paused = !active && !slicers?.length;
  useEffect(() => {
    if (paused) return;
    let current = true;
    void ask<{ slicers: SlicerDevice[] }>("/api/printing").then(({ slicers }) => {
      if (!current) return;
      const rank = ({ id }: SlicerDevice) => {
        const index = NATIVE_SLICERS.indexOf(id);
        return index < 0 ? NATIVE_SLICERS.length : index;
      };
      const allowed = slicers.filter((one) => one.allowed !== false);
      setProblem("");
      setSlicers(allowed.sort((a, b) => rank(a) - rank(b)));
      setSlicer((selected) => preferredSlicer(allowed, selected)?.id ?? "");
    }).catch((error: unknown) => {
      if (current) setProblem(said(error));
    }).finally(() => { if (current) setLooking(false); });
    return () => { current = false; };
  }, [scan, paused]);
  return { slicers, slicer, setSlicer, problem, refresh, looking, scan };
}

async function finished(ticket: string, signal: AbortSignal, update: (progress: Running) => void) {
  update({ state: "waiting" });
  while (true) {
    await new Promise((done) => window.setTimeout(done, 500));
    signal.throwIfAborted();
    const status = await ask<Progress>("/api/printing/status", { ticket }, signal);
    signal.throwIfAborted();
    if (status.state === "done") return status.result;
    if (status.state === "failed") throw new Trouble(status.error.message, false, status.error.code);
    update(status);
  }
}

export function usePrinting(design: string, number: number, colour: string, catalogued: boolean, initialSlicer?: string, active = true) {
  const { slicers: found, slicer: selected, setSlicer, problem: unavailable, refresh, looking, scan } = useSlicers(initialSlicer, active);
  const slicers = looking || unavailable ? undefined : found;
  const slicer = slicers ? selected : "";
  const [step, setStep] = useState<"choose" | "settings" | "slicing" | "review">("choose");
  const [problem, setProblem] = useState("");
  const [progress, setProgress] = useState<Running>({ state: "running" });
  const current = useRef<AbortController | null>(null);
  useEffect(() => () => current.current?.abort(), []);
  const openedSlicer = useRef<{ id: string; result: Promise<SlicerInfo> } | undefined>(undefined);
  const native = slicers?.find((one) => one.id === slicer)?.native === true;
  const inspectSlicer = useCallback((printer: string, nozzle?: number) => {
    const id = JSON.stringify([scan, slicer, printer, nozzle, design, number, colour, catalogued]);
    if (openedSlicer.current?.id === id) return openedSlicer.current.result;
    // The local engine permits one session at a time, including a profile lookup.
    const previous = openedSlicer.current?.result;
    const result = (async () => {
      if (previous) await previous.catch(() => undefined);
      const info = await ask<SlicerInfo>("/api/printing/open", { slicer });
      if (!info) throw new Trouble("The slicer isn’t available. Check it in Plugins.");
      if (!native) return info;
      const profiles = await ask<Profiles>("/api/printing/filaments", { printer, nozzle, design, number, slicer, colour });
      const limits = profiles.layer_height;
      if (limits && limits.min > limits.max) throw new Trouble("Choose a nozzle that supports the available layer heights.");
      const options = info.options.map((field) => ({
        ...field, inherited: profiles.defaults?.[field.key],
        ...(field.key === "layer_height" && limits ? limits : {}),
      }));
      return { ...info, options, filaments: profiles.filaments };
    })();
    openedSlicer.current = { id, result };
    void result.catch(() => { if (openedSlicer.current?.result === result) openedSlicer.current = undefined; });
    return result;
  }, [scan, native, slicer, design, number, colour, catalogued]);

  async function measure(settings: Settings, printer: string, expected?: Expected[]) {
    if (current.current || !printer || !slicer) return;
    const controller = new AbortController();
    current.current = controller;
    const { signal } = controller;
    setProblem("");
    setProgress({ state: "running" });
    setStep("slicing");
    try {
      await inspectSlicer(printer, settings.nozzle);
      signal.throwIfAborted();
      const all = !!expected && expected.length > 1;
      const request = all ? { ...settings, plate: undefined, all_plates: true } : settings;
      const result = await ask<Slice | Batch | { ticket: string }>("/api/printing/slice", { ...request, printer, slicer, background: true }, signal);
      signal.throwIfAborted();
      const made = "ticket" in result ? await finished(result.ticket, signal, setProgress) : result;
      signal.throwIfAborted();
      const files = "files" in made ? made.files : [made];
      if (all !== ("files" in made) || ("files" in made && (!made.batch || !made.filename)) ||
        files.some((file) => !file.job || !file.filename || !file.layers)) {
        throw new Trouble("The slicer didn’t return a usable file. Try another profile.");
      }
      if (expected && (files.length !== expected.length || new Set(files.map((file) => file.job)).size !== files.length ||
        expected.some(({ plate, parts }, index) => {
          const file = files[index]!;
          return file.plate !== plate || (all && file.plates !== files.length) || JSON.stringify(file.parts) !== JSON.stringify(parts);
        }))) {
        throw new Trouble("The parts on this plate changed. Review the layout and slice again.");
      }
      setStep("review");
      const bundle = "files" in made ? { id: made.batch, filename: made.filename } : undefined;
      return files.map((file) => ({ ...file, bundle }));
    } catch (error) {
      if (!signal.aborted) {
        setProblem(!native && error instanceof Trouble && error.code === "plugin_refused"
          ? "Choose a matching printer and filament profile in the slicer, then try again." : said(error));
        setStep("settings");
      }
    } finally {
      if (current.current === controller) current.current = null;
    }
  }

  function edit() {
    current.current?.abort();
    current.current = null;
    setProblem("");
    setStep("settings");
  }

  function resume() {
    setProblem("");
    setStep("review");
  }

  function refreshSlicers() {
    setProblem("");
    refresh();
  }

  return { slicers, slicer, setSlicer, refreshSlicers, step, setStep, measure, native, inspectSlicer, progress, edit, resume, problem: unavailable || problem };
}

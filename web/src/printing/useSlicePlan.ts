import { useEffect, useRef, useState } from "react";
import { ask, Trouble } from "../api/client";
import { said } from "../state";
import { standard, type Preset, type Process, type ProcessOption } from "./SliceSettings";

export type PlateCheck = { contact_mm2: number; steep_overhang_mm2: number };

type Setup = {
  design: string; number: number; printer: string; slicer: string; nozzle?: number | undefined;
  material: string; filament_profile: string | undefined; plate_type: string | undefined;
  supports: boolean; brim: boolean;
};
type Plan = { preset: Preset; process: Process; supports: boolean; brim: boolean };

export function useSlicePlan(active: boolean, setup: Setup, options?: ProcessOption[]) {
  const field = options?.find((one) => one.key === "layer_height");
  const limits = field && "min" in field ? field : undefined;
  const suggestions = standard.map((one) => {
    if (!limits) return one;
    const layer_height = Math.max(limits.min, Math.min(limits.max, one.settings.layer_height));
    return { ...one, settings: { ...one.settings, layer_height } };
  });
  const preset = suggestions[1]!;
  const defaults = { preset, process: preset.settings, supports: setup.supports, brim: setup.brim };
  const key = JSON.stringify([setup, limits]);
  const [plan, setPlan] = useState<Plan>(defaults);
  const [context, setContext] = useState(key);
  const [manual, setManual] = useState(false);
  const [advice, setAdvice] = useState<{ layout: unknown; reason: string; plates?: PlateCheck[] | undefined }>();
  const edit = useRef<AbortController | undefined>(undefined);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");
  if (context !== key) {
    setContext(key);
    setPlan(defaults);
    setManual(false);
    setAdvice(undefined);
    setProblem("");
  }
  useEffect(() => () => { edit.current?.abort(); }, [active, key]);
  if (pending && (!active || context !== key)) setPending(false);

  function change(next: Partial<Plan>, edited = true) {
    edit.current?.abort();
    setPending(false);
    setProblem("");
    setManual(edited);
    setAdvice(undefined);
    setPlan((before) => ({ ...before, ...next }));
  }

  async function recommend(plate: number, layout: unknown) {
    if (pending || !active) return;
    const controller = new AbortController();
    edit.current = controller;
    setPending(true);
    setProblem("");
    try {
      const advice = await ask<{ checks?: { plates: PlateCheck[] }; use: string; reason: string; settings: Record<string, string> }>("/api/printing/advice", {
        ...setup, plate, layout, supports: plan.supports, brim: plan.brim, process: plan.process.overrides,
      }, controller.signal);
      if (controller.signal.aborted) return;
      const preset = standard.find((one) => one.use === advice.use);
      if (!preset) throw new Trouble("Choose a compatible preset manually.");
      const settings = {
        layer_height: Number(advice.settings.layer_height),
        wall_loops: Number(advice.settings.wall_loops),
        sparse_infill_density: Number(advice.settings.sparse_infill_density?.replace(/%$/, "") ?? preset.settings.sparse_infill_density),
      };
      if (!Object.values(settings).every(Number.isFinite)) throw new Trouble("Choose a compatible preset manually.");
      const choice = { ...preset, settings, reason: advice.reason };
      setAdvice({ layout, reason: advice.reason, plates: advice.checks?.plates });
      setPlan({ ...plan, preset: choice, process: settings });
      return choice;
    } catch (error) {
      if (!controller.signal.aborted) setProblem(said(error));
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return {
    ...plan, pending, problem, manual, advice, recommend, change, suggestions,
    cancel: () => { edit.current?.abort(); setPending(false); setProblem(""); },
    choose: (preset: Preset) => change({ preset, process: preset.settings }),
    reset: () => change(defaults, false),
  };
}

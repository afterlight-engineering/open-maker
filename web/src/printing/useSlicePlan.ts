import { useEffect, useRef, useState } from "react";
import { ask, Trouble } from "../api/client";
import { said } from "../state";
import { standard, type Preset, type Process } from "./SliceSettings";

type Setup = {
  design: string; number: number; printer: string; slicer: string;
  material: string; filament_profile: string | undefined; plate_type: string | undefined;
  supports: boolean; brim: boolean; plate: number | undefined;
};
type Plan = { preset: Preset; process: Process; supports: boolean; brim: boolean };

function defaults({ supports, brim }: Setup): Plan {
  const preset = standard[1]!;
  return { preset, process: preset.settings, supports, brim };
}

export function useSlicePlan(active: boolean, setup: Setup) {
  const key = JSON.stringify(setup);
  const [plan, setPlan] = useState(() => defaults(setup));
  const [context, setContext] = useState(key);
  const [previous, setPrevious] = useState<Plan>();
  const edit = useRef<AbortController | undefined>(undefined);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");
  if (context !== key) {
    setContext(key);
    setPlan(defaults(setup));
    setPrevious(undefined);
    setProblem("");
  }
  useEffect(() => () => { edit.current?.abort(); }, [active, key]);
  if (pending && (!active || context !== key)) setPending(false);

  function change(next: Partial<Plan>) {
    edit.current?.abort();
    setPending(false);
    setProblem("");
    setPrevious(undefined);
    setPlan((before) => ({ ...before, ...next }));
  }

  async function revise(intent: string, plate: number | undefined) {
    if (pending || !active || !intent.trim()) return false;
    const controller = new AbortController();
    edit.current = controller;
    setPending(true);
    setProblem("");
    try {
      const advice = await ask<{ use: string; reason: string; settings: Record<string, string> }>("/api/printing/advice", {
        ...setup, intent, plate, supports: plan.supports, brim: plan.brim, process: plan.process.overrides,
      }, controller.signal);
      if (controller.signal.aborted) return false;
      const preset = standard.find((one) => one.use === advice.use);
      if (!preset) throw new Trouble("Choose a compatible preset manually.");
      const settings = {
        layer_height: Number(advice.settings.layer_height),
        wall_loops: Number(advice.settings.wall_loops),
        sparse_infill_density: Number(advice.settings.sparse_infill_density?.replace(/%$/, "") ?? preset.settings.sparse_infill_density),
      };
      if (!Object.values(settings).every(Number.isFinite)) throw new Trouble("Choose a compatible preset manually.");
      setPrevious(plan);
      setPlan({ ...plan, preset: { ...preset, settings, reason: advice.reason }, process: { ...plan.process, ...settings } });
      return true;
    } catch (error) {
      if (!controller.signal.aborted) setProblem(said(error));
      return false;
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return {
    ...plan, pending, problem, revise, change, suggestions: standard,
    review: previous && { previous, undo: () => change(previous) },
    choose: (preset: Preset) => change({ preset, process: preset.settings }),
    reset: () => change(defaults(setup)),
  };
}

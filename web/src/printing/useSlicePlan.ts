import { useEffect, useRef, useState } from "react";
import { ask, Trouble } from "../api/client";
import { said } from "../state";
import { standard, type Preset, type Process, type ProcessOption } from "./SliceSettings";

export type PlateCheck = { contact_mm2: number; steep_overhang_mm2: number };

type Setup = {
  design: string; number: number; printer: string; slicer: string; nozzle?: number | undefined;
  material: string; filament_profile: string | undefined; plate_type: string | undefined;
  supports: boolean | undefined; brim: boolean | undefined;
};
type Advice = { checks?: { plates: PlateCheck[] }; use: string; reason: string; settings: Record<string, string> };

export type AdviceProvider = "codex" | "claude-code" | "open-maker";

export async function requestAdvice<T>(body: object, signal: AbortSignal, provider?: AdviceProvider) {
  const send = (settings: object) => ask<T>("/api/printing/advice", settings, signal);
  const request = { ...body, advice_provider: provider ?? "api-key" };
  try {
    return await send(request);
  } catch (error) {
    if (signal.aborted || !(error instanceof Trouble) || error.code !== "confirm_advice") throw error;
    const { provider: challenged, confirm_cli } = error.fields ?? {};
    // Only a click naming this provider authorises one check of this exact setup.
    if (!provider || provider === "open-maker" || challenged !== provider || typeof confirm_cli !== "string" || !confirm_cli) throw error;
    return send({ ...request, confirm_cli });
  }
}

type Plan = { preset: Preset; process: Process; supports: boolean | undefined; brim: boolean | undefined };

export function useSlicePlan(active: boolean, setup: Setup, options?: ProcessOption[], provider?: AdviceProvider) {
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
  const [context, setContext] = useState({ key, provider });
  const [manual, setManual] = useState(false);
  const [advice, setAdvice] = useState<{ layout: unknown; reason: string; plates?: PlateCheck[] | undefined }>();
  const edit = useRef<AbortController | undefined>(undefined);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");
  const changed = context.key !== key || context.provider !== provider;
  if (changed) {
    setContext({ key, provider });
    if (context.key !== key || !manual) {
      setPlan(defaults);
      setManual(false);
      setAdvice(undefined);
    }
    setProblem("");
  }
  useEffect(() => () => { edit.current?.abort(); }, [active, key, provider]);
  if (pending && (!active || changed)) setPending(false);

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
      const request = { ...setup, plate, layout, supports: plan.supports, brim: plan.brim, process: plan.process.overrides };
      const advice = await requestAdvice<Advice>(request, controller.signal, provider);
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

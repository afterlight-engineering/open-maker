import { useEffect, useRef, useState } from "react";
import type { Process, ProcessOption } from "./SliceSettings";
import type { LayoutAction, usePlateEditor } from "./usePlates";

type SettingsEdit = { supports?: boolean; brim?: boolean; process?: Record<string, number | string> };
export type SetupEdit = { slice: "selected" | "all" } | { nozzle: number } | { layout: LayoutAction } | SettingsEdit;
export interface ChatSetup {
  working: boolean;
  request: { design: string; number: number; edit: SetupEdit };
  done: (failed: boolean) => void;
}

interface Panel {
  design: string;
  version: number;
  active: boolean;
  step: string;
  slicers: unknown[] | undefined;
  native: boolean;
  target: string;
  choosing: boolean;
  nozzles: number[] | undefined;
  nozzle: number | undefined;
  setNozzle: (size: number) => void;
  options: ProcessOption[] | undefined;
  layoutPlates: ReturnType<typeof usePlateEditor>;
  sliceBlocked: boolean;
  plan: {
    process: Process;
    change: (next: { process: Process; supports?: boolean; brim?: boolean }) => void;
  };
  slice: (all: boolean) => boolean;
  changeSetup: () => void;
  changeSettings: () => void;
}

// The tool checked the adapter's schema. Here the selected nozzle can narrow it further.
function changeSettings(edit: SettingsEdit, panel: Panel) {
  const process = { ...panel.plan.process };
  for (const [key, value] of Object.entries(edit.process ?? {})) {
    const field = panel.options?.find((one) => one.key === key);
    if (!field || ("choices" in field ? !Object.hasOwn(field.choices, value)
      : typeof value !== "number" || value < field.min || value > field.max)) {
      return "The requested settings don’t fit this profile. Check the nozzle and slice settings.";
    }
    if (key === "layer_height" || key === "wall_loops" || key === "sparse_infill_density") process[key] = Number(value);
    else process.overrides = { ...process.overrides, [key]: value };
  }
  panel.plan.change({ ...edit, process });
  panel.changeSettings();
  return "";
}

// Multiple tool calls can arrive in one frame. Let each edit settle before the next uses its profile or placement.
export function useChatSetup(chat: ChatSetup | undefined, panel: Panel) {
  const [problem, setProblem] = useState<{ message: string; context: string }>();
  const context = JSON.stringify([panel.step, panel.target, panel.nozzle, panel.native, panel.plan.process]);
  if (problem && problem.context !== context) setProblem(undefined);
  const handled = useRef<ChatSetup["request"] | undefined>(undefined);
  useEffect(() => {
    if (!chat || handled.current === chat.request || !panel.active || !panel.slicers || panel.choosing) return;
    const { request, done } = chat;
    const { edit } = request;
    // Stop can still arrive while the reply is streaming, even with a ready plate.
    if ("slice" in edit && chat.working) return;
    if (request.design !== panel.design || request.number !== panel.version) return;
    const finish = (error: string) => {
      handled.current = request;
      setProblem(error ? { message: error, context } : undefined);
      done(!!error);
    };
    if (panel.step === "slicing") return finish("Wait for slicing to finish before changing this setup.");
    if (!panel.native) return finish("Choose OrcaSlicer or Bambu Studio to edit this setup in chat.");
    if (!panel.target) return;
    if ("nozzle" in edit) {
      if (!panel.nozzles?.includes(edit.nozzle)) return finish("That nozzle isn’t available for the selected printer.");
      if (edit.nozzle !== panel.nozzle) panel.setNozzle(edit.nozzle);
      panel.changeSetup();
      return finish("");
    }
    if (panel.sliceBlocked || !panel.options || panel.layoutPlates.loading) return;
    if ("layout" in edit) {
      if (!panel.layoutPlates.arrangement?.placements[0]?.size) return finish("Check the selected profile and plate before editing.");
      panel.changeSetup();
      return finish(panel.layoutPlates.applyAction(edit.layout) ?? "");
    }
    if (!panel.layoutPlates.selected) return finish("Check the selected profile and plate before editing.");
    if ("slice" in edit) {
      if (panel.layoutPlates.problem) return finish(panel.layoutPlates.problem);
      const started = panel.slice(edit.slice === "all");
      return finish(started ? "" : "Check the printer, filament and layout before slicing.");
    }
    finish(changeSettings(edit, panel));
  });
  return problem?.message;
}

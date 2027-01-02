import { useEffect, useRef, useState } from "react";
import { Icon } from "../components/Icon";
import { providerNames } from "./SliceAdvice";
import type { SliceFile } from "./SliceDownload";
import type { Slice } from "./usePrinting";
import { requestAdvice, type AdviceProvider } from "./useSlicePlan";

type File = Slice & SliceFile;
type Note = { id: string; pending?: boolean; text?: string; failed?: boolean };

export function useFileCheck(file: File | undefined, provider?: AdviceProvider) {
  const [note, setNote] = useState<Note>();
  const [previous, setPrevious] = useState(provider);
  if (previous !== provider) {
    setPrevious(provider);
    setNote(undefined);
  }
  const current = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => current.current?.abort(), [provider]);
  // Start only from an explicit slice or review action. Opening Preview never sends data.
  async function review(slice: File) {
    if (!slice.readback) return;
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    const id = slice.bundle?.id ?? slice.job;
    const request = slice.bundle ? { batch: id } : { job: id };
    setNote({ id, pending: true });
    try {
      const { note } = await requestAdvice<{ note: string }>(request, controller.signal, provider);
      if (!controller.signal.aborted) setNote({ id, text: note });
    } catch {
      if (!controller.signal.aborted) setNote({ id, failed: true });
    }
  }
  const id = file?.bundle?.id ?? file?.job;
  return { review, note: note?.id === id ? note : undefined };
}

const fields = [
  ["layer_height", "Layer height", " mm"], ["wall_loops", "Walls", ""], ["sparse_infill_density", "Infill", "%"],
] as const;

export function FileCheck({ slice, note, retry, provider }: {
  slice: File; note: Note | undefined; retry: (() => void) | undefined; provider: AdviceProvider | undefined;
}) {
  const report = slice.readback;
  if (!report) return null;
  const { status, settings, issues } = report;
  const problems: Record<string, string> = {
    enable_support: "The file’s support setting differs from the one requested.",
    support_setting_missing: "Couldn’t verify the support setting.",
    support_paths_missing: "Supports were enabled, but no support extrusion was identified. Check the overhangs in Preview.",
    support_paths_unknown: "Couldn’t verify the support paths.",
    unexpected_support: "Support paths were found with supports turned off.",
    layer_count: `Expected ${slice.layers} layers, found ${report.layers}.`,
    layer_spacing: `Measured ${report.layer_step_mm} mm between layers. Check the layer height.`,
    too_large: "This file is too large to compare it with the settings.",
    settings_missing: "Some settings couldn’t be compared.",
    layers_missing: "No layer markers found.",
    spacing_unknown: "Couldn’t confirm a uniform layer height.",
    extrusion_missing: `Extrusion detected on ${report.extruding_layers} of ${report.layers} layers.`,
  };
  return <div className="file-check">
    <details className="slice-warning" open={status !== "match"}>
      <summary>
        <span className={status === "mismatch" ? "red" : undefined}>
          {status === "match" ? "G-code settings match" : status === "mismatch" ? "G-code differs from settings" : "G-code partly verified"}
        </span>
        <Icon name="down" size="small" />
      </summary>
      {fields.map(([key, label, unit]) => {
        const expected = slice.process?.[key];
        const actual = settings[key];
        if (actual === undefined) return null;
        return <p key={key}>{issues.includes(key)
          ? `${label} · requested ${expected}${unit}, file ${actual}${unit}`
          : `${label} · ${actual}${unit}`}</p>;
      })}
      {report.first_layer_mm !== undefined && <p>First layer · {report.first_layer_mm} mm</p>}
      {report.layer_step_mm !== undefined && <p>Measured layer spacing · {report.layer_step_mm} mm</p>}
      {issues.map(key => problems[key] && <p key={key}>{problems[key]}</p>)}
      <p>Walls and infill come from the file’s settings. These checks can’t predict print success.</p>
    </details>
    {note?.pending ? <p role="status">Checking the G-code summary with {provider ? providerNames[provider] : "AI"}…</p>
      : note?.text ? <p><b>{slice.bundle ? "AI review of all plates" : "AI review"}</b> · {note.text}</p>
      : <>
        {note?.failed && <p role="status">AI review unavailable. The local checks are shown above.</p>}
        {retry && <button type="button" className="link" onClick={retry}>
          Review {slice.bundle ? "all plate summaries" : "G-code summary"} with {provider ? providerNames[provider] : "AI"}
        </button>}
      </>}
  </div>;
}

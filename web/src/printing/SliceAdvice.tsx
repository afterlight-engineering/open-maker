import { useSlicers } from "./usePrinting";
import type { AdviceProvider } from "./useSlicePlan";

export const providerNames = { "open-maker": "Open Maker", codex: "Codex", "claude-code": "Claude Code" };

export function SliceAdvice({ provider, final = false }: { provider: AdviceProvider; final?: boolean }) {
  return <details className="slice-sharing hint">
    <summary>Send measurements and print setup to your signed-in {providerNames[provider]} account{final ? " to check settings and review the G-code summary." : " for this check."}</summary>
    <p>This includes part sizes and counts, bed contact, overhangs, support and brim checks, printer model, nozzle, material types and compatible settings. {final && "After slicing, a second check shares exported settings, layer measurements and warning counts. "}Your design file, chat and raw G-code stay local.</p>
  </details>;
}

export function SliceCheck({ provider, reviewing, status, toggle }: {
  provider: AdviceProvider | undefined; reviewing: boolean; status: string | undefined; toggle: () => void;
}) {
  const { slicers, problem } = useSlicers();
  if (!reviewing && !slicers?.some(one => one.native)) {
    if (problem) return <p className="hint">Check your slicer in Prepare before asking AI.</p>;
    return slicers ? <p className="hint">AI settings need OrcaSlicer or Bambu Studio. Set one up in Prepare.</p> : null;
  }
  return <div className="design-slice-check">
    {provider && !reviewing && <SliceAdvice provider={provider} />}
    <button type="button" className="link" aria-expanded={reviewing} onClick={toggle}>
      {reviewing ? "Hide slice settings" : `Check slice settings with ${provider ? providerNames[provider] : "AI"}`}
    </button>
    {reviewing && <p className="hint" role="status">{status || "Checking the printer setup…"}</p>}
  </div>;
}

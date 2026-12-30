import { useSlicers } from "./usePrinting";
import type { AdviceCli } from "./useSlicePlan";

export const cliNames = { codex: "Codex", "claude-code": "Claude Code" };

export function SliceAdvice({ cli, final = false }: { cli: AdviceCli; final?: boolean }) {
  return <details className="slice-sharing hint">
    <summary>Send measurements and print setup to your signed-in {cliNames[cli]} account{final ? " to check settings and review the G-code summary." : " for this check."}</summary>
    <p>This includes part sizes and counts, bed contact, overhangs, support and brim checks, printer model, nozzle, material types and compatible settings. {final && "After slicing, a second check shares exported settings, layer measurements and warning counts. "}Your design file, chat and raw G-code stay local.</p>
  </details>;
}

export function SliceCheck({ cli, reviewing, status, toggle }: {
  cli: AdviceCli | undefined; reviewing: boolean; status: string | undefined; toggle: () => void;
}) {
  const { slicers, problem } = useSlicers();
  if (!reviewing && !slicers?.some(one => one.native)) {
    if (problem) return <p className="hint">Check your slicer in Prepare before asking AI.</p>;
    return slicers ? <p className="hint">AI settings need OrcaSlicer or Bambu Studio. Set one up in Prepare.</p> : null;
  }
  return <div className="design-slice-check">
    {cli && !reviewing && <SliceAdvice cli={cli} />}
    <button type="button" className="link" aria-expanded={reviewing} onClick={toggle}>
      {reviewing ? "Hide slice settings" : `Check slice settings with ${cli ? cliNames[cli] : "AI"}`}
    </button>
    {reviewing && <p className="hint" role="status">{status || "Checking the printer setup…"}</p>}
  </div>;
}

import type { AdviceCli } from "./useSlicePlan";

export const cliNames = { codex: "Codex", "claude-code": "Claude Code" };

export function SliceAdvice({ cli, final = false }: { cli: AdviceCli; final?: boolean }) {
  return <details className="slice-sharing hint">
    <summary>Send measurements and print setup to your signed-in {cliNames[cli]} account{final ? " to check settings and review the G-code summary." : " for this check."}</summary>
    <p>This includes part sizes and counts, bed contact, overhangs, support and brim checks, printer model, nozzle, material types and compatible settings. {final && "After slicing, a second check shares exported settings, layer measurements and warning counts. "}Your design file, chat and raw G-code stay local.</p>
  </details>;
}

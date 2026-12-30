import type { AdviceCli } from "./useSlicePlan";

export const cliNames = { codex: "Codex", "claude-code": "Claude Code" };

export function SliceAdvice({ cli }: { cli: AdviceCli }) {
  return <details className="slice-sharing hint">
    <summary>Send measurements and print setup to your signed-in {cliNames[cli]} account for this check.</summary>
    <p>This includes part sizes and counts, bed contact, overhangs, support and brim checks, printer model, nozzle, material types and compatible settings. The check excludes your design file, chat and G-code.</p>
  </details>;
}

import { useState } from "react";
import { ask } from "../api/client";

type Check = {
  id: string; roles: string[]; part?: string; metric: string; value: number; unit: string;
  min?: number; max?: number; axis?: string; edge?: number; u?: number; v?: number; x?: number; y?: number;
};
type Amounts = { seconds: number | null; grams: number | null };
type Plate = Amounts & {
  plate: number; parts: string[]; supports: boolean; warnings: number; layer_mm?: number; delta: Amounts | null;
};
type Estimate = { state: "missing" | "stale" } | {
  state: "recorded"; printer: string; material: string; filament?: string; slicer: string; version: string; total: number; plates: Plate[];
};
type Report = { format: number; design: string; revision: number } & ({ state: "missing" } | {
  state: "current"; parent: number; source: string; corrected: boolean; sliders: { name: string; proposed: number; saved: number }[];
  checks: Check[]; make: Estimate; trials?: { width_mm: number; volume_mm3: number }[];
});

function measurement(c: Check) {
  const label = c.metric === "section" ? `${c.axis?.toUpperCase()} edge ${c.edge} at (${c.u}, ${c.v}) mm`
    : c.metric === "clear_diameter_z" ? `Z clearance at (${c.x}, ${c.y}) mm`
    : c.metric === "part_count" ? "Count" : c.metric.slice(-1).toUpperCase() + " span";
  const limits = c.min === c.max ? c.min : c.min === undefined ? `≤ ${c.max}` : c.max === undefined ? `≥ ${c.min}` : `${c.min} to ${c.max}`;
  return `${c.part ? c.part + " · " : ""}${label} · ${+c.value.toPrecision(8)} ${c.unit} (target ${limits} ${c.unit})`;
}

const amounts = ({ seconds, grams }: Amounts) =>
  (seconds === null ? "Time unknown" : `${seconds} s`) + " · " + (grams === null ? "Material unknown" : `${grams} g`);

function Make({ estimate }: { estimate: Estimate }) {
  if (estimate.state !== "recorded") return <p>{estimate.state === "stale" ? "Slice changed or expired." : "No matching slice."} Slice this version to estimate time and material.</p>;
  return <>
    <p>Recorded estimate · {estimate.slicer} {estimate.version} · {estimate.printer} · {estimate.filament || estimate.material}</p>
    {estimate.plates.map((p) => <div key={p.plate}>
      <p>Plate {p.plate} of {estimate.total} {p.parts.join(", ")} · {amounts(p)} · Supports {p.supports ? "on" : "off"}</p>
      {p.layer_mm != null && <p>Layer height {p.layer_mm} mm</p>}
      {p.warnings > 0 && <p>Check {p.warnings} slicer warnings before printing.</p>}
      {p.delta && <p>Supports on minus off · {amounts(p.delta)}</p>}
    </div>)}
    <p>Check your current profile and settings before printing.</p>
  </>;
}

/** Mounted only for a settled version. A reply to a closed or replaced view cannot update its successor. */
export function DesignReview({ design, shown }: { design: string; shown: number }) {
  const [view, setView] = useState<Report | "loading" | "failed" | null>(null);
  async function review() {
    setView("loading");
    try {
      const result = await ask<Report>("/api/verified-review", { design, shown });
      setView(result.format === 1 && result.design === design && result.revision === shown ? result : "failed");
    } catch {
      setView("failed");
    }
  }
  return <div className="ai">
    <button className="link" type="button" disabled={view === "loading"} onClick={() => view && view !== "failed" ? setView(null) : void review()}>
      {view === "loading" ? "Checking saved mesh…" : view && view !== "failed" ? "Close review" : "Review saved design"}
    </button>
    {view === "failed" ? <p role="alert">Couldn’t verify this version. Refresh and check for unsaved changes.</p>
      : view && view !== "loading" && (view.state === "missing" ? <p>No verified edit on version {shown}.</p> :
        <div className="text">
          <b>Design · Version {view.parent} → {shown}</b>
          <p>{view.source}</p>
          <b>Adjust</b>
          <ul>{view.sliders.map((s) => <li key={s.name}>{s.name} · {s.proposed !== s.saved && <>proposed {s.proposed} mm · </>}saved {s.saved} mm</li>)}</ul>
          {view.corrected && <p>The first proposal needed a correction.</p>}
          {!!view.trials?.length && <details><summary>Compared mesh volumes</summary>
            <ul>{view.trials.map((t) => <li key={t.width_mm}>{t.width_mm} mm wide · {+t.volume_mm3.toPrecision(8)} mm³</li>)}</ul>
            <p>These trials measure solid volume. Infill and supports affect printed weight.</p>
          </details>}
          <b>Verify · {view.checks.length} passed on the saved mesh</b>
          <ul>{view.checks.map((c) => <li key={c.id}>{c.roles.includes("protected") && <strong>Protected · </strong>}{measurement(c)}</li>)}</ul>
          <p>These checks cover the measured features only. Physical fit is untested.</p>
          <b>Make</b>
          <Make estimate={view.make} />
        </div>)}
  </div>;
}

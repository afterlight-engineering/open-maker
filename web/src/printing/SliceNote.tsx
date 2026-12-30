import type { PlateCheck } from "./useSlicePlan";

export interface SliceActivity {
  busy: boolean;
  opening?: { job: string | undefined; colour: string; nozzle: number | undefined } | undefined;
  status: string;
  setup: string;
  values: string;
  reason: string | undefined;
  plates: PlateCheck[] | undefined;
}

/** The current slice is local UI state. Keep it out of the design conversation sent to the provider. */
export function SliceNote({ activity }: { activity: SliceActivity }) {
  const { status, busy, setup, values, reason, plates } = activity;
  return <div className="ai slice-note">
    <p className="note">{setup}</p>
    <p>{busy && <span className="dots" aria-hidden="true"><i /><i /><i /></span>}{status}</p>
    {values && <p className="note">{values}</p>}
    {reason && <p>{reason}</p>}
    {plates?.length ? <div className="how">
      <details>
        <summary>Design checks</summary>
        <ul>{plates.map((plate, index) => <li key={index}>
          Plate {index + 1} · {plate.contact_mm2} mm² bed contact · {plate.steep_overhang_mm2} mm² steep overhangs
        </li>)}</ul>
      </details>
    </div> : null}
  </div>;
}

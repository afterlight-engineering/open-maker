import type { Changes } from "./live";

/** Only while something differs from the version: back to it, or a new one with all of it. */
export function Unsaved({ changes, saving, onSave }: { changes: Changes; saving: boolean; onSave: () => void }) {
  if (!changes.unsaved) return null;
  return (
    <span className="unsaved" role="group" aria-label="Not saved yet">
      <button type="button" className="done" disabled={saving} data-hint="Back to the saved version" onClick={changes.reset}>Reset</button>
      <button type="button" className="strong" disabled={saving} data-hint="Make a version of it" onClick={onSave}>Save</button>
    </span>
  );
}

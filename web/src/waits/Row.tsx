import { Sent } from "../bring";
import { Icon } from "../components/Icon";
import type { Waits } from "./useWaits";
import "./waits.css";

/** At the end of the talk: what waits, a little quieter than what was sent. */
export function Row({ ones, says, onNow, onAway, onChange }: Pick<Waits, "ones" | "says" | "onNow" | "onAway"> & { onChange: (key: string) => void }) {
  if (!ones.length) return null;
  return (
    <div className="waits" role="group" aria-label="What waits">
      {ones.map(({ key, text, files }) => (
        <div key={key} className="later">
          <button type="button" data-hint="Back into the box, to change it" onClick={() => onChange(key)}><Sent files={files} design={null} />{text}</button>
          <button type="button" className="away" aria-label="Take it away" data-hint="Take it away" onClick={() => onAway(key)}><Icon name="close" size="small" /></button>
        </div>
      ))}
      <p role="status">{says}{onNow ? <button type="button" className="done" onClick={onNow}>Send now</button> : null}</p>
    </div>
  );
}

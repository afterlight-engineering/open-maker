import { Along } from "../bring";
import { Icon } from "../components/Icon";
import type { Waiting } from "./store";
import type { Waits } from "./useWaits";
import "./waits.css";

export const Elsewhere = ({ title, open }: NonNullable<Waits["elsewhere"]>) => <p className="under-box">A message waits for “{title}”. It goes when you <button type="button" className="link" onClick={open}>open it</button>.</p>;

type RowProps = Pick<Waits, "ones" | "says" | "onNow" | "onAway"> & { onChange: (key: string) => void };

/** At the end of the talk: what waits, a little quieter than what was sent. First what somebody has to press for, then what goes by itself. */
export function Row({ ones, says, onNow, onAway, onChange }: RowProps) {
  const [held, free] = [ones.filter((one) => one.held), ones.filter((one) => !one.held)];
  if (!ones.length) return null;
  const now = onNow ? <button type="button" className="done" onClick={onNow}>Send now</button> : null;
  const those = (some: Waiting[]) => some.map(({ key, text, files }) => (
    <div key={key} className="later">
      <button type="button" data-hint="Back into the box, to change it" onClick={() => onChange(key)}><Along files={files} />{text}</button>
      <button type="button" className="away" aria-label="Take it away" data-hint="Take it away" onClick={() => onAway(key)}><Icon name="close" size="small" /></button>
    </div>
  ));
  return (
    <div className="waits" role="group" aria-label="What waits">
      {those(held)}
      {held.length ? <p role="status">Not sent yet{free.length ? null : now}</p> : null}
      {those(free)}
      {free.length ? <p role="status">{says}{now}</p> : null}
    </div>
  );
}

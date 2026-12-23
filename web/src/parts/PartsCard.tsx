import type { CSSProperties } from "react";
import type { CheckRow } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { measures } from "../lib/words";
import type { Parts } from "./useParts";
import "./parts.css";

/** Which parts there are, and what one can do with them. It stands beside the design, and folds away to one word. */
export function PartsCard({ parts, left, below }: { parts: Parts; left: number; below: boolean }) {
  const { list, about, fresh, hidden, lit, apart, open, bent, joints } = parts;
  const style = { left } as CSSProperties;
  if (parts.folded) {
    return (
      <button type="button" className="card pill parts-pill" data-below={below || undefined} style={style} onClick={() => parts.fold(false)}>
        <Icon name="parts" /> {list.length} parts
      </button>
    );
  }
  const comesApart = about?.parts.some((part) => part.move.some((side) => side !== 0));
  return (
    <section className="card parts" aria-label="Parts" data-many={list.length > MANY || undefined} data-below={below || undefined} style={style}>
      <div className="head">
        <b>Parts</b>
        <IconButton icon="unfold" label="Fold the parts away" onClick={() => parts.fold(true)} />
      </div>
      <ul>
        {list.map((part, at) => (
          <li key={part.name} data-hidden={hidden.has(at) || undefined}>
            <button type="button" className="its-name" aria-pressed={lit === at} title={`${measures(part.size_mm)}. ${lit === at ? "Show all of them alike again" : "Light it up"}`} onClick={() => parts.light(at)}>
              <b>{part.name}</b>
              <span>{measures(part.size_mm)}</span>
            </button>
            {about?.parts[at]?.opens ? <button type="button" className="text-button" aria-label={`${open.has(at) ? "Close" : "Open"} ${part.name}`} disabled={hidden.has(at)} onClick={() => parts.lift(at)}>{open.has(at) ? "Close" : "Open"}</button> : null}
            <button type="button" className="icon-button" aria-label={`Show ${part.name}`} aria-pressed={!hidden.has(at)} title={hidden.has(at) ? "Show it" : "Hide it"} onClick={() => parts.hide(at)}>
              <Icon name={hidden.has(at) ? "hidden" : "view"} />
            </button>
          </li>
        ))}
      </ul>
      {comesApart ? (
        <div className="pull">
          <span aria-hidden="true">Together</span>
          <span className="slide" style={{ "--at": apart } as CSSProperties}>
            <i />
            <input type="range" min={0} max={100} value={Math.round(apart * 100)} aria-label="Pull the parts apart" aria-valuetext={apart === 0 ? "Together" : apart === 1 ? "Apart" : `${Math.round(apart * 100)} percent apart`} onChange={(event) => parts.pull(Number(event.target.value) / 100)} />
          </span>
          <span aria-hidden="true">Apart</span>
        </div>
      ) : null}
      {joints.length ? (
        <div role="group" aria-label="Bend it" className="bend">
          <p><b>Bend it</b> {bent.some((one, at) => one !== (list[at]!.bends?.at ?? 0)) ? <button type="button" className="link" onClick={parts.unbend}>Back to how it stood</button> : null}</p>
          {joints.map(({ at, bends }) => (
            <label key={at} className="joint">
              <span>{bends.label}</span>
              <b>{Math.round(bent[at]!)}°</b>
              <span className="slide" style={{ "--at": (bent[at]! - bends.from) / (bends.to - bends.from) } as CSSProperties}>
                <i />
                <input type="range" min={bends.from} max={bends.to} step={1} value={bent[at]} aria-label={bends.label} aria-valuetext={`${Math.round(bent[at]!)} degrees`} onChange={(event) => parts.bend(at, Number(event.target.value))} />
              </span>
            </label>
          ))}
        </div>
      ) : null}
      <Fit rows={fresh ? (about?.together ?? []) : []} />
    </section>
  );
}

const MOST = 3;
/** With more parts than this, each gets a line and no more. */
const MANY = 6;

/** Whether they go together. What is good of many is said in one sentence, and only what isn't is told one by one. */
function Fit({ rows }: { rows: CheckRow[] }) {
  const wrong = rows.filter((row) => row.status === "look");
  const told = rows.length === 1 ? rows : wrong.slice(0, MOST);
  return (
    <div className="fit" aria-live="polite">
      {told.map((row) => (
        <p key={row.id} data-look={row.status === "look" || undefined}>
          <Icon name={row.status === "look" ? "look" : "good"} size="small" />
          <span><b>{row.label}.</b> {row.says}</span>
        </p>
      ))}
      {rows.length > 1 && wrong.length === 0 ? <p><Icon name="good" size="small" /> <span>They all go together well.</span></p> : null}
      {wrong.length > MOST ? <p><i /> <span>And {wrong.length - MOST} more. “Will it print?” tells all of them.</span></p> : null}
    </div>
  );
}

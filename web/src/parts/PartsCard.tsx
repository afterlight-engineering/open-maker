import { useState, type CSSProperties, type ReactNode } from "react";
import type { CheckRow, Version } from "../api/types";
import { percentOf } from "../byhand/edits";
import { Icon, IconButton } from "../components/Icon";
import { sample, type Paint } from "../filaments/look";
import { onRelease } from "../lib/release";
import { measures } from "../lib/words";
import { letGo, usePercent } from "../live/live";
import type { Parts } from "./useParts";
import "./parts.css";

export interface PartsCardProps {
  parts: Parts;
  /** The version that they are of. While all of it is being made larger, so is each of them. */
  of?: Version | null | undefined;
  left: number;
  below: boolean;
  /** Reset and Save, when they stand nowhere else. */
  unsaved?: ReactNode;
  rests?: boolean;
  colour: Paint;
  /** What one sets for the colour of one part (filaments/Colour.tsx). */
  colouring?: ((part: string, onPicking: (open: boolean) => void) => ReactNode) | undefined;
  onPicking?: (open: boolean) => void;
}

const nothing = () => {};
const seen = (row: HTMLElement | null) => row?.scrollIntoView?.({ block: "nearest" });

/** Which parts there are, and what one can do with them. It stands beside the design, and folds away to one word. */
export function PartsCard({ parts, of = null, left, below, unsaved, rests, colour, colouring, onPicking = nothing }: PartsCardProps) {
  const [painting, setPainting] = useState<string | null>(null);
  const { list, about, fresh, hidden, lit, apart, open, bent, joints } = parts;
  const style = { left } as CSSProperties;
  const larger = usePercent(of) / percentOf(of?.edits);
  const its = (sides: readonly number[]) => measures(sides.map((side) => side * larger));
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
        {unsaved}
        <IconButton icon="unfold" label="Fold the parts away" onClick={() => parts.fold(true)} />
      </div>
      <ul>
        {list.map((part, at) => (
          <li key={part.name} ref={painting === part.name ? seen : undefined} data-hidden={hidden.has(at) || undefined}>
            {colouring ? (
              <button type="button" className="icon-button" aria-label={`Colour of ${part.name}`} data-hint={painting === part.name ? undefined : "Its colour"} data-more="Choose the filament for this part alone" aria-expanded={painting === part.name} onClick={() => setPainting(painting === part.name ? null : part.name)}>
                <i className="sample" style={{ background: sample(colour.parts?.[part.name] ?? colour) }} />
              </button>
            ) : null}
            <button type="button" className="its-name" aria-pressed={lit === at} data-hint={`${its(part.size_mm)}. ${lit === at ? "Show all of them alike again" : "Light it up"}`} onClick={() => parts.light(at)}>
              <b>{part.name}</b>
              <span>{its(part.size_mm)}</span>
            </button>
            {about?.parts[at]?.opens ? <button type="button" className="text-button" aria-label={`${open.has(at) ? "Close" : "Open"} ${part.name}`} disabled={hidden.has(at)} onClick={() => parts.lift(at)}>{open.has(at) ? "Close" : "Open"}</button> : null}
            <button type="button" className="icon-button" aria-label={`Show ${part.name}`} aria-pressed={!hidden.has(at)} data-hint={hidden.has(at) ? "Show it" : "Hide it"} data-more={hidden.has(at) ? undefined : "To see what’s behind it. Your download still has it"} onClick={() => parts.hide(at)}>
              <Icon name={hidden.has(at) ? "hidden" : "view"} />
            </button>
            {painting === part.name ? colouring?.(part.name, onPicking) : null}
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
          <p><b>Bend it</b></p>
          {joints.map(({ at, bends }) => (
            <label key={at} className="joint">
              <span>{bends.label}</span>
              <b>{Math.round(bent[at]!)}°</b>
              <span className="slide" style={{ "--at": (bent[at]! - bends.from) / (bends.to - bends.from) } as CSSProperties}>
                <i />
                <input type="range" min={bends.from} max={bends.to} step={1} value={bent[at]} aria-label={bends.label} aria-valuetext={`${Math.round(bent[at]!)} degrees`} disabled={rests} onChange={(event) => parts.bend(at, Number(event.target.value))} onPointerDown={() => onRelease(letGo)} onKeyUp={letGo} onBlur={letGo} />
              </span>
            </label>
          ))}
        </div>
      ) : null}
      <Fit rows={fresh && larger === 1 ? (about?.together ?? []) : []} />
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

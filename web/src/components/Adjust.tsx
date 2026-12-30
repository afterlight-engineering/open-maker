import { useState, type CSSProperties, type ReactNode } from "react";
import { useHosted } from "../lib/hosted";
import type { CheckRow, Version } from "../api/types";
import { ENDS, SIZE } from "../byhand/edits";
import { measures, unitOf } from "../lib/words";
import { goAway, madeByHand, useSizes } from "../live/live";
import { HostedSlicing } from "../printing/SlicerGuide";
import { Checks } from "./Checks";
import { Icon, IconButton } from "./Icon";
import { digits, SizeSlider } from "./SizeSlider";

interface AdjustProps {
  version: Version;
  /** Somebody else is changing the design, and what is said about it. Meanwhile everything here rests. */
  rests: string | null;
  /** What was changed by hand is being saved. */
  saving: boolean;
  /** Reset and Save, while there is something to save. */
  unsaved: ReactNode;
  /** What one sets for its colour (filaments/Colour.tsx). */
  colour: ReactNode;
  sliceReview?: ReactNode;
  checks: CheckRow[] | null;
  /** These are about another printer. The new ones are on their way. */
  old?: boolean | undefined;
  /** The printer that it is measured against. */
  printer?: ReactNode;
  /** Whether "Will it print?" is open: 0 is no, and a number that goes up brings it into view. */
  checking: number;
  onChecking: (open: boolean) => void;
  onCheck: () => void;
  onFix: (message: string) => void;
  onProgram: () => void;
  onFold: () => void;
}

/** What one sets by hand. */
export function Adjust({ version, rests, saving, unsaved, colour, sliceReview, checks, old, printer, checking, onChecking, onCheck, onFix, onProgram, onFold }: AdjustProps) {
  const hosted = useHosted();
  const held = useSizes(version);
  const changed = useChanged(version);
  const sizes = Object.entries(version.schema);
  const busy = rests !== null;
  const fixed = busy || saving || !version.ours;
  const moving = held.sizes !== version.sizes;
  return (
    <section className="card adjust" aria-label="Adjust" data-rests={busy || undefined}>
      <div className="head">
        <b>Adjust</b>
        <span className="rests" role="status">{rests ? <><span className="dots" aria-hidden="true"><i /><i /><i /></span>{rests}</> : null}</span>
        {unsaved}
        <IconButton icon="unfold" label="Fold Adjust away" onClick={onFold} />
      </div>
      <div className="body" onPointerLeave={goAway}>
        <div className="sizes" style={{ "--digits": digits([{ ...SIZE, value: held.percent, max: Math.max(SIZE.max, held.percent) }, ...sizes.map(([, size]) => size)]) } as CSSProperties}>
          <div key={`${version.design} all of it`} className="one-size">
            <SizeSlider label="Size" unit="%" size={SIZE} ends={ENDS} value={held.percent} disabled={fixed} onMove={held.grow} onDone={held.grown} />
            {held.percent === SIZE.value ? null : <p className="hint">Holes for screws or bulbs {held.percent > SIZE.value ? "grew" : "shrank"} too.</p>}
          </div>
          {sizes.map(([name, size]) => (
            <div key={`${version.design}-${name}`} className="one-size" {...(busy ? {} : held.near(name))}>
              {changed.names.includes(name) ? <i key={changed.number} className="was-changed" /> : null}
              <SizeSlider label={size.label} unit={unitOf(size.label)} size={size} value={held.sizes[name] ?? size.value} disabled={fixed} onMove={(value) => held.move(name, value)} onDone={(value) => held.done(name, value)} />
            </div>
          ))}
        </div>
        {version.ours ? null : <p className="hint">This design’s program was not written in this Open Maker, so it isn’t run here. You can look at the design and save its files.</p>}
        {colour}
        <p className="whole blue">{measures(held.size_mm)}</p>
        {!hosted && !moving && !saving && !busy && !unsaved && sliceReview}
        <div className="at-foot">
          <button type="button" className="quiet-press" disabled={busy} aria-expanded={hosted ? checking > 0 : undefined} aria-controls={hosted ? "will-it-print" : "print-sidebar"} onClick={() => onChecking(!hosted || !checking)}>{hosted ? "Will it print?" : "Print"}</button>
          <button type="button" className="quiet-press" onClick={onProgram}><Icon name="code" /> View code</button>
        </div>
        {hosted && <HostedSlicing />}
        {hosted && checking ? <Checks asked={checking} rows={checks} old={old} moving={moving} busy={busy || saving} printer={printer} onCheck={onCheck} onAgain={() => onChecking(true)} onFix={onFix} /> : null}
      </div>
    </section>
  );
}

/** The sizes that came with this version and that nobody set here: they are shown for a moment. */
function useChanged(version: Version): { names: string[]; number: number } {
  const [seen, setSeen] = useState({ version, names: [] as string[] });
  if (seen.version === version) return { names: seen.names, number: version.number };
  const same = seen.version.design === version.design && !madeByHand(version);
  const names = same ? Object.keys(version.sizes).filter((name) => version.sizes[name] !== seen.version.sizes[name]) : [];
  setSeen({ version, names });
  return { names, number: version.number };
}

import { useState, type CSSProperties, type ReactNode } from "react";
import type { CheckRow, Size, SizeValue, Version } from "../api/types";
import { measures, unitOf } from "../lib/words";
import { goAway, madeByHand, useFinely, useSizes } from "../live/live";
import type { Takes } from "../bring/api";
import { Checks } from "./Checks";
import { Choices } from "./Choices";
import { Icon, IconButton } from "./Icon";
import { PhotoChoice } from "./PhotoChoice";
import { digits, SizeSlider } from "./SizeSlider";
import { TextSize } from "./TextSize";

/** A slider or a choice: its value is a number. */
const numeric = (size: Size) => size as Size & { value: number };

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
  checks: CheckRow[] | null;
  /** Whether "Will it print?" is open: 0 is no, and a number that goes up brings it into view. */
  checking: number;
  onChecking: (open: boolean) => void;
  onCheck: () => void;
  onFix: (message: string) => void;
  onProgram: () => void;
  onFold: () => void;
  /** What the server takes, for a photo that is added here. */
  takes?: Takes | undefined;
}

/**
 * Where the small picture of each choice that picks parts is: of the parts it brings, at the sizes last drawn finely. Those that
 * aren't saved yet go along, so the pictures follow a size such as Small or Large at once, and not while a hand is still moving it.
 */
export function picturesOf(version: Version, finely: Record<string, SizeValue>) {
  const held = Object.entries(finely).filter(([name, value]) => !version.schema[name]?.picks && value !== version.sizes[name]);
  const asked = held.length ? `?${new URLSearchParams(held.map(([name, value]) => [name, String(value)]))}` : "";
  return (name: string) => (at: number) => `/api/designs/${version.design}/${version.number}/choices/${name}/${at}.png${asked}`;
}

/** What one sets by hand. */
export function Adjust({ version, rests, saving, unsaved, colour, checks, checking, onChecking, onCheck, onFix, onProgram, onFold, takes }: AdjustProps) {
  const held = useSizes(version);
  const changed = useChanged(version);
  const sizes = Object.entries(version.schema);
  const busy = rests !== null;
  const moving = held.sizes !== version.sizes;
  const pictured = picturesOf(version, useFinely(version));
  return (
    <section className="card adjust" aria-label="Adjust" data-rests={busy || undefined}>
      <div className="head">
        <b>Adjust</b>
        <span className="rests" role="status">{rests ? <><span className="dots" aria-hidden="true"><i /><i /><i /></span>{rests}</> : null}</span>
        {unsaved}
        <IconButton icon="unfold" label="Fold Adjust away" onClick={onFold} />
      </div>
      <div className="body" onPointerLeave={goAway}>
        <div className="sizes" style={{ "--digits": digits(sizes.filter(([, size]) => !size.text).map(([, size]) => numeric(size))) } as CSSProperties}>
          {sizes.map(([name, size]) => (
            <div key={`${version.design}-${name}`} className="one-size" {...(busy ? {} : held.near(name))}>
              {changed.names.includes(name) ? <i key={changed.number} className="was-changed" /> : null}
              {size.lithophane ? (
                <PhotoChoice label={size.label} value={String(held.sizes[name] ?? size.value)} whose={{ design: version.design, number: version.number, photo: name }} takes={takes} disabled={busy || saving || !version.ours} onChoose={(value) => held.choose(name, value)} />
              ) : size.text ? (
                <TextSize label={size.label} value={String(held.sizes[name] ?? size.value)} longest={size.longest ?? 40} disabled={busy || saving || !version.ours} onWrite={(value) => held.choose(name, value)} />
              ) : size.choices ? (
                <Choices label={size.label} choices={size.choices} groups={size.groups} pictureOf={size.picks && version.ours ? pictured(name) : undefined} value={Number(held.sizes[name] ?? size.value)} disabled={busy || saving || !version.ours} onChoose={(value) => held.choose(name, value)} />
              ) : (
                <SizeSlider label={size.label} unit={unitOf(size.label)} size={numeric(size)} value={Number(held.sizes[name] ?? size.value)} disabled={busy || saving || !version.ours} onMove={(value) => held.move(name, value)} onDone={(value) => held.done(name, value)} />
              )}
            </div>
          ))}
        </div>
        {version.ours ? null : <p className="hint">This design’s program was not written in this Open Maker, so it isn’t run here. You can look at the design and save its files.</p>}
        {colour}
        <p className="whole blue">{measures(held.size_mm)}</p>
        <div className="at-foot">
          <button type="button" className="quiet-press" disabled={busy} aria-expanded={checking > 0} aria-controls="will-it-print" onClick={() => onChecking(!checking)}>Will it print?</button>
          <button type="button" className="quiet-press" onClick={onProgram}><Icon name="code" /> View code</button>
        </div>
        {checking ? <Checks asked={checking} rows={checks} moving={moving} busy={busy || saving} onCheck={onCheck} onAgain={() => onChecking(true)} onFix={onFix} /> : null}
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

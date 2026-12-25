import { useState, type CSSProperties, type ReactNode } from "react";
import type { CheckRow, Size, SizeValue, Version } from "../api/types";
import { measures, unitOf } from "../lib/words";
import { goAway, madeByHand, useFinely, useSizes } from "../live/live";
import type { Takes } from "../bring/api";
import { Checks } from "./Checks";
import { Choices, offeredAt } from "./Choices";
import { IconButton } from "./Icon";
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
  /** What the parts are printed in, as a few letters that change when that does (`paintedKey`): the pictures of the choices show it. */
  painted?: string | undefined;
}

/**
 * Where the small picture of each choice that picks parts is: of the parts it brings, at the sizes last drawn finely. Those that
 * aren't saved yet go along, so the pictures follow a size such as Small or Large at once, and not while a hand is still moving it.
 */
export function picturesOf(version: Version, finely: Record<string, SizeValue>, painted = "") {
  const held = Object.entries(finely).filter(([name, value]) => !version.schema[name]?.picks && value !== version.sizes[name]);
  const said = [...held.map(([name, value]) => [name, String(value)]), ...(painted ? [["-colours", painted]] : [])];
  const asked = said.length ? `?${new URLSearchParams(said)}` : "";
  return (name: string) => (at: number) => `/api/designs/${version.design}/${version.number}/choices/${name}/${at}.png${asked}`;
}

/** A few letters for what the parts are printed in, the design's colour and each part's own, that change when any of them does. */
export function paintedKey(filament: { hexes: string[] } | undefined, dressed: Record<string, { hexes: string[] }> | undefined): string {
  const said = JSON.stringify([filament?.hexes[0] ?? "", Object.entries(dressed ?? {}).map(([part, one]) => [part, one.hexes[0]]).sort()]);
  let hash = 5381;
  for (const letter of said) hash = (Math.imul(hash, 33) ^ letter.charCodeAt(0)) >>> 0;
  return hash.toString(36);
}

/** A choice that has nothing but its first to offer with these sizes, such as the sides of a lamp while there is no lamp: not shown till it has. */
export function onlyNone(size: Size, sizes: Record<string, unknown>): boolean {
  if (!size.choices || !size.only) return false;
  const { offered } = offeredAt(size, sizes);
  return size.choices.every((_, at) => at === 0 || !offered(at));
}

/** A text that is shown only with other sizes, like a name only with a phone stand on either side, while none of them hold. */
export function notShownYet(size: Size, sizes: Record<string, unknown>): boolean {
  if (!size.shown_with) return false;
  return !size.shown_with.some((when) => Object.entries(when).every(([other, ones]) => ones.includes(Number(sizes[other]))));
}

/** What one sets by hand. */
export function Adjust({ version, rests, saving, unsaved, colour, checks, checking, onChecking, onCheck, onFix, onProgram, onFold, takes, painted }: AdjustProps) {
  const held = useSizes(version);
  const changed = useChanged(version);
  const sizes = Object.entries(version.schema);
  const busy = rests !== null;
  const moving = held.sizes !== version.sizes;
  const pictured = picturesOf(version, useFinely(version), painted);
  const off = busy || saving || !version.ours;
  // The lithophane comes first, with the choice that sets how big it is, and the lamp is made around it
  const [photo, its] = sizes.find(([, size]) => size.lithophane) ?? [];
  const sizedBy = its?.sized_by && version.schema[its.sized_by]?.choices ? its.sized_by : undefined;
  const others = sizes.filter(([name]) => name !== photo && name !== sizedBy);
  const unsavedSizes = Object.fromEntries(Object.entries(held.sizes).filter(([name, value]) => value !== version.sizes[name] && !version.schema[name]?.picks));
  const control = (name: string, size: (typeof sizes)[number][1]) => {
    if (size.text) return <TextSize label={size.label} value={String(held.sizes[name] ?? size.value)} longest={size.longest ?? 40} disabled={off} onWrite={(value) => held.choose(name, value)} />;
    if (size.choices) {
      const { offered, moved } = offeredAt(size, held.sizes);
      return <Choices label={size.label} choices={size.choices} groups={size.groups} pictureOf={size.picks && version.ours ? pictured(name) : undefined} offered={offered} value={moved(Number(held.sizes[name] ?? size.value))} disabled={off} onChoose={(value) => held.choose(name, value)} />;
    }
    return <SizeSlider label={size.label} unit={unitOf(size.label)} size={numeric(size)} value={Number(held.sizes[name] ?? size.value)} disabled={off} onMove={(value) => held.move(name, value)} onDone={(value) => held.done(name, value)} />;
  };
  const place = (name: string, inside: ReactNode) => (
    <div key={`${version.design}-${name}`} className="one-size" {...(busy ? {} : held.near(name))}>
      {changed.names.includes(name) ? <i key={changed.number} className="was-changed" /> : null}
      {inside}
    </div>
  );
  const sizedNow = sizedBy === undefined ? undefined : Number(held.sizes[sizedBy] ?? version.schema[sizedBy]!.value);
  const chooseLithophane = (id: string, size?: number) => {
    if (!photo) return;
    if (sizedBy && size !== undefined && size !== sizedNow) held.chooseAll({ [photo]: id, [sizedBy]: size });
    else held.choose(photo, id);
  };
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
          {photo && its
            ? place(
                photo,
                <PhotoChoice
                  label={its.label}
                  value={String(held.sizes[photo] ?? its.value)}
                  whose={{ design: version.design, number: version.number, photo, sizes: Object.keys(unsavedSizes).length ? unsavedSizes : undefined }}
                  takes={takes}
                  disabled={off}
                  size={sizedNow}
                  sizing={sizedBy ? control(sizedBy, version.schema[sizedBy]!) : null}
                  onChoose={chooseLithophane}
                />,
              )
            : null}
          {others.filter(([, size]) => !onlyNone(size, held.sizes) && !notShownYet(size, held.sizes)).map(([name, size]) => place(name, control(name, size)))}
        </div>
        {version.ours ? null : <p className="hint">This design’s program was not written in this Open Maker, so it isn’t run here. You can look at the design and save its files.</p>}
        {colour}
        <div className="at-foot">
          <p className="whole blue">{measures(held.size_mm)}</p>
          <button type="button" className="quiet-press" disabled={busy} aria-expanded={checking > 0} aria-controls="will-it-print" onClick={() => onChecking(!checking)}>Will it print?</button>
          <IconButton icon="code" label="View code" className="icon-button quiet-press" onClick={onProgram} />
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

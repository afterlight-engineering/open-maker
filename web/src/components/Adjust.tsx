import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { CheckRow, Size, Version } from "../api/types";
import { ENDS, SIZE } from "../byhand/edits";
import { useHosted } from "../lib/hosted";
import { useEscape } from "../lib/keyboard";
import { sizeGroups } from "../lib/sizeGroups";
import { measures, onStep, unitOf } from "../lib/words";
import { goAway, madeByHand, useSizes } from "../live/live";
import { exceeds, maximum } from "../live/limits";
import { HostedSlicing } from "../printing/SlicerGuide";
import { Checks } from "./Checks";
import { Icon, IconButton } from "./Icon";
import { digits, readSize, SizeSlider } from "./SizeSlider";

const units = { length: "mm", angle: "°", count: "", ratio: "", percent: "%" };
const unit = (size: Size) => size.kind && Object.hasOwn(units, size.kind) ? units[size.kind] : unitOf(size.label);
const measure = (size: Size, value: number) => `${size.kind === "count" ? value : Number(value.toPrecision(12))}${unit(size) === "mm" ? " mm" : unit(size)}`;

function limits(schema: Version["schema"], sizes: Version["sizes"], name: string, size: Size) {
  const from = size.max_from;
  const max = maximum(size, sizes);
  return {
    max: size.kind === "count" ? max : Number(max.toPrecision(15)),
    hint: from && schema[from] ? `Up to ${measure(size, max)} for ${schema[from].label} ${measure(schema[from], sizes[from]!)}.` : undefined,
    check: (value: number) => problemFor(schema, { ...sizes, [name]: value }),
  };
}

function problemFor(schema: Version["schema"], sizes: Version["sizes"]) {
  const over = exceeds(schema, sizes);
  if (!over) return;
  const [, target] = over;
  const key = target.max_from!;
  const source = schema[key]!;
  const limit = maximum(target, sizes);
  const at = `${source.label} ${measure(source, sizes[key]!)}`;
  if (limit < target.min) return `Increase ${source.label}. No ${target.label} fits at ${at}.`;
  return `For ${at}, reduce ${target.label} to ${measure(target, limit)} or less.`;
}

/** Keep the draft out of the viewer until all linked dimensions are valid together. */
function LinkedSizes({ version, values, names, apply }: {
  version: Version;
  values: Version["sizes"];
  names: Set<string>;
  apply: (sizes: Version["sizes"]) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState("");
  const close = () => setOpen(false);
  useEscape(close, open);
  useEffect(() => {
    if (!open) return;
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, [open]);

  const fields = Object.entries(version.schema).filter(([name]) => names.has(name));
  const submit = (form: HTMLFormElement) => {
    const entries = new FormData(form);
    const next = { ...values };
    for (const [name, size] of fields) {
      const value = readSize(String(entries.get(name) ?? ""));
      if (!Number.isFinite(value) || value < size.min || value > size.max) {
        return setProblem(`For ${size.label}, enter a value from ${measure(size, size.min)} to ${measure(size, size.max)}.`);
      }
      if (size.kind === "count" && !Number.isInteger(value)) return setProblem(`Enter a whole number for ${size.label}.`);
      if (value === values[name]) continue;
      const nearest = onStep(value, size);
      if (value !== nearest) return setProblem(`The nearest step for ${size.label} is ${measure(size, nearest)}.`);
      next[name] = value;
    }
    const issue = problemFor(version.schema, next);
    if (issue) return setProblem(issue);
    if (fields.some(([name]) => values[name] !== next[name])) apply(next);
    close();
  };
  return (
    <>
      <button type="button" className="done edit-linked" onClick={() => { setProblem(""); setOpen(true); }}>Edit linked sizes</button>
      {open ? (
        <dialog ref={dialog} className="linked-sizes" aria-label="Edit linked sizes" onCancel={close}>
          <form onSubmit={(event) => { event.preventDefault(); submit(event.currentTarget); }} onInput={() => setProblem("")}>
            <b>Edit linked sizes</b>
            <p className="hint">You can undo these changes in one step.</p>
            {fields.map(([name, size]) => (
              <label key={name}>
                <span>{size.label}</span>
                <span className="entry">
                  <input name={name} aria-label={size.label} inputMode="decimal" autoComplete="off" defaultValue={values[name] ?? size.value} />
                  <em>{unit(size)}</em>
                </span>
              </label>
            ))}
            {problem ? <p role="alert" className="red">{problem}</p> : null}
            <div className="actions">
              <button type="button" className="done" onClick={close}>Cancel</button>
              <button type="submit" className="strong">Apply</button>
            </div>
          </form>
        </dialog>
      ) : null}
    </>
  );
}

interface AdjustProps {
  version: Version;
  locked?: string[] | undefined;
  locking?: boolean;
  onLock?: (name: string, locked: boolean) => void;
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
export function Adjust({ version, locked = [], locking, onLock, rests, saving, unsaved, colour, sliceReview, checks, old, printer, checking, onChecking, onCheck, onFix, onProgram, onFold }: AdjustProps) {
  const hosted = useHosted();
  const held = useSizes(version);
  const changed = useChanged(version);
  const sizes = useMemo(() => Object.entries(version.schema), [version.schema]);
  const groups = useMemo(() => sizeGroups(sizes), [sizes]);
  const linked = new Set(sizes.flatMap(([name, size]) => size.max_from ? [name, size.max_from] : []));
  const busy = rests !== null;
  const fixed = busy || saving || !version.ours;
  const moving = held.sizes !== version.sizes;
  const lock = (name: string, label: string) => {
    if (!version.ours || !onLock) return null;
    const kept = locked.includes(name);
    return (
      <IconButton icon={kept ? "lock" : "unlock"} label={`Lock ${label} for AI edits`} aria-pressed={kept}
        data-hint={kept ? "Let your AI change this size" : "Keep this size when your AI makes changes"}
        disabled={fixed} aria-disabled={locking || undefined} onClick={() => !locking && onLock(name, !kept)} />
    );
  };
  const slider = ([name, size]: [string, Size]) => (
    <div key={`${version.design}-${name}`} className="one-size" {...(busy ? {} : held.near(name))}>
      {changed.names.includes(name) ? <i key={changed.number} className="was-changed" /> : null}
      <SizeSlider label={size.label} lock={lock(name, size.label)} unit={unit(size)} size={size} {...(linked.has(name) ? limits(version.schema, held.sizes, name, size) : {})} value={held.sizes[name] ?? size.value} disabled={fixed} onMove={(value) => held.move(name, value)} onDone={(value) => held.done(name, value)} />
    </div>
  );
  return (
    <section className="card adjust" aria-label="Adjust" data-rests={busy || undefined}>
      <div className="head">
        <b>Adjust</b>
        <span className="rests" role="status">{rests ? <><span className="dots" aria-hidden="true"><i /><i /><i /></span>{rests}</> : held.preview ? <span className="preview-label" data-hint="Showing a preview while the full drawing is built">Preview</span> : null}</span>
        {unsaved}
        <IconButton icon="unfold" label="Fold Adjust away" onClick={onFold} />
      </div>
      <div className="body" onPointerLeave={goAway}>
        <div className="sizes" style={{ "--digits": digits([{ ...SIZE, value: held.percent, max: Math.max(SIZE.max, held.percent) }, ...sizes.map(([, size]) => size)]) } as CSSProperties}>
          <div key={`${version.design} all of it`} className="one-size">
            <SizeSlider label="Size" unit="%" size={SIZE} ends={ENDS} value={held.percent} disabled={fixed} onMove={held.grow} onDone={held.grown} />
            {held.percent === SIZE.value ? null : <p className="hint">Holes for screws or bulbs {held.percent > SIZE.value ? "grew" : "shrank"} too.</p>}
          </div>
          {groups.length === 0 ? sizes.map(slider) : groups.map((group) => (
            <div key={group.title} className="size-group" role="group" aria-label={group.title}>
              <h3>{group.title}</h3>
              {group.sizes.map(slider)}
            </div>
          ))}
        </div>
        {linked.size && !fixed ? (
          <LinkedSizes key={`${version.design}/${version.number}`} version={version} names={linked} values={held.sizes} apply={held.together} />
        ) : null}
        {onLock && version.ours && locked.some((name) => Object.hasOwn(version.schema, name)) ? <p className="hint">Your AI keeps locked sizes. You can still change them by hand.</p> : null}
        {!moving && version.notes?.length ? <p className="hint">{version.notes.join(" ")}</p> : null}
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

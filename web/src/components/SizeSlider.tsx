import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { onRelease } from "../lib/release";
import { number, onStep } from "../lib/words";
import { Slider } from "./Slider";

interface SizeSliderProps {
  label: string;
  lock?: ReactNode;
  unit: string;
  size: { value: number; min: number; max: number; step: number };
  /** A limit that depends on another size. A change may also put that other size out of range. */
  max?: number;
  hint?: string;
  check?: (value: number) => string | undefined;
  /** How far one may go by typing, when that is further than the slider goes. */
  ends?: { min: number; max: number; step: number };
  /** What it is now, also in the middle of a movement. */
  value: number;
  disabled?: boolean;
  /** With each step of the hand. */
  onMove?: (value: number) => void;
  /** The hand let go. */
  onDone: (value: number) => unknown;
}

/** How long an arrow key may rest before that counts as letting go: not each press is a version. */
const PRESSES = 600;

export const readSize = (text: string) => (text.trim() ? Number(text.trim().replace(",", ".")) : NaN);

/** As many letters as the longest of these numbers has. */
export function digits(sizes: { min: number; max: number; step: number; value: number }[]): number {
  const long = ({ min, max, step, value }: (typeof sizes)[number]) => {
    const behind = Math.max(...[min, step, value].map((one) => number(one).split(".")[1]?.length ?? 0));
    return Math.max(...[min, max].map((one) => String(Math.trunc(one)).length)) + (behind ? behind + 1 : 0);
  };
  return Math.max(3, ...sizes.map(long));
}

/** One size: its name, a number to type in, and a slider. The design moves along with the hand; when it lets go, that is a version. */
export function SizeSlider({ label, lock, unit, size, max = size.max, hint, check, ends = size, value, disabled = false, onMove, onDone }: SizeSliderProps) {
  const [knob, setKnob] = useState<number | null>(null); // while it is held it stays under the finger, also between two steps
  const [typed, setTyped] = useState<string | null>(null);
  const [limit, setLimit] = useState("");
  const [refused, setRefused] = useState<number | null>(null);
  const problem = refused !== null || value > max ? check?.(refused ?? value) : undefined;
  // A different slider can make a rejected value legal. Don't revive an old warning later.
  if (refused !== null && !problem) setRefused(null);
  const note = useId();
  const description = problem || hint ? note : undefined;
  const began = useRef<number | null>(null); // where the hand found it
  const last = useRef(value);
  const rest = useRef(0);
  const marking = useRef(0); // the number is about to be selected, so that one can type at once
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!limit) return;
    const timer = window.setTimeout(() => setLimit(""), 2200);
    return () => window.clearTimeout(timer);
  }, [limit]);

  const go = (next: number) => {
    window.clearTimeout(rest.current);
    const invalid = check?.(next);
    setRefused(invalid ? next : null);
    if (next === (began.current === null ? value : last.current)) return;
    began.current ??= value;
    last.current = next;
    if (!invalid) onMove?.(next);
  };
  const done = (next: number) => {
    window.clearTimeout(rest.current);
    setTyped(null);
    const invalid = check?.(next);
    setRefused(invalid ? next : null);
    if (invalid) next = began.current ?? value;
    const untouched = began.current === null && next === value;
    began.current = null;
    if (!untouched) onDone(next);
  };
  const doneSoon = () => {
    window.clearTimeout(rest.current);
    rest.current = window.setTimeout(() => began.current !== null && done(last.current), PRESSES);
  };
  /** Whoever leaves is done, too. */
  const leave = () => began.current !== null && done(last.current);
  /** A moving limit can fall between steps. Keep an overshoot for the explanation instead of silently changing it. */
  const snap = (asked: number, range = ends) => {
    if (max >= size.max || max < range.min) return onStep(asked, range);
    return asked >= max ? Math.min(asked, range.max) : onStep(asked, { ...range, max });
  };
  const within = (asked: number) => {
    setLimit(asked > ends.max ? "Most" : asked < ends.min ? "Least" : "");
    return snap(asked);
  };

  const type = (text: string) => {
    window.cancelAnimationFrame(marking.current); // somebody types already, and would lose the first digit
    setTyped(text);
    setRefused(null);
    setLimit("");
    const asked = readSize(text);
    if (asked >= size.min && asked <= size.max) go(snap(asked));
  };
  const back = () => {
    setTyped(null);
    setRefused(null);
    if (began.current !== null) done(began.current);
  };
  const take = () => {
    if (typed === null) return;
    const asked = readSize(typed);
    if (Number.isFinite(asked)) done(within(asked));
    else back();
  };
  const press = (event: KeyboardEvent<HTMLInputElement>) => {
    const way = { ArrowUp: 1, ArrowDown: -1 }[event.key];
    if (way) {
      event.preventDefault();
      const from = typed !== null && Number.isFinite(readSize(typed)) ? readSize(typed) : value;
      const next = within(from + way * size.step * (event.shiftKey ? 10 : 1));
      setTyped(null);
      go(next);
      doneSoon();
    } else if (event.key === "Enter") take();
    else if (event.key === "Escape") back();
    else return;
    marking.current = window.requestAnimationFrame(() => field.current?.select());
  };
  /** A press on the field, its unit or its edge takes the whole number, so that one can type at once. */
  const enter = (event: PointerEvent) => {
    if (disabled || document.activeElement === field.current) return;
    event.preventDefault();
    field.current?.focus();
    field.current?.select();
  };
  const letGo = () => {
    if (knob === null) return;
    setKnob(null);
    leave();
  };
  const release = useRef(letGo);
  useEffect(() => {
    release.current = letGo;
  });
  const forget = useRef(() => undefined as void);
  useEffect(() => () => forget.current(), []); // it went away under the hand
  if (disabled && knob !== null) setKnob(null);

  return (
    <div className="size" data-held={knob !== null || undefined}>
      <span className="name" data-hint={`Double-click: back to ${number(size.value)}${unit && ` ${unit}`}`} onDoubleClick={() => { if (!disabled && value !== size.value) { go(size.value); done(size.value); } }}>{label}</span>
      <span className="limit" role="status">{limit}</span>
      {lock}
      <span className="entry" onPointerDown={enter}>
        <input ref={field} data-taken={typed === null || undefined} inputMode="decimal" autoComplete="off" aria-label={label} aria-describedby={description} aria-invalid={problem && typed !== null || undefined} value={typed ?? number(value)} disabled={disabled} onFocus={(event) => event.target.select()} onChange={(event) => type(event.target.value)} onBlur={() => { take(); leave(); }} onKeyDown={press} />
        <em>{unit}</em>
      </span>
      <Slider
        aria-label={`${label}, slider`}
        aria-describedby={description}
        min={size.min}
        max={Math.max(size.min, max)}
        step={knob === null ? size.step : "any"}
        value={knob ?? value}
        disabled={disabled}
        onPointerDown={(event) => { if (event.button) return; forget.current(); forget.current = onRelease(() => release.current()); setLimit(""); setKnob(value); }}
        onChange={(event) => { const at = Number(event.target.value); if (knob !== null) setKnob(at); go(snap(at, size)); }}
        onKeyUp={() => knob === null && doneSoon()}
        onBlur={() => { setKnob(null); leave(); }}
      />
      {problem || hint ? <p id={note} className={problem ? "hint red" : "hint"} role={problem ? "alert" : undefined}>{problem || hint}</p> : null}
    </div>
  );
}

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { onRelease } from "../lib/release";
import { number, onStep } from "../lib/words";

interface SizeSliderProps {
  label: string;
  unit: string;
  size: { value: number; min: number; max: number; step: number };
  /** How far one may go by typing, when that is further than the slider goes. */
  ends?: { min: number; max: number };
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

const read = (text: string) => (text.trim() ? Number(text.trim().replace(",", ".")) : NaN);

/** As many letters as the longest of these numbers has. */
export function digits(sizes: { min: number; max: number; step: number; value: number }[]): number {
  const long = ({ min, max, step, value }: (typeof sizes)[number]) => {
    const behind = Math.max(...[min, step, value].map((one) => number(one).split(".")[1]?.length ?? 0));
    return Math.max(...[min, max].map((one) => String(Math.trunc(one)).length)) + (behind ? behind + 1 : 0);
  };
  return Math.max(3, ...sizes.map(long));
}

/** One size: its name, a number to type in, and a slider. The design moves along with the hand; when it lets go, that is a version. */
export function SizeSlider({ label, unit, size, ends = size, value, disabled = false, onMove, onDone }: SizeSliderProps) {
  const [knob, setKnob] = useState<number | null>(null); // while it is held it stays under the finger, also between two steps
  const [typed, setTyped] = useState<string | null>(null);
  const [limit, setLimit] = useState("");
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
    if (next === (began.current === null ? value : last.current)) return;
    began.current ??= value;
    last.current = next;
    onMove?.(next);
  };
  const done = (next: number) => {
    window.clearTimeout(rest.current);
    setTyped(null);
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
  /** Never refused: brought to the nearest that is possible, and said so. */
  const within = (asked: number) => {
    setLimit(asked > ends.max ? "Most" : asked < ends.min ? "Least" : "");
    return onStep(asked, { ...ends, step: size.step });
  };

  const type = (text: string) => {
    window.cancelAnimationFrame(marking.current); // somebody types already, and would lose the first digit
    setTyped(text);
    setLimit("");
    const asked = read(text);
    if (asked >= size.min && asked <= size.max) go(onStep(asked, size));
  };
  const back = () => {
    setTyped(null);
    if (began.current !== null) done(began.current);
  };
  const take = () => {
    if (typed === null) return;
    const asked = read(typed);
    if (Number.isFinite(asked)) done(within(asked));
    else back();
  };
  const press = (event: KeyboardEvent<HTMLInputElement>) => {
    const way = { ArrowUp: 1, ArrowDown: -1 }[event.key];
    if (way) {
      event.preventDefault();
      const from = typed !== null && Number.isFinite(read(typed)) ? read(typed) : value;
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

  const share = (Math.min(size.max, Math.max(size.min, knob ?? value)) - size.min) / (size.max - size.min || 1);
  return (
    <div className="size" data-held={knob !== null || undefined}>
      <span className="name" data-hint={`Double-click: back to ${number(size.value)}${unit && ` ${unit}`}`} onDoubleClick={() => { if (!disabled && value !== size.value) { go(size.value); done(size.value); } }}>{label}</span>
      <span className="limit" role="status">{limit}</span>
      <span className="entry" onPointerDown={enter}>
        <input ref={field} data-taken={typed === null || undefined} inputMode="decimal" autoComplete="off" aria-label={label} value={typed ?? number(value)} disabled={disabled} onFocus={(event) => event.target.select()} onChange={(event) => type(event.target.value)} onBlur={() => { take(); leave(); }} onKeyDown={press} />
        <em>{unit}</em>
      </span>
      <span className="slide" style={{ "--at": share } as React.CSSProperties}>
        <i />
        <input
          type="range"
          aria-label={`${label}, slider`}
          min={size.min}
          max={size.max}
          step={knob === null ? size.step : "any"}
          value={knob ?? value}
          disabled={disabled}
          onPointerDown={(event) => { if (event.button) return; forget.current(); forget.current = onRelease(() => release.current()); setLimit(""); setKnob(value); }}
          onChange={(event) => { const at = Number(event.target.value); if (knob !== null) setKnob(at); go(onStep(at, size)); }}
          onKeyUp={() => knob === null && doneSoon()}
          onBlur={() => { setKnob(null); leave(); }}
        />
      </span>
    </div>
  );
}

import { useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { fromHsv, isHex, toHsv, within, type Hsv } from "./oklch";
import { Slider } from "../components/Slider";

declare global {
  interface Window {
    /** The browser's own pipette. Chrome and Edge have it, and the app. */
    EyeDropper?: new () => { open: () => Promise<{ sRGBHex: string }> };
  }
}

interface PickerProps {
  /** What is picked, in a word. */
  label: string;
  colour: string;
  /** From `onBegin` to `onEnd` it is one change, however many colours are on the way. */
  onBegin: () => void;
  onPick: (colour: string) => void;
  onEnd: () => void;
}

/** Any colour: an area for its strength and its lightness, a bar for its hue, a field for its number, and the pipette. */
export function Picker({ label, colour, onBegin, onPick, onEnd }: PickerProps) {
  // Grey has no hue and black no strength, so the picker remembers where it stood.
  const [at, setAt] = useState<Hsv>(() => toHsv(colour));
  if (fromHsv(at) !== colour) {
    const given = toHsv(colour);
    setAt({ h: given.s === 0 || given.v === 0 ? at.h : given.h, s: given.v === 0 ? at.s : given.s, v: given.v });
  }
  const changing = useRef(false);
  const begin = () => {
    if (!changing.current) onBegin();
    changing.current = true;
  };
  const end = () => {
    if (changing.current) onEnd();
    changing.current = false;
  };
  const pick = (next: Hsv) => {
    begin();
    setAt(next);
    onPick(fromHsv(next));
  };
  const whole = (hex: string) => {
    begin();
    onPick(hex);
    end();
  };

  const area = useRef<HTMLDivElement>(null);
  const point = (event: PointerEvent) => {
    const { left, top, width, height } = area.current!.getBoundingClientRect();
    pick({ ...at, s: within((event.clientX - left) / width, 0, 1), v: 1 - within((event.clientY - top) / height, 0, 1) });
  };
  const press = (event: KeyboardEvent) => {
    const far = event.shiftKey ? 0.1 : 0.01;
    const [right, up] = { ArrowLeft: [-far, 0], ArrowRight: [far, 0], ArrowUp: [0, far], ArrowDown: [0, -far] }[event.key] ?? [];
    if (right === undefined || up === undefined) return;
    event.preventDefault();
    pick({ ...at, s: within(at.s + right, 0, 1), v: within(at.v + up, 0, 1) });
  };
  const [strength, lightness] = [Math.round(at.s * 100), Math.round(at.v * 100)];

  return (
    <div className="picker" role="group" aria-label={`The colour of: ${label}`} style={{ "--hue": `hsl(${at.h} 100% 50%)`, "--colour": colour } as CSSProperties}>
      <div
        className="picker-area"
        ref={area}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          event.currentTarget.setPointerCapture?.(event.pointerId);
          point(event);
        }}
        onPointerMove={(event) => event.buttons === 1 && changing.current && point(event)}
        onPointerUp={end}
        onPointerCancel={end}
      >
        <span className="picker-knob" role="slider" tabIndex={0} aria-label="Strength and lightness" aria-valuenow={strength} aria-valuetext={`Strength ${strength}, lightness ${lightness}`} style={{ left: `${at.s * 100}%`, top: `${(1 - at.v) * 100}%` }} onKeyDown={press} onKeyUp={end} onBlur={end} />
      </div>
      <Slider min={0} max={359} value={Math.round(at.h) % 360} aria-label="Hue" onChange={(event) => pick({ ...at, h: Number(event.target.value) })} onPointerUp={end} onKeyUp={end} onBlur={end} />
      <div className="picker-row">
        <HexField colour={colour} onPick={whole} />
        {window.EyeDropper ? (
          <button type="button" className="icon-button" aria-label="Pick a colour from the screen" data-hint="Pick a colour from the screen" onClick={() => void new window.EyeDropper!().open().then(({ sRGBHex }) => isHex(sRGBHex) && whole(sRGBHex.toLowerCase()), () => undefined)}>
            <svg className="icon" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m11.5 8.5 4 4L8 20H4v-4ZM10 7l7 7M13.5 9.500l3-3.600a2.1 2.1 0 0 1 3 3l-3.6 3" />
            </svg>
          </button>
        ) : null}
      </div>
    </div>
  );
}

/** With or without the #, and with three signs as well. It counts as soon as it is a colour. */
export function hexFrom(typed: string): string | null {
  const digits = typed.trim().replace(/^#/, "").toLowerCase();
  const all = /^[0-9a-f]{3}$/.test(digits) ? [...digits].map((one) => one + one).join("") : digits;
  return isHex(`#${all}`) ? `#${all}` : null;
}

function HexField({ colour, onPick }: { colour: string; onPick: (hex: string) => void }) {
  // What is being typed. Once it was taken, it stands there only as long as nobody picks another colour.
  const [typed, setTyped] = useState<{ text: string; taken: string | null } | null>(null);
  const shown = typed && (!typed.taken || typed.taken === colour) ? typed.text : colour;
  const take = (text: string) => {
    const hex = hexFrom(text);
    if (hex && hex !== colour) onPick(hex);
    return hex;
  };
  const done = () => {
    if (typed && !typed.taken) take(typed.text);
    setTyped(null);
  };
  return (
    <input
      className="picker-hex"
      aria-label="Number of the colour"
      spellCheck={false}
      maxLength={9}
      value={shown}
      onFocus={(event) => event.target.select()}
      onChange={(event) => {
        const text = event.target.value;
        // Three signs may be the beginning of six, so they count only at the end.
        setTyped({ text, taken: text.replace("#", "").trim().length === 6 ? take(text) : null });
      }}
      onBlur={done}
      onKeyDown={(event) => event.key === "Enter" && done()}
    />
  );
}

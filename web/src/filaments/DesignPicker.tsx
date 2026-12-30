import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { createPortal } from "react-dom";
import type { Filament } from "../api/types";
import { IconButton } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { size } from "../lib/sizes";
import { hexOf, partsOf } from "../themes/oklch";
import { Picker } from "../themes/Picker";
import { plain, SwatchGrid } from "./Swatches";
import "./design-picker.css";

interface Props {
  id: string;
  title: string;
  opener: RefObject<HTMLButtonElement | null>;
  hex: string;
  palette: Filament[];
  current: Filament | undefined;
  onPaint: (one: Filament) => void;
  onPreview: ((hex: string | null) => void) | undefined;
  dismiss: () => void;
}

/** The preview moves with the pointer. Only the end of a gesture saves the design. */
export function DesignPicker({ id, title, opener, hex, palette, current, onPaint, onPreview, dismiss }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const pending = useRef<string | null>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const close = () => {
    dismiss();
    opener.current?.focus({ preventScroll: true });
  };
  useEscape(close);
  useLayoutEffect(() => {
    const panel = box.current!;
    const button = opener.current!;
    const place = () => {
      const rect = button.getBoundingClientRect();
      const parent = button.closest(".card")?.getBoundingClientRect() ?? rect;
      const gap = size("--gap");
      const right = parent.right + gap;
      const left = parent.left - gap - panel.offsetWidth;
      const fitsRight = right + panel.offsetWidth + gap <= window.innerWidth;
      panel.style.setProperty("--by-left", (fitsRight ? right : left >= gap ? left : parent.left) + "px");
      panel.style.setProperty("--by-top", parent.top + "px");
      panel.style.setProperty("--room", window.innerHeight - panel.offsetHeight + "px");
    };
    place();
    panel.focus({ preventScroll: true });
    const outside = (event: Event) => {
      const node = event.target as Node;
      if (button.contains(node) || panel.contains(node)) return;
      const active = document.activeElement;
      if (active instanceof HTMLInputElement && panel.contains(active)) active.blur();
      dismiss();
    };
    document.addEventListener("pointerdown", outside, true);
    document.addEventListener("focusin", outside, true);
    window.addEventListener("resize", place);
    return () => {
      document.removeEventListener("pointerdown", outside, true);
      document.removeEventListener("focusin", outside, true);
      window.removeEventListener("resize", place);
      if (pending.current) onPreview?.(null);
    };
    // Anchor once per opening. Colour changes must not move keyboard focus.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opener]);

  const preview = (colour: string | null) => {
    pending.current = colour;
    setDraft(colour);
    onPreview?.(colour);
  };
  const save = () => {
    const next = pending.current;
    if (!next) return;
    preview(null);
    if (next !== hex) onPaint(palette.find((one) => one.hexes[0] === next) ?? plain(next, next.toUpperCase(), ""));
  };

  return createPortal(
    <div className="card design-picker" role="dialog" aria-label={title} ref={box} tabIndex={-1} id={id}>
      <div className="head"><h2>{title}</h2><IconButton icon="close" label="Close" onClick={close} /></div>
      <Picker label={title} colour={draft ?? hex} onBegin={() => {}} onPick={preview} onEnd={save} />
      <Channels colour={draft ?? hex} choose={(value) => { preview(value); save(); }} />
      <fieldset className="colours material-colours" aria-label="Palette">
        <legend>Palette <span>{!draft && current?.name}</span></legend>
        <div><SwatchGrid rows={palette} name={id + "-palette"} current={draft ? undefined : current} choose={onPaint} /></div>
      </fieldset>
    </div>, document.body,
  );
}

function Channels({ colour, choose }: { colour: string; choose: (value: string) => void }) {
  const parts = partsOf(colour);
  const [editing, setEditing] = useState<{ index: number; text: string } | null>(null);
  return (
    <div className="design-rgb" role="group" aria-label="RGB">
      {["Red", "Green", "Blue"].map((name, index) => (
        <label key={name}>
          {name[0]}
          <input type="number" min={0} max={255} inputMode="numeric" aria-label={name + " channel"}
            value={editing?.index === index ? editing.text : Math.round(parts[index]! * 255)}
            onFocus={(event) => event.currentTarget.select()}
            onChange={(event) => setEditing({ index, text: event.currentTarget.value })}
            onKeyDown={(event) => { if (event.key === "Enter") event.currentTarget.blur(); }}
            onBlur={({ currentTarget: input }) => {
              setEditing(null);
              if (!input.value || !input.validity.valid) return;
              parts[index] = input.valueAsNumber / 255;
              choose(hexOf(parts));
            }} />
        </label>
      ))}
    </div>
  );
}

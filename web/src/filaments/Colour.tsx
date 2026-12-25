import { useId } from "react";
import type { Filament } from "../api/types";
import { Sign } from "../shell/signs";
import { COLOURS } from "../lib/colours";
import { pale } from "./lit";
import { MoreColours } from "./MoreColours";
import { Icon } from "../components/Icon";
import { nameOf } from "./words";

interface ColourProps {
  /** What it is shown in. */
  filament: Filament | undefined;
  hex: string;
  /** Only this part of the design. */
  part?: string | undefined;
  /** How many parts have a colour of their own. They keep it when one is chosen here. */
  others?: number;
  /** Gives those parts the colour of the design, too. */
  onAll?: (() => void) | undefined;
  /** An AI is changing it. Meanwhile everything in Adjust rests. */
  rests: boolean;
  /** The plugin “Filament colours” is switched on. */
  filaments: boolean;
  onPaint: (one: Filament) => void;
  /** The card with all filaments stands on the picture now, or doesn’t any more. */
  onPicking: (open: boolean) => void;
}

/** What the design or one of its parts is shown in: the filament that fits it, until somebody chooses another one here. */
export function Colour({ filament: its, hex, part, others = 0, onAll, rests, filaments, onPaint, onPicking }: ColourProps) {
  const filament = its?.maker ? its : null;
  const chosen = filament ? null : hex;
  const group = useId();
  return (
    <>
      <fieldset className="colours" disabled={rests}>
        <legend>
          {part ? `Colour of ${part}` : "Colour"} {part ? null : <span>{others ? "of the parts without their own" : "its shape stays the same"}</span>}
        </legend>
        <div>
          {COLOURS.map(([value, name]) => (
            <label key={value} data-hint={name}>
              <input type="radio" name={group} checked={chosen === value} onChange={() => onPaint({ id: "", maker: "", line: "", name, hexes: [value], finish: "", material: "" })} aria-label={name} />
              <i style={{ background: value }} data-pale={pale(value) || undefined}>{chosen === value ? <Sign name="tick" /> : null}</i>
            </label>
          ))}
        </div>
      </fieldset>
      {others && !part ? (
        <p className="others">
          {others === 1 ? "1 part has a colour of its own." : `${others} parts have a colour of their own.`}{" "}
          {onAll ? <button type="button" className="text-button" disabled={rests} onClick={onAll}>{others === 1 ? "Give it this one too" : "Give them this one too"}</button> : null}
        </p>
      ) : null}
      {filaments ? <MoreColours chosen={filament} rests={rests} onChoose={onPaint} onOpen={onPicking} /> : null}
    </>
  );
}

/** A part that its program keeps in one filament: which, and why. Nothing to choose. */
export function Locked({ filament, why }: { filament: Filament; why: string }) {
  return (
    <p className="colours locked">
      <Icon name="lock" size="small" />
      <span>
        <b>Always {nameOf(filament)}</b> {why}
      </span>
    </p>
  );
}

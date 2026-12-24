import { useId } from "react";
import type { Filament } from "../api/types";
import { Sign } from "../shell/signs";
import { COLOURS } from "../lib/colours";
import { pale } from "./lit";
import { MoreColours } from "./MoreColours";

interface ColourProps {
  /** What it is shown in. */
  filament: Filament | undefined;
  hex: string;
  /** Only this part of the design. */
  part?: string | undefined;
  /** Parts have colours of their own, which go when one is chosen here. */
  paintsAll?: boolean;
  /** An AI is changing it. Meanwhile everything in Adjust rests. */
  rests: boolean;
  /** The plugin “Filament colours” is switched on. */
  filaments: boolean;
  onPaint: (one: Filament) => void;
  /** The card with all filaments stands on the picture now, or doesn’t any more. */
  onPicking: (open: boolean) => void;
}

/** What the design or one of its parts is shown in: the filament that fits it, until somebody chooses another one here. */
export function Colour({ filament: its, hex, part, paintsAll = false, rests, filaments, onPaint, onPicking }: ColourProps) {
  const filament = its?.maker && !paintsAll ? its : null; // of many colours, no single one is said to be it
  const chosen = filament || paintsAll ? null : hex;
  const group = useId();
  return (
    <>
      <fieldset className="colours" disabled={rests}>
        <legend>
          {part ? `Colour of ${part}` : "Colour"} {part ? null : <span>{paintsAll ? "for all parts" : "its shape stays the same"}</span>}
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
      {filaments ? <MoreColours chosen={filament} rests={rests} onChoose={onPaint} onOpen={onPicking} /> : null}
    </>
  );
}

import type { Design, Filament } from "../api/types";
import { Sign } from "../shell/signs";
import { COLOURS } from "../lib/colours";
import { pale } from "./lit";
import { MoreColours } from "./MoreColours";

interface ColourProps {
  design: Design;
  /** What it is shown in. */
  hex: string;
  /** An AI is changing it. Meanwhile everything in Adjust rests. */
  rests: boolean;
  /** The plugin “Filament colours” is switched on. */
  filaments: boolean;
  onPaint: (one: Filament) => void;
  /** The card with all filaments stands on the picture now, or doesn’t any more. */
  onPicking: (open: boolean) => void;
}

/** What the design is shown in: the filament that fits it, until somebody chooses another one here. */
export function Colour({ design, hex, rests, filaments, onPaint, onPicking }: ColourProps) {
  const filament = design.filament?.maker ? design.filament : null;
  return (
    <>
      <fieldset className="colours" disabled={rests}>
        <legend>
          Colour <span>its shape stays the same</span>
        </legend>
        <div>
          {COLOURS.map(([value, name]) => (
            <label key={value} title={name}>
              <input type="radio" name="colour" checked={!filament && hex === value} onChange={() => onPaint({ id: "", maker: "", line: "", name, hexes: [value], finish: "", material: "" })} aria-label={name} />
              <i style={{ background: value }} data-pale={pale(value) || undefined}>{!filament && hex === value ? <Sign name="tick" /> : null}</i>
            </label>
          ))}
        </div>
      </fieldset>
      {filaments ? <MoreColours chosen={filament} rests={rests} onChoose={onPaint} onOpen={onPicking} /> : null}
    </>
  );
}

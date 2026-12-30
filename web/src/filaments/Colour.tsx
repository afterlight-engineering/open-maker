import { useId, useRef, useState } from "react";
import type { Filament } from "../api/types";
import { Icon } from "../components/Icon";
import { COLOURS } from "../lib/colours";
import { plain, SwatchGrid } from "./Swatches";
import { DesignPicker } from "./DesignPicker";

const shades: [string, string][] = [
  ["#fadbd8", "Blush"], ["#ffe0bd", "Apricot"], ["#fff1ad", "Butter"], ["#d1ecbf", "Pistachio"],
  ["#abeee2", "Mint"], ["#bddfff", "Sky"], ["#d6c8fa", "Lavender"], ["#e3d6c3", "Sand"],
  ["#dc446f", "Rose"], ["#ee754f", "Coral"], ["#f9c52e", "Yellow"], ["#33965c", "Green"],
  ["#09a8bc", "Turquoise"], ["#2464d9", "Blue"], ["#8658ce", "Purple"], ["#ae7951", "Caramel"],
  ["#842845", "Burgundy"], ["#a8462b", "Rust"], ["#ad821a", "Ochre"], ["#185240", "Forest"],
  ["#0d5864", "Deep teal"], ["#17335c", "Navy"], ["#583866", "Plum"], ["#583d2e", "Brown"],
];
const palette = [...COLOURS, ...shades].map(([hex, name]) => plain(hex, name, ""));

interface ColourProps {
  filament: Filament | undefined;
  hex: string;
  part?: string;
  paintsAll?: boolean;
  rests: boolean;
  onPaint: (one: Filament) => void;
  onPreview?: ((hex: string | null) => void) | undefined;
}

/** Adjust saves appearance alone, even when the existing colour came from a filament. */
export function Colour({ filament, hex, part, paintsAll, rests, onPaint, onPreview }: ColourProps) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const id = useId();
  const label = part ? `Colour of ${part}` : "Colour";
  const current = paintsAll ? undefined : palette.find((one) => one.hexes[0] === hex.toLowerCase());
  const quick = palette.slice(0, COLOURS.length);
  if (current && !quick.includes(current)) quick[quick.length - 1] = current;
  const value = current?.name ?? filament?.name ?? hex.toUpperCase();
  const shown = open && !rests;
  return <>
    <fieldset className="colours material-colours" aria-label={paintsAll ? "Colour for all parts" : label} disabled={rests}>
      <legend>{label} <span aria-live="polite">{paintsAll ? "for all parts" : value}</span></legend>
      <div><SwatchGrid rows={quick} name={id} current={current} choose={onPaint} /></div>
      <button type="button" className="text-button colour-opener" aria-expanded={shown} aria-haspopup="dialog"
        aria-controls={shown ? id : undefined} ref={opener} onClick={() => setOpen(!open)}>
        More colours <Icon name="fold" />
      </button>
    </fieldset>
    {shown && <DesignPicker id={id} title={part ? label : "Design colour"} opener={opener} hex={hex.toLowerCase()}
      palette={palette} current={current} onPaint={onPaint} onPreview={onPreview} dismiss={() => setOpen(false)} />}
  </>;
}

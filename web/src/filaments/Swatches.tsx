import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type { Filament } from "../api/types";
import { COLOURS } from "../lib/colours";
import { useEscape } from "../lib/keyboard";
import { Sign } from "../shell/signs";
import type { FilamentProfile } from "./FilamentProfiles";
import { pale } from "./lit";
import { sample } from "./look";
import "./material-picker.css";

export const plain = (hex: string, name: string, material: string): Filament => ({ id: "", name, maker: "", line: "", hexes: [hex], material, finish: "" });

const channels = (hex: string) => [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));

/** Use the closest available spool to each of the familiar design colours. */
function quickColours(rows: Filament[]) {
  if (rows.length <= COLOURS.length) return rows;
  const remaining = rows.map((one) => ({ one, rgb: channels(one.hexes[0] ?? "") }));
  return COLOURS.map(([hex]) => {
    const rgb = channels(hex);
    let nearest = 0;
    let distance = Infinity;
    for (const [at, sample] of remaining.entries()) {
      const next = sample.rgb.reduce((sum, value, channel) => sum + (value - rgb[channel]!) ** 2, 0);
      if (next < distance) { distance = next; nearest = at; }
    }
    return remaining.splice(nearest, 1)[0]!.one;
  });
}

interface Props {
  profile?: FilamentProfile | undefined;
  chosen?: Filament | null | undefined;
  hex: string;
  material: string;
  available?: Filament[];
  more?: ReactNode;
  onChoose: (one: Filament) => void;
  disabled?: boolean;
  paintsAll?: boolean;
}

export function Swatches({ profile, chosen, hex, material, available, more, onChoose, disabled, paintsAll }: Props) {
  const [expanded, expand] = useState(false);
  const palette = useId();
  const field = useRef<HTMLFieldSetElement>(null);
  useEffect(() => {
    if (expanded) field.current?.scrollIntoView?.({ block: "nearest" });
  }, [expanded]);
  const opener = useRef<HTMLButtonElement>(null);
  const close = () => { expand(false); opener.current?.focus({ preventScroll: true }); };
  useEscape(close, expanded);
  const source = profile ? profile.colours : available;
  const product = profile?.colours?.[0];
  const rows = source?.length ? source : COLOURS.map(([value, name]) => plain(value, name, material));
  const current = paintsAll ? undefined : chosen?.id ? rows.find((one) => one.id === chosen.id && one.hexes.join() === chosen.hexes.join()) : rows.find((one) => one.hexes[0] === hex);
  const quick = quickColours(rows);
  if (current && !quick.includes(current)) quick[quick.length - 1] = current;
  const value = current?.name ?? (profile && chosen?.id ? chosen.name + " · Design colour" : chosen?.name) ?? hex.toUpperCase();
  const choose = (one: Filament) => onChoose(profile ? { ...one, profile: profile.name } : one);
  const display = (one: Filament) => {
    const selected = current === one;
    return <label key={one.id || one.name} data-hint={one.name}>
      <input type="radio" name={palette} aria-label={one.name} checked={selected} onChange={() => {
        choose(one);
        if (expanded) close();
      }} />
      <i style={{ background: sample(one) }} data-pale={pale(one.hexes[0] ?? "") || undefined}>{selected ? <Sign name="tick" /> : null}</i>
    </label>;
  };

  return (
    <fieldset ref={field} className="colours material-colours" aria-label={paintsAll ? "Colour for all parts" : "Colour"} disabled={disabled}>
      <legend>Colour <span aria-live="polite">{paintsAll ? "for all parts" : value}</span></legend>
      <div>{quick.map(display)}</div>
      {profile && !source?.length ? <label className="custom-colour">
        <input type="color" aria-label="Custom colour" value={hex} onChange={({ target }) => choose(plain(target.value, target.value.toUpperCase(), material))} />
        <i style={{ background: hex }} /> Custom colour
      </label> : null}
      {rows.length > quick.length || more ? <>
        {expanded ? <fieldset className="material-more" id={`${palette}-more`} aria-label="More colours">
          <div className="material-samples">{rows.filter((one) => !quick.includes(one)).map(display)}</div>
          {more}
        </fieldset> : null}
        <span className="material-footer">
          <button ref={opener} type="button" className="link" aria-controls={expanded ? `${palette}-more` : undefined} aria-expanded={expanded}
            onClick={() => expand(!expanded)}>{expanded ? "Fewer colours" : "More colours"}</button>
          {product && <span>{product.maker} {product.line}</span>}
        </span>
      </> : null}
    </fieldset>
  );
}

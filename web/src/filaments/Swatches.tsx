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

/** Compare only shades offered by this profile. A gradient has no single matching colour. */
export function closestShade(hex: string, rows: Filament[]) {
  const rgb = channels(hex);
  let nearest: Filament | undefined;
  let distance = Infinity;
  for (const one of rows) {
    if (one.hexes.length !== 1) continue;
    const next = channels(one.hexes[0]!).reduce((sum, value, channel) => sum + (value - rgb[channel]!) ** 2, 0);
    if (next < distance) { distance = next; nearest = one; }
  }
  return nearest;
}

function quickColours(rows: Filament[]) {
  if (rows.length <= COLOURS.length) return rows;
  const remaining = rows.slice();
  return COLOURS.map(([hex]) => {
    const nearest = closestShade(hex, remaining) ?? remaining[0]!;
    remaining.splice(remaining.indexOf(nearest), 1);
    return nearest;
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
}

export function Swatches({ profile, chosen, hex, material, available, more, onChoose, disabled }: Props) {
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
  const current = profile && !chosen ? undefined : chosen?.id ? rows.find((one) => one.id === chosen.id && one.hexes.join() === chosen.hexes.join()) : rows.find((one) => one.hexes[0]?.toLowerCase() === hex.toLowerCase());
  const quick = quickColours(rows);
  // Keep the grid still while comparing shades. Pin the selection only when collapsed.
  if (!expanded && current && !quick.includes(current)) quick[quick.length - 1] = current;
  const value = current?.name ?? chosen?.name ?? (profile ? "Choose a shade" : hex.toUpperCase());
  const choose = (one: Filament) => onChoose(profile ? { ...one, profile: profile.name } : one);
  return (
    <fieldset ref={field} className="colours material-colours" aria-label="Colour" disabled={disabled}>
      <legend>Colour <span aria-live="polite">{value}</span></legend>
      <div><SwatchGrid rows={quick} name={palette} current={current} choose={choose} /></div>
      {rows.length > quick.length || more ? <>
        {expanded ? <fieldset className="material-more" id={`${palette}-more`} aria-label="More colours">
          <div className="material-samples"><SwatchGrid rows={rows.filter((one) => !quick.includes(one))} name={palette} current={current} choose={choose} /></div>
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

export function SwatchGrid({ rows, name, current, choose }: {
  rows: Filament[];
  name: string;
  current: Filament | undefined;
  choose: (one: Filament) => void;
}) {
  return rows.map((one) => <label key={one.id || one.name} data-hint={one.name}>
    <input type="radio" name={name} aria-label={one.name} checked={current === one} onChange={() => choose(one)} />
    <i style={{ background: sample(one) }} data-pale={pale(one.hexes[0] ?? "") || undefined}>{current === one ? <Sign name="tick" /> : null}</i>
  </label>);
}

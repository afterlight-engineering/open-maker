import { useEffect, useId, useState } from "react";
import { ask } from "../api/client";
import type { Filament, Printer } from "../api/types";
import { NATIVE_SLICERS, preferredSlicer, type SlicerDevice } from "../printing/devices";
import { profileFor, type FilamentProfile } from "./FilamentProfiles";
import { plain, Swatches } from "./Swatches";
import { Sign } from "../shell/signs";
import { COLOURS } from "../lib/colours";
import { pale } from "./lit";
import { MoreColours } from "./MoreColours";

interface ColourProps {
  revision?: { design: string; number: number };
  printer?: Pick<Printer, "name" | "kind"> | null | undefined;
  slicer?: string | undefined;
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
}

/** What the design or one of its parts is shown in: the filament that fits it, until somebody chooses another one here. */
export function Colour({ revision, printer, slicer, filament: its, hex, part, paintsAll = false, rests, filaments, onPaint }: ColourProps) {
  const filament = its?.maker && !paintsAll ? its : null; // of many colours, no single one is said to be it
  const chosen = filament || paintsAll ? null : hex;
  const group = useId();
  const profile = useProfile(revision?.design, revision?.number, printer?.kind === "filament" ? printer.name : "", slicer, its);
  if (profile) return <>
    <Swatches key={profile.name} profile={profile} material={profile.material} chosen={paintsAll ? null : its}
      hex={hex} paintsAll={paintsAll} disabled={rests} onChoose={onPaint} />
    {filaments ? <MoreColours library chosen={null} rests={rests} onChoose={(one) => {
      // An optional design colour never changes the material or preset.
      onPaint({ ...plain(one.hexes[0]!, one.name, profile.material), profile: profile.name, hexes: one.hexes, finish: one.finish });
    }} /> : null}
  </>;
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
      {filaments ? <MoreColours chosen={filament?.profile ? null : filament} rests={rests} onChoose={onPaint} /> : null}
    </>
  );
}

/** Only a known local printer needs a palette. Never open a printer connection from Adjust. */
function useProfile(design: string | undefined, number: number | undefined, model: string, selected: string | undefined, chosen: Filament | undefined) {
  const [result, setResult] = useState<{ model: string; selected: string | undefined; list: FilamentProfile[] }>();
  useEffect(() => {
    if (!model || !design || !number) return;
    const controller = new AbortController();
    const { signal } = controller;
    const load = async () => {
      const { slicers } = await ask<{ slicers: SlicerDevice[] }>("/api/printing", undefined, signal);
      const engine = preferredSlicer(slicers, selected);
      if (signal.aborted || !engine?.native || !NATIVE_SLICERS.includes(engine.id)) return [];
      const { filaments } = await ask<{ filaments: FilamentProfile[] }>("/api/printing/filaments", { design, number, printer: model, slicer: engine.id }, signal);
      return filaments;
    };
    void load().then((list) => { if (!signal.aborted) setResult({ model, selected, list }); })
      .catch(() => { if (!signal.aborted) setResult(undefined); });
    return () => controller.abort();
  }, [design, number, model, selected]);
  if (result && result.selected === selected && result.model === model) return profileFor(result.list, chosen?.material || "PLA", chosen);
}

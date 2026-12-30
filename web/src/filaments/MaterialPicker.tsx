import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Filament, Filaments } from "../api/types";
import { Swatches } from "./Swatches";
import { said } from "../state";
import { defaultFilamentBrand, FilamentBrand } from "./FilamentBrand";
import { FilamentProfiles, type ProfileChoices } from "./FilamentProfiles";

const MINE = "My filaments";
const BASIC = "Basic colours";
const BASE = ["PLA", "PETG", "TPU", "ABS", "ASA", "PA", "PC"];
type Colours = { key: string; rows: Filament[]; more: number; error?: string };

export function MaterialPicker({ profiles, chosen, hex, material, designMaterial, currentBrand, defaultBrand = "Bambu Lab", caption, catalogued = true, disabled = false, onChoose, onMaterial }: {
  profiles?: ProfileChoices;
  chosen?: Filament | null;
  hex: string;
  material?: string;
  designMaterial?: string;
  currentBrand?: string;
  defaultBrand?: string;
  caption?: string;
  catalogued?: boolean;
  disabled?: boolean;
  onChoose: (one: Filament, brand: string) => void;
  onMaterial?: (material: string, brand: string) => void;
}) {
  const [catalogue, setCatalogue] = useState<Filaments>();
  const [catalogueError, setCatalogueError] = useState("");
  const [selection, select] = useState<{ brand: string; material: string }>();
  const [result, setResult] = useState<Colours>();
  const [loading, setLoading] = useState("");

  useEffect(() => {
    if (profiles || !catalogued) return;
    let here = true;
    void api.filaments().then((next) => { if (here) setCatalogue(next); }, (error: unknown) => { if (here) setCatalogueError(said(error)); });
    return () => { here = false; };
  }, [catalogued, profiles]);

  const brands = catalogue?.makers ?? [];
  const useCatalogue = !profiles && catalogued && catalogue?.on !== false;
  const brandOf = (name: string | undefined) => brands.find((one) => one.name === name);
  const savedBrand = currentBrand === MINE || currentBrand === BASIC ? currentBrand : brandOf(currentBrand)?.name;
  const brand = useCatalogue ? selection?.brand ?? savedBrand ?? brandOf(chosen?.maker)?.name ?? brandOf(defaultFilamentBrand())?.name ?? brandOf(defaultBrand)?.name ?? brands[0]?.name ?? (catalogue?.mine.length ? MINE : catalogue ? BASIC : "") : "";
  const materialsFor = (name: string) => name === MINE ? catalogue?.mine.map((one) => one.material) ?? []
    : brandOf(name)?.lines.map((one) => one.material ?? one.line) ?? [];
  const kinds = [...new Set(materialsFor(brand))].filter(Boolean);
  const requested = selection?.material ?? (material || chosen?.material || "PLA");
  const effective = profiles ? material || "PLA" : kinds.length && !kinds.includes(requested) ? kinds[0]! : requested;
  const materials = kinds.length ? kinds : [...new Set([...BASE, effective, ...(designMaterial ? [designMaterial] : [])])];
  const lookup = useCatalogue && !!brand && brand !== MINE && brand !== BASIC;
  const key = JSON.stringify([brand, effective]);
  const matched = result?.key === key ? result : undefined;

  useEffect(() => {
    if (!profiles && onMaterial && (!catalogued || catalogue) && (brand !== currentBrand || effective !== material)) onMaterial(effective, brand);
  }, [profiles, onMaterial, catalogued, catalogue, brand, currentBrand, effective, material]);

  useEffect(() => {
    if (!lookup) return;
    let here = true;
    void api.findFilaments({ maker: brand, material: effective }).then(({ groups, more }) => {
      if (here) setResult({ key, rows: groups.flatMap((one) => one.colours), more });
    }, (error: unknown) => {
      if (here) setResult({ key, rows: [], more: 0, error: said(error) });
    });
    return () => { here = false; };
  }, [lookup, brand, effective, key]);

  const next = () => {
    if (!matched?.more || loading === key) return;
    setLoading(key);
    void api.findFilaments({ maker: brand, material: effective, offset: matched.rows.length }).then(({ groups, more }) => {
      setResult((previous) => previous?.key === key ? { key, rows: [...previous.rows, ...groups.flatMap((one) => one.colours)], more } : previous);
    }, (error: unknown) => {
      setResult((previous) => previous?.key === key ? { ...previous, error: said(error) } : previous);
    }).finally(() => setLoading((previous) => previous === key ? "" : previous));
  };

  const choose = (nextBrand: string, nextMaterial: string) => {
    const choices = materialsFor(nextBrand).filter(Boolean);
    const matching = choices.length && !choices.includes(nextMaterial) ? choices[0]! : nextMaterial;
    select({ brand: nextBrand, material: matching });
    onMaterial?.(matching, nextBrand);
  };

  const available = brand === MINE ? catalogue?.mine.filter((one) => one.material === effective) ?? [] : matched?.rows ?? [];
  const error = catalogueError || matched?.error;
  return (
    <fieldset className="material-picker" aria-label={caption ?? "Filament"} disabled={disabled}>
      {caption ? <legend>{caption}</legend> : null}
      {profiles ? <FilamentProfiles {...profiles} /> : <div className="material-fields">
        {useCatalogue ? <FilamentBrand labelled label="Filament brand" value={brand}
          brands={[...brands.map(({ name }) => name), ...(catalogue?.mine.length ? [MINE] : []), ...(catalogue ? [BASIC] : [])]}
          disabled={!catalogue} onChange={(name) => choose(name, effective)} /> : null}
        <FilamentBrand labelled label="Material" value={effective} brands={materials} onChange={(kind) => choose(brand, kind)} />
      </div>}
      {(!profiles || !!profiles.selected?.colours?.length) && <Swatches key={profiles?.selected?.name ?? key} profile={profiles?.selected} chosen={chosen} hex={hex}
        material={effective} available={available} onChoose={(one) => onChoose(one, brand)}
        more={matched?.more ? <button type="button" className="link" disabled={loading === key} onClick={next}>{loading === key ? "Loading colours…" : "Load more colours"}</button> : null} />}
      {error ? <p className="hint red" role="alert">{error}</p> : null}
    </fieldset>
  );
}

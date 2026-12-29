import { useEffect, useState } from "react";
import { api } from "../api/client";
import { Choice } from "../components/Choice";
import { keep, kept } from "../lib/kept";
import { said } from "../state";
import "./filaments.css";

const BRAND = "open-maker.default-filament-brand";
const BAMBULAB = "Bambu Lab";

export function defaultFilamentBrand() {
  const value = kept(BRAND);
  return typeof value === "string" && value ? value : BAMBULAB;
}

export function FilamentBrand({ label, value, brands, onChange, disabled = false, favourites = false, labelled = false }: {
  label: string;
  value: string;
  brands: string[];
  onChange: (value: string) => void;
  disabled?: boolean;
  favourites?: boolean;
  labelled?: boolean;
}) {
  const search = label === "Material" ? "Search materials" : "Search brands";
  const options = brands.map((name) => ({ value: name, name }));
  if (favourites) options.unshift({ value: "mine", name: "My filaments" });
  return (
    <Choice label={label} value={value} options={options} choose={onChange} compact={!labelled}
      disabled={disabled || !options.length} placeholder="Loading…" search={options.length > 8 ? search : undefined} />
  );
}

export function FilamentBrandPreference() {
  const [brand, setBrand] = useState(defaultFilamentBrand);
  const [brands, setBrands] = useState<string[]>([]);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    let open = true;
    void api.filaments().then(({ makers }) => {
      if (open) setBrands(makers.map(({ name }) => name));
    }, (error: unknown) => { if (open) setProblem(said(error)); });
    return () => { open = false; };
  }, []);
  return (
    <section>
      <h3>Default filament brand</h3>
      <FilamentBrand label="Default filament brand" value={brands.includes(brand) ? brand : brands.includes(BAMBULAB) ? BAMBULAB : brands[0] ?? ""} brands={brands} disabled={!brands.length} onChange={(name) => {
        if (keep(BRAND, name)) { setBrand(name); setProblem(""); }
        else setProblem("This app couldn't save your preference.");
      }} />
      {problem ? <p className="hint red" role="alert">{problem}</p> : null}
    </section>
  );
}

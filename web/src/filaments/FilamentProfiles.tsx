import type { Filament } from "../api/types";
import { Choice } from "../components/Choice";
import { toLab } from "../themes/oklch";

export interface FilamentProfile {
  name: string;
  material: string;
  vendor?: string;
  plates?: string[];
  colours?: Filament[];
  colour_source?: string;
  match?: { id: string; distance: number; close: boolean };
}

export function matchedShade(profile: FilamentProfile) {
  return profile.colours?.find((one) => one.id === profile.match?.id);
}

/** Only suggest profiles the current slicer can use without changing material or plate. */
export function otherBrands(list: FilamentProfile[], selected: FilamentProfile, hex: string, plate?: string) {
  const best = new Map<string, { profile: FilamentProfile; shade: Filament; distance: number }>();
  const target = toLab(hex);
  for (const profile of list) {
    const vendor = profile.vendor?.toLowerCase();
    if (!vendor || vendor === "generic" || vendor === selected.vendor?.toLowerCase() || profile.material !== selected.material) continue;
    if (plate ? !profile.plates?.includes(plate) : profile.plates && !profile.plates.length) continue;
    for (const shade of profile.colours ?? []) {
      if (shade.hexes.length !== 1) continue;
      const sample = toLab(shade.hexes[0]!);
      const distance = Math.hypot(target.l - sample.l, target.a - sample.a, target.b - sample.b);
      if (distance < (best.get(vendor)?.distance ?? Infinity)) best.set(vendor, { profile, shade, distance });
    }
  }
  return [...best.values()].sort((a, b) => a.distance - b.distance).slice(0, 2);
}

export function profileFor(list: FilamentProfile[], material: string, name?: string) {
  const matching = list.filter((one) => one.material === material);
  return matching.find((one) => one.name === name) ?? matching[0];
}

export interface ProfileChoices {
  list: FilamentProfile[];
  draft?: { material: string; filament: string } | undefined;
  selected: FilamentProfile | undefined;
  plate: string | undefined;
  choosePlate: (name: string) => void;
  chooseMaterial: (material: string) => void;
  chooseProfile: (name: string) => void;
}

export const shortName = (name: string) => name.split("@")[0]!.trim() || name;

/** Hide the machine suffix only if the visible names still distinguish every profile. */
export function FilamentProfiles({ list, selected, draft, plate, choosePlate, chooseMaterial, chooseProfile }: ProfileChoices) {
  const materials = [...new Set(list.map((one) => one.material))];
  const material = selected?.material ?? draft?.material ?? "";
  const matching = list.filter((one) => one.material === material);
  const counts = new Map<string, number>();
  for (const { name } of matching) counts.set(shortName(name), (counts.get(shortName(name)) ?? 0) + 1);
  const options = matching.map(({ name, vendor }) => ({
    value: name, name: counts.get(shortName(name)) === 1 ? shortName(name) : name,
    keywords: vendor?.toLowerCase() === "numakers" ? "Numakers Newmakers" : vendor ?? "",
  }));
  return <>
    <div className="material-fields profile-fields">
      <Choice label="Material" value={material} choose={chooseMaterial} disabled={!materials.length}
        search={materials.length > 8 ? "Search materials" : undefined} placeholder={material || "Choose a material"}
        noMatches="No matching material. Search brands in Filament profile."
        options={materials.map((name) => ({ name, value: name }))} />
      {selected?.plates ? <Choice label="Build plate" value={plate ?? ""} choose={choosePlate} disabled={!selected.plates.length}
        placeholder="Choose a plate" options={selected.plates.map((name) => ({ name, value: name }))} />
        : draft && plate ? <Choice label="Build plate" value="" disabled placeholder={plate} options={[]} choose={choosePlate} /> : null}
    </div>
    <Choice label="Filament profile" value={selected?.name ?? ""} choose={chooseProfile}
      disabled={!matching.length} placeholder={draft ? shortName(draft.filament) : "Choose one"} search="Search filament profiles" options={options}
      noMatches={`No matching ${material} profile for this printer and nozzle in the selected slicer.`} />
  </>;
}

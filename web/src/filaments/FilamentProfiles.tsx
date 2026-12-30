import type { Filament } from "../api/types";
import { Choice } from "../components/Choice";

export interface FilamentProfile {
  name: string;
  material: string;
  vendor?: string;
  plates?: string[];
  colours?: Filament[];
}

/** A saved name or swatch is a preference, never a source of settings. */
export function profileFor(list: FilamentProfile[], material: string, chosen?: Filament | null) {
  const matching = list.filter((one) => one.material === material);
  return matching.find((one) => one.name === chosen?.profile)
    ?? matching.find((one) => chosen?.id && one.colours?.some(({ id }) => id === chosen.id))
    ?? matching[0];
}

export interface ProfileChoices {
  list: FilamentProfile[];
  selected: FilamentProfile | undefined;
  plate: string | undefined;
  choosePlate: (name: string) => void;
  chooseMaterial: (material: string) => void;
  chooseProfile: (name: string) => void;
}

const shortName = (name: string) => name.split("@")[0]!.trim() || name;

/** Hide the machine suffix only if the visible names still distinguish every profile. */
export function FilamentProfiles({ list, selected, plate, choosePlate, chooseMaterial, chooseProfile }: ProfileChoices) {
  const materials = [...new Set(list.map((one) => one.material))];
  const matching = list.filter((one) => one.material === selected?.material);
  const counts = new Map<string, number>();
  for (const { name } of matching) counts.set(shortName(name), (counts.get(shortName(name)) ?? 0) + 1);
  const options = matching.map(({ name }) => ({
    value: name, name: counts.get(shortName(name)) === 1 ? shortName(name) : name,
  }));
  return <>
    <div className="material-fields profile-fields">
      <Choice label="Material" value={selected?.material ?? ""} choose={chooseMaterial} disabled={!materials.length}
        search={materials.length > 8 ? "Search materials" : undefined} placeholder="Choose a material"
        options={materials.map((name) => ({ name, value: name }))} />
      {selected?.plates ? <Choice label="Build plate" value={plate ?? ""} choose={choosePlate} disabled={!selected.plates.length}
        placeholder="Choose a plate" options={selected.plates.map((name) => ({ name, value: name }))} /> : null}
    </div>
    <Choice label="Filament profile" value={selected?.name ?? ""} choose={chooseProfile}
      disabled={!selected} search="Search filament profiles" options={options} />
  </>;
}

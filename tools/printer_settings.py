"""Writes `open_maker/parts/printer/bambu-lab-a1.json`: what a 3MF says about the printer, so that Bambu Studio and OrcaSlicer
open it as a project, with the settings of a design and a filament for each of its colours.

    python3 tools/printer_settings.py PROJECT.3mf [PROFILES]

PROJECT.3mf is a project that Bambu Studio saved for the printer. PROFILES is Bambu Studio's folder of profiles, on a Mac
`/Applications/BambuStudio.app/Contents/Resources/profiles/BBL`. Every setting of the process is put back to the process that
the project names, as Bambu Studio has it, so that only a design changes it. The filament of the first slot is kept for every
slot: a design's 3MF changes only its colour.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "open_maker" / "parts" / "printer" / "bambu-lab-a1.json"
MAC = Path("/Applications/BambuStudio.app/Contents/Resources/profiles/BBL")
_META = {"type", "instantiation", "inherits", "setting_id", "name", "from", "description", "version", "is_custom_defined"}
# Worked out again for each file: how many filaments there are, and what goes with that
_COUNTED = {"different_settings_to_system", "inherits_group", "flush_volumes_matrix", "filament_colour", "filament_multi_colour", "filament_self_index"}
_EACH = {"filament_colour_type"}  # one for each filament, also where a project has kept only the first
_PLACES = {"printable_area", "head_wrap_detect_zone", "bed_exclude_area", "thumbnail_size"}  # lists of points, not one value for each filament


def preset(profiles: Path, kind: str, name: str) -> dict:
    """A preset with all it inherits."""

    found = next(profiles.joinpath(kind).rglob(f"{name}.json"), None)
    if found is None:
        raise SystemExit(f"Bambu Studio has no {kind} called {name!r} in {profiles}.")
    said = json.loads(found.read_text(encoding="utf-8"))
    return {**(preset(profiles, kind, said["inherits"]) if said.get("inherits") else {}), **said}


def main(project: Path, profiles: Path) -> None:
    with zipfile.ZipFile(project) as packed:
        config = json.loads(packed.read("Metadata/project_settings.config"))
    filaments = len(config["filament_colour"])
    if filaments < 3:  # with two, a setting of the printer for normal and silent, such as machine_max_speed_x, would look like one of each filament
        raise SystemExit("Save the project with three filaments or more, so that the settings of a filament can be told from the others.")
    process = {key: value for key, value in preset(profiles, "process", config["print_settings_id"]).items() if key not in _META and key in config and not key.endswith("_settings_id")}
    each = ({key for key, value in config.items() if isinstance(value, list) and len(value) == filaments and key not in _PLACES} | (_EACH & set(config))) - _COUNTED
    settings = {key: value for key, value in config.items() if key not in each | _COUNTED} | {key: value for key, value in process.items() if key not in each}
    out = {
        "from": f"Bambu Studio {config.get('version', '')}: {config['printer_settings_id']}, {config['print_settings_id']}, {config['filament_settings_id'][0]}",
        "settings": dict(sorted(settings.items())),
        "filament": {key: config[key][0] for key in sorted(each)},
    }
    HERE.parent.mkdir(parents=True, exist_ok=True)
    HERE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{HERE}: {len(settings)} settings, {len(each)} for each filament")


if __name__ == "__main__":
    if not 2 <= len(sys.argv) <= 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) == 3 else MAC)

"""How a design wants its parts printed, and what a 3MF says of that so that Bambu Studio and OrcaSlicer open it as a project.

A part may say ``"print": {"walls": 8, "infill": 100, "layer_height": 0.12}``, and the program may declare ``PRINT`` beside
``PARAMS``: the same words, for every part that doesn't say otherwise. Only the words of :data:`NUMBERS` and :data:`WORDS` are
taken, each within its range. Anything else is refused, so that nothing reaches the slicer that Open Maker hasn't read.

The project starts from ``printer/bambu-lab-a1.json`` (``tools/printer_settings.py``): the 0.20 mm Standard process of a
0.4 mm nozzle on a Bambu Lab A1, with only what the design changes, and a PLA+ filament in every slot, each slot in the
colour of a filament of the design. The settings go along when the person switches to their own printer. Other materials
need other temperatures, so then the 3MF carries no settings and the slicer keeps its own.

What a design doesn't say, Open Maker gives where the part needs it (:func:`wanted`): supports when much of it hangs, a brim when
it stands on little or is taller than it is wide. These are AutoSlicer's rules (Nidavellir, MIT), measured as the print
check measures. A part that needs nothing gets nothing.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

from .. import checks
from ..engine.errors import MakerError
from ..engine.geometry import is_number
from ..engine.stl import Triangle
from ..filaments.filament import Filament

PRINTER = Path(__file__).resolve().parent / "printer" / "bambu-lab-a1.json"
# Each word as a design says it: its name in Bambu Studio and OrcaSlicer, the least, the most, and whether it is a whole number
NUMBERS: dict[str, tuple[tuple[str, ...], float, float, bool]] = {
    "layer_height": (("layer_height",), 0.08, 0.4, False),  # mm. Bambu Studio refuses more than the nozzle, 0.4; from 0.28 on it only warns
    "walls": (("wall_loops",), 1, 20, True),
    "infill": (("sparse_infill_density",), 0, 100, True),  # in percent
    "top_layers": (("top_shell_layers",), 0, 50, True),
    "bottom_layers": (("bottom_shell_layers",), 0, 50, True),
    "top_thickness": (("top_shell_thickness",), 0, 10, False),  # mm: at least this much on top, whatever top_layers says
    "brim": (("brim_width",), 0, 30, False),  # in mm around the part; 0 is none
    "brim_gap": (("brim_object_gap",), 0, 5, False),  # mm between the part and its brim
    "outer_wall_speed": (("outer_wall_speed",), 10, 600, False),  # mm/s
    "inner_wall_speed": (("inner_wall_speed",), 10, 600, False),
    "infill_speed": (("sparse_infill_speed",), 10, 600, False),
    "solid_infill_speed": (("internal_solid_infill_speed",), 10, 600, False),
    "gap_infill_speed": (("gap_infill_speed",), 10, 600, False),
    "top_surface_speed": (("top_surface_speed",), 10, 600, False),
    # over an overhang of 10-25 %, 25-50 %, 50-75 % and 75-100 % of the line width; 0 is as fast as the wall
    "overhang_1_4_speed": (("overhang_1_4_speed",), 0, 600, False),
    "overhang_2_4_speed": (("overhang_2_4_speed",), 0, 600, False),
    "overhang_3_4_speed": (("overhang_3_4_speed",), 0, 600, False),
    "overhang_4_4_speed": (("overhang_4_4_speed",), 0, 600, False),
    "outer_wall_acceleration": (("outer_wall_acceleration",), 100, 20000, False),  # mm/s², for the whole plate
    "acceleration": (("default_acceleration",), 100, 20000, False),  # mm/s², for the whole plate
    # mm, every line but the first layer's
    "line_width": (("line_width", "outer_wall_line_width", "inner_wall_line_width", "sparse_infill_line_width", "internal_solid_infill_line_width", "top_surface_line_width", "support_line_width"), 0.1, 1.2, False),
    "min_bead_width": (("min_bead_width",), 10, 100, True),  # in percent of the line width, for arachne
    "bottom_colour_layers": (("bottom_color_penetration_layers",), 0, 50, True),  # how deep the colour of a bottom goes, in layers
    "support_top_gap": (("support_top_z_distance",), 0, 2, False),  # mm, where supports would be
    "support_bottom_gap": (("support_bottom_z_distance",), 0, 2, False),
    "support_angle": (("support_threshold_angle",), 0, 90, True),  # degrees: steeper than this needs no support
}
# Bambu Studio and OrcaSlicer take these for the whole plate only, not for one object: only PRINT may say them
PLATE = {"outer_wall_acceleration", "acceleration"}
WORDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "infill_pattern": ("sparse_infill_pattern", ("grid", "gyroid", "zig-zag", "line", "cubic", "honeycomb", "triangles", "lightning", "concentric", "adaptivecubic")),
    "seam": ("seam_position", ("aligned", "back", "nearest", "random")),
    "wall_generator": ("wall_generator", ("classic", "arachne")),
    "supports": ("enable_support", ("none", "tree", "normal")),  # with support_type, see slicer()
}
_PERCENT = {"infill", "min_bead_width"}
SUPPORTED = 0.08  # of a part's surface hanging in the air, from here on it gets supports: AutoSlicer's "medium" overhang
_FULL = ("zig-zag", "concentric")  # the patterns that slicers print at 100 %. A grid, the usual one, they refuse there
_SETTLED = {"PLA", "PLA+", ""}  # the materials that the settings of the filament fit. "": a colour that is no filament, printed in plain PLA
APPLICATION = "BambuStudio-02.05.00.66"  # Bambu Studio reads the settings of a 3MF only from itself, and OrcaSlicer from it too
# What a project names of PRINTER: what kind of file it is, and the presets that its settings change. Without a printer,
# Bambu Studio makes one up and names it after the file, with none of a real printer's settings
_NAMED = ("from", "name", "version", "printer_settings_id", "print_settings_id")


def read(said: Any, whose: str, plate: bool = False) -> dict[str, Any] | None:
    """The settings as the design gave them, checked. ``whose`` begins each complaint, such as “Lithophane”: print, or PRINT.

    ``plate``: for all of it, as PRINT is. A part may not say what a slicer only takes for the whole plate (:data:`PLATE`).
    """

    if said is None or said == {}:
        return None
    if not isinstance(said, dict):
        raise MakerError(422, "bad_parts", f"{whose} is a map of settings, like {{\"walls\": 3, \"infill\": 15}}.")
    found: dict[str, Any] = {}
    for key, value in said.items():
        if key in PLATE and not plate:
            raise MakerError(422, "bad_parts", f"{whose}.{key} is for the whole plate in Bambu Studio and OrcaSlicer, not for one part. Say it in PRINT.")
        if key in NUMBERS:
            _, low, high, whole = NUMBERS[key]
            if not is_number(value) or isinstance(value, bool) or (whole and value != int(value)) or not low <= value <= high:
                kind = "a whole number" if whole else "a number"
                raise MakerError(422, "bad_parts", f"{whose}.{key} is {kind} from {low:g} to {high:g}.")
            found[key] = int(value) if whole else float(value)
        elif key in WORDS:
            if value not in WORDS[key][1]:
                raise MakerError(422, "bad_parts", f"{whose}.{key} is one of {', '.join(WORDS[key][1])}.")
            found[key] = value
        else:
            raise MakerError(422, "bad_parts", f"{whose} knows no {str(key)[:40]!r}. It knows {', '.join([*NUMBERS, *WORDS])}.")
    if found.get("infill") == 100 and found.setdefault("infill_pattern", _FULL[0]) not in _FULL:
        raise MakerError(422, "bad_parts", f"{whose}.infill_pattern {found['infill_pattern']} doesn't work at 100 % infill. Say {' or '.join(_FULL)}, or leave it out.")
    return found


def wanted(triangles: list[Triangle]) -> dict[str, Any]:
    """What a part needs beyond the usual settings, lying as it is printed: supports when a good part of it hangs, a brim of 8 mm
    when it is taller than it is wide and of 5 mm when it stands on little. A few small overhangs, like the relief of a photo on
    a lithophane, get no supports: they would cover the whole face."""

    steady, hanging = checks.on_the_bed(triangles)
    corners = np.asarray(triangles, dtype=np.float64).reshape(-1, 3)
    x, y, z = (float(side) for side in corners.max(axis=0) - corners.min(axis=0))
    found: dict[str, Any] = {"supports": "tree"} if hanging >= SUPPORTED else {}
    if z > max(x, y) or not steady:
        found["brim"] = 8.0 if z > max(x, y) else 5.0
    return found


def of_program(code: str) -> dict[str, Any] | None:
    """``PRINT`` of the program, checked, or nothing. Read from its words, as ``PARAMS`` is: the box needn't run for it."""

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    node = next((one.value for one in tree.body if isinstance(one, (ast.Assign, ast.AnnAssign)) and any(isinstance(target, ast.Name) and target.id == "PRINT" for target in (one.targets if isinstance(one, ast.Assign) else [one.target]))), None)
    if node is None:
        return None
    try:
        said = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        raise MakerError(422, "custom_cad_refused", "PRINT must be a literal map of settings, like {\"walls\": 3}.") from None
    return read(said, "PRINT", plate=True)


def together(design: Mapping[str, Any] | None, own: dict[str, Any]) -> dict[str, Any]:
    """What one part says, as it prints with the design's PRINT. A part in another pattern, where PRINT fills everything
    at 100 %, gets zig-zag lines: slicers refuse any other pattern there, and at 100 % the pattern only turns the lines."""

    if (design or {}).get("infill") == 100 and "infill" not in own and own.get("infill_pattern", _FULL[0]) not in _FULL:
        return own | {"infill_pattern": _FULL[0]}
    return own


def slicer(settings: Mapping[str, Any]) -> dict[str, str]:
    """The settings with the names and the way of writing of Bambu Studio and OrcaSlicer."""

    found: dict[str, str] = {}
    for key, value in settings.items():
        if key == "supports":
            found |= {"enable_support": "0"} if value == "none" else {"enable_support": "1", "support_type": f"{value}(auto)"}
            continue
        if key in WORDS:
            found[WORDS[key][0]] = value
            continue
        written = f"{value}%" if key in _PERCENT else f"{value:g}"
        found |= dict.fromkeys(NUMBERS[key][0], written)
        if key == "brim":
            found["brim_type"] = "outer_only" if value > 0 else "no_brim"
    return found


def fits(filaments: Sequence[Filament | None]) -> bool:
    """Whether the settings of the filament in :data:`PRINTER` fit all of these."""

    return all(one is None or one.get("material", "") in _SETTLED for one in filaments)


def project(settings: Mapping[str, Any] | None, filaments: Sequence[Filament | None]) -> dict[str, Any]:
    """``Metadata/project_settings.config``: the presets it starts from, the design's ``PRINT``, and a slot for each filament,
    in its colour. Bambu Studio takes from the file only what ``different_settings_to_system`` lists, and the rest from the
    presets that it names, so nothing else of them is written. What is listed goes along when the person switches to their
    own printer. So every setting that the design says is listed, also where it is the A1's own, because another printer
    may have another."""

    kept = _printer()
    config: dict[str, Any] = {key: kept["settings"][key] for key in _NAMED}
    changed = []
    for key, value in slicer(settings or {}).items():
        before = kept["settings"].get(key)
        config[key] = [value] * len(before) if isinstance(before, list) else value
        changed.append(key)
    count = max(1, len(filaments))
    for key, value in kept["filament"].items():
        config[key] = [value] * count
    config["filament_colour"] = [((one or {}).get("hexes") or [kept["filament"]["default_filament_colour"] or "#F2F2F2"])[0].upper() for one in filaments] or ["#F2F2F2"]
    config["filament_multi_colour"] = list(config["filament_colour"])
    # each slot is named after the filament chosen for it, not after the preset that the values came from; the slicer finds
    # no preset by that name and keeps the values in the file, as Bambu Studio and OrcaSlicer both do
    config["filament_settings_id"] = [" ".join(part for part in ((one or {}).get(key) for key in ("maker", "line", "name")) if part) or "PLA" for one in filaments] or ["PLA"]
    config["filament_vendor"] = [(one or {}).get("maker") or "Generic" for one in filaments] or ["Generic"]
    config["filament_self_index"] = [str(at) for at in range(1, count + 1)]
    config["flush_volumes_matrix"] = ["0" if row == column else "280" for row in range(count) for column in range(count)]
    # what differs from the presets that it names: the process, each filament, the printer
    config["different_settings_to_system"] = [";".join(sorted(changed)), *[""] * count, ""]
    config["inherits_group"] = ["", *[""] * count, ""]
    return dict(sorted(config.items()))


@cache
def _printer() -> dict[str, Any]:
    return json.loads(PRINTER.read_text(encoding="utf-8"))

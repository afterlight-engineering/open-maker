"""How a design wants its parts printed, and what a 3MF says of that so that Bambu Studio and OrcaSlicer open it as a project.

A part may say ``"print": {"walls": 8, "infill": 100, "layer_height": 0.12}``, and the program may declare ``PRINT`` beside
``PARAMS``: the same words, for every part that doesn't say otherwise. Only the words of :data:`NUMBERS` and :data:`WORDS` are
taken, each within its range. Anything else is refused, so that nothing reaches the slicer that Open Maker hasn't read.

The project starts from ``printer/bambu-lab-a1.json`` (``tools/printer_settings.py``): Bambu Lab A1, 0.4 mm nozzle, the
0.20 mm Standard process and a PLA+ filament in every slot, each slot in the colour of a filament of the design. Other
materials need other temperatures, so then the 3MF carries no settings and the slicer keeps its own.

What a design doesn't say, Open Maker gives where the part needs it (:func:`wanted`): supports when much of it hangs, a brim when
it stands on little or is taller than it is wide. These are AutoSlicer's rules (Nidavellir, MIT), measured as the print
check measures. A part that needs nothing gets nothing, and then its slicer keeps its own printer.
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
    "layer_height": (("layer_height",), 0.04, 0.6, False),
    "walls": (("wall_loops",), 1, 20, True),
    "infill": (("sparse_infill_density",), 0, 100, True),  # in percent
    "top_layers": (("top_shell_layers",), 0, 50, True),
    "bottom_layers": (("bottom_shell_layers",), 0, 50, True),
    "brim": (("brim_width",), 0, 30, False),  # in mm around the part; 0 is none
    "outer_wall_speed": (("outer_wall_speed",), 10, 600, False),  # mm/s
    "inner_wall_speed": (("inner_wall_speed",), 10, 600, False),
    "infill_speed": (("sparse_infill_speed",), 10, 600, False),
    "outer_wall_acceleration": (("outer_wall_acceleration",), 100, 20000, False),  # mm/s²
    "line_width": (("outer_wall_line_width", "inner_wall_line_width"), 0.1, 1.2, False),  # mm, of the walls
    "min_bead_width": (("min_bead_width",), 10, 100, True),  # in percent of the line width, for arachne
}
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


def read(said: Any, whose: str) -> dict[str, Any] | None:
    """The settings as the design gave them, checked. ``whose`` begins each complaint, such as “Lithophane”: print, or PRINT."""

    if said is None or said == {}:
        return None
    if not isinstance(said, dict):
        raise MakerError(422, "bad_parts", f"{whose} is a map of settings, like {{\"walls\": 3, \"infill\": 15}}.")
    found: dict[str, Any] = {}
    for key, value in said.items():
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
    node = next((one.value for one in tree.body if isinstance(one, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "PRINT" for target in one.targets)), None)
    if node is None:
        return None
    try:
        said = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        raise MakerError(422, "custom_cad_refused", "PRINT must be a literal map of settings, like {\"walls\": 3}.") from None
    return read(said, "PRINT")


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
    """``Metadata/project_settings.config``: the printer, the design's ``PRINT``, and a slot for each filament, in its colour."""

    kept = _printer()
    config: dict[str, Any] = json.loads(json.dumps(kept["settings"]))
    changed = []
    for key, value in slicer(settings or {}).items():
        before = config.get(key)
        now: Any = [value] * len(before) if isinstance(before, list) else value
        if now != before:
            config[key] = now
            changed.append(key)
    count = max(1, len(filaments))
    for key, value in kept["filament"].items():
        config[key] = [value] * count
    config["filament_colour"] = [((one or {}).get("hexes") or [kept["filament"]["default_filament_colour"] or "#F2F2F2"])[0].upper() for one in filaments] or ["#F2F2F2"]
    config["filament_multi_colour"] = list(config["filament_colour"])
    config["filament_self_index"] = [str(at) for at in range(1, count + 1)]
    config["flush_volumes_matrix"] = ["0" if row == column else "280" for row in range(count) for column in range(count)]
    # what differs from the presets that it names: the process, each filament, the printer
    config["different_settings_to_system"] = [";".join(sorted(changed)), *[""] * count, ""]
    config["inherits_group"] = ["", *[""] * count, ""]
    return dict(sorted(config.items()))


@cache
def _printer() -> dict[str, Any]:
    return json.loads(PRINTER.read_text(encoding="utf-8"))

"""One filament, the way a design and *My filaments* keep it: whole, so that it stays when the list has it no more."""

from __future__ import annotations

import re
from typing import Any

Filament = dict[str, Any]
FINISHES = {"": "", "matte": "matte", "silk": "silk", "glossy": "glossy", "clear": "see-through", "glitter": "glitter", "marble": "marble", "glow": "glows in the dark"}
MAX_COLOURS = 12
# The names that our list of designs uses, and the page (web/src/lib/colours.ts). A program may give a part one of them as well.
COLOURS = {"Teal": "#7fb8ad", "White": "#f3f1ea", "Black": "#3a3b3d", "Grey": "#7d8791", "Red": "#c0392b", "Orange": "#e98b2d", "Olive": "#6b6a3c", "Pink": "#f2a9b8"}
_HEX = re.compile(r"#[0-9a-f]{6}\Z")


def sound(value: Any) -> Filament | None:
    """What stands in a file may have been written by anybody. This is what can be used of it, or nothing."""

    if not isinstance(value, dict) or not isinstance(value.get("hexes"), list) or not 0 < len(value["hexes"]) <= MAX_COLOURS:
        return None
    hexes = [one.lower() for one in value["hexes"] if isinstance(one, str) and _HEX.match(one.lower())]
    kept: Filament = {key: _words(value.get(key)) for key in ("id", "maker", "line", "name", "material", "fill")}
    if len(hexes) != len(value["hexes"]) or not kept["name"]:
        return None
    kept |= {"hexes": hexes, "finish": value["finish"] if isinstance(value.get("finish"), str) and value["finish"] in FINISHES else ""}
    for key, most in (("density", 25), ("nozzle", 600), ("bed", 300)):
        said = value.get(key)
        numbers = said if key != "density" and isinstance(said, list) else [said]
        if 0 < len(numbers) <= 2 and all(type(one) in (int, float) and 0 <= one <= most for one in numbers):
            kept[key] = said
    return kept


def _words(value: Any) -> str:
    return " ".join("".join(letter if letter.isprintable() else " " for letter in value).split())[:100] if isinstance(value, str) else ""


def name_of(one: Filament) -> str:
    return " · ".join(part for part in (one["maker"], one["line"], one["name"]) if part)


def values(one: Filament) -> str:
    """What the data says about the material. What it doesn't say is named as missing, so that nobody fills it in."""

    def between(key: str) -> str:
        return " to ".join(f"{number:g}" for number in one[key]) + " °C"

    says = [f"material {one['material']}" if one["material"] else ""]
    says += [f"with {one['fill']}" if one["fill"] else "", FINISHES[one["finish"]]]
    says += [f"nozzle {between('nozzle')}" if "nozzle" in one else "", f"bed {between('bed')}" if "bed" in one else "", f"{one['density']:g} g/cm³" if "density" in one else ""]
    missing = [what for what, key in (("nozzle temperature", "nozzle"), ("bed temperature", "bed"), ("density", "density")) if key not in one]
    return ", ".join(part for part in says if part) + (f". The data has no {' and no '.join(missing)} for it" if missing else "")

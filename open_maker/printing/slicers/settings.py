"""Read the selected slicer presets and flatten them into temporary CLI settings."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeGuard

from ...engine.errors import MakerError
from ...paths import stays

USES = {
    "looks": {"layer_height": "0.12", "wall_loops": "2"},
    "every_day": {"layer_height": "0.2", "wall_loops": "2", "sparse_infill_density": "15%"},
    "strong": {"layer_height": "0.2", "wall_loops": "4", "sparse_infill_density": "40%"},
}
# A nonzero temperature is the slicer's signal that a filament supports this surface.
PLATES = {
    "textured_plate_temp": "Textured PEI Plate", "hot_plate_temp": "High Temp Plate",
    "cool_plate_temp": "Cool Plate", "eng_plate_temp": "Engineering Plate",
    "supertack_plate_temp": "Supertack Plate", "textured_cool_plate_temp": "Textured Cool Plate",
}
PLATE_FIELDS = tuple(field + suffix for field in PLATES for suffix in ("", "_initial_layer"))
_LOCAL = re.compile(r"password|access_code|api_key|print_?host|host_(?:type|user|key)|token|serial_number|certificate|post_process", re.I)


def _missing() -> MakerError:
    return MakerError(422, "slicing_presets_missing", "This slicer has no compatible printer profile with these material and process settings. Try another slicer or material.")


def _name(value: Any) -> TypeGuard[str]:
    return isinstance(value, str) and 0 < len(value) <= 160 and not value.startswith(".") and not set(value) & set('/\\:"*?<>|') and stays(value)


def plain(name: str) -> str:
    return re.sub(r"[^a-z0-9+]", "", name.lower())


@dataclass(frozen=True)
class Presets:
    machine: dict[str, Any]
    process: dict[str, Any]
    filaments: tuple[dict[str, Any], ...]
    models: tuple[dict[str, str], ...] = ()
    bundles: tuple[Path, ...] = ()
    colour: str | None = None
    arranged: bool = False


def _sizes(value: Any) -> list[float]:
    found: list[float] = []
    for one in value if isinstance(value, list) else [value]:
        if isinstance(one, str) and re.fullmatch(r"\d*\.?\d+", one):
            one = float(one)
        if isinstance(one, (int, float)) and not isinstance(one, bool) and 0 < one <= 10:
            found.append(float(one))
    return found


def nozzle(presets: Presets) -> list[float]:
    return _sizes(presets.machine.get("nozzle_diameter"))


def layer_limits(presets: Presets) -> tuple[float, float]:
    nozzles = nozzle(presets)
    if not nozzles:
        return 0, 0
    minimum = max(_sizes(presets.machine.get("min_layer_height")), default=0)
    maximum = min(_sizes(presets.machine.get("max_layer_height")), default=min(nozzles) * 0.8)
    return minimum, maximum


def compatible(presets: Presets, preset: dict[str, str]) -> bool:
    minimum, maximum = layer_limits(presets)
    return minimum <= float(preset["layer_height"]) <= maximum

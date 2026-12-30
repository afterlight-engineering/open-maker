"""The Bambu colour chart shipped with the selected slicer, keyed by product, not material."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, TypeGuard

from ...engine.errors import MakerError
from ...filaments.filament import MAX_COLOURS, Filament
from ...paths import within
from ...words import understood
from .settings import plain

if TYPE_CHECKING:
    from pathlib import Path

    from .catalog import Model


def swatches(page: dict[str, Any], factory: Model | None, chart: dict[str, list[Filament]]) -> list[Filament]:
    if "filament_id" in page:
        value = page["filament_id"]
        return chart.get(value, []) if isinstance(value, str) else []
    # Orca's packed BBL profiles use setting IDs. GFSA00_04 is variant 04
    # of GFA00. A saved preset can inherit this exact factory profile.
    parent = page.get("inherits")
    if factory and factory.vendor.name == "BBL.opc" and isinstance(parent, str):
        setting = factory.filaments.get(parent, {}).get("setting_id")
        if isinstance(setting, str) and (match := re.fullmatch(r"GFS([A-Z][0-9]{2})(?:_[0-9]+)?", setting)):
            # Some variants reuse the setting ID of a different product.
            line = parent.partition(" @")[0].removeprefix("Bambu ")
            return [one for one in chart.get("GF" + match[1], []) if plain(one["line"]) == plain(line)]
    return []


def _label(word: Any) -> TypeGuard[str]:
    return isinstance(word, str) and 0 < len(word) <= 100 and bool(word.strip()) and word.isprintable()


def palette(root: Path) -> dict[str, list[Filament]]:
    try:
        path = within(root, "BBL/filament/filaments_color_codes.json")
        if not path.is_file() or path.stat().st_size > 2_000_000:
            return {}
        data = understood(path.read_bytes())
    except (OSError, ValueError, MakerError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        return {}

    result: dict[str, list[Filament]] = {}
    seen: set[str] = set()
    for row in data["data"]:
        if not isinstance(row, dict):
            continue
        code, item = row.get("fila_color_code"), row.get("fila_id")
        if not isinstance(code, str) or not re.fullmatch("[0-9]{5}", code) or not isinstance(item, str) or not re.fullmatch("GF[A-Z][0-9]{2}", item):
            continue
        names, line = row.get("fila_color_name"), row.get("fila_type")
        name = names.get("en") if isinstance(names, dict) else None
        if not _label(line) or not _label(name):
            continue
        values = row.get("fila_color")
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_COLOURS:
            continue
        if not all(isinstance(rgb, str) and re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", rgb) for rgb in values):
            continue
        key = f"bbl:{item}:{code}"
        if key in seen:
            continue
        seen.add(key)
        finish = next((kind for kind in ("matte", "silk", "marble", "glow") if kind in line.lower()), "")
        if not finish and any(len(rgb) == 9 and rgb[-2:].upper() != "FF" for rgb in values):
            finish = "clear"
        result.setdefault(item, []).append({"id": key, "maker": "Bambu Lab", "line": line, "name": name,
                                            "hexes": [rgb[:7].lower() for rgb in values], "finish": finish})
    return result

"""Only explicit protections survive a verified edit. Historical measurements are never evidence for a new mesh."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..designs import Design, Version, _read
from ..engine.errors import MakerError
from ..engine.geometry import is_number

Row = dict[str, Any]


@dataclass(frozen=True)
class Request:
    sizes: dict[str, float]
    checks: list[Row]
    keep: tuple[Row, ...] = ()
    source: str = "user"
    unresolved: tuple[str, ...] = ()
    fit: bool = False
    operations: tuple[Row, ...] = ()
    origin: float | None = None
    widths: tuple[float, ...] = ()
    program: str | None = None  # fresh local template only, never loaded from the intent record
    restore_on_miss: str | None = None


def parse(message: str, version: Version) -> Request:
    """Match the entire command. A missing target or extra qualification needs an answer."""
    number_mm = r"(-?\d{1,8}(?:\.\d{1,6})?)"
    bore = re.fullmatch(rf"/verify (\w+) {number_mm} mm clear-z {number_mm} {number_mm} {number_mm} {number_mm}", message)
    if bore:
        name, *args = bore.groups()
        if name in version.sizes and version.schema[name].get("kind", "length") == "length":
            value, x, y, low, high = map(float, args)
            if 0 < low <= high:
                check = {"metric": "clear_diameter_z", "x": x, "y": y, "min": low, "max": high}
                return Request({name: value}, [check])
    fit = message.startswith("/verify fit ")
    if fit:
        message = message.replace("/verify fit ", "/verify ", 1)
    match = re.fullmatch(rf"/verify (\w+) {number_mm} mm ([xyz])(?: keep ([xyz]))?", message)
    if match:
        name, number, axis, keep = match.groups()
        if name in version.sizes and version.schema[name].get("kind", "length") == "length":
            value = float(number)
            check = {"metric": "size_" + axis, "min": value, "max": value}
            if not keep and value > 0:
                return Request({name: value}, [check], fit=fit)
            if keep and keep != axis and value > 0:
                return Request({name: value}, [check], ({"metric": "size_" + keep},), fit=fit)
    return Request({}, [], unresolved=("Which length slider, value and finished axis? For example, /verify width 52 mm x",))


def previous(design: Design, before: Version) -> Row | None:
    about = _read(design.folder, str(before.number), "version.json")
    if "intent" not in about:
        return None
    value = about["intent"]
    if (
        not isinstance(value, dict)
        or set(value)
        != {"format", "design", "revision", "parent", "source", "requested", "assumed", "measured", "protected", "unresolved"}
        or type(value["format"]) is not int
        or value["format"] != 1
        or value["design"] != design.id
        or type(value["revision"]) is not int
        or value["revision"] != before.number
        or type(value["parent"]) is not int
        or not 0 < value["parent"] < before.number
        or not isinstance(value["source"], str)
        or not all(isinstance(value[k], list) and len(value[k]) <= 36 for k in ("assumed", "measured", "protected", "unresolved"))
        or value["unresolved"]
        or not isinstance(value["requested"], dict)
        or not all(isinstance(row, dict) for row in value["protected"])
        or not all(isinstance(row, dict) and is_number(row.get("measured")) for row in value["measured"])
    ):
        raise MakerError(409, "bad_intent", "The saved requirements cannot be read. Check the original version.")
    return value

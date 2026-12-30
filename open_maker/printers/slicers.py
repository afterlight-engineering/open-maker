"""Which printer a slicer on this computer is set to. It is looked up only when somebody presses the button for it.

Bambu Studio and OrcaSlicer keep that in one file with everything else, and codes and numbers of printers in the network can
stand in there, too. So only the name of the chosen printer is taken out of it (``presets.machine``), and from the page of that
printer how large it prints. The AI hears both once somebody takes that printer, the name only if it is on our list. Nothing
else leaves this file: no part of it is written down, shown or put into an error.
"""

from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path
from typing import Any

from ..paths import within
from ..words import understood
from .printer import Printer, listed, sound

NAMES = {"Bambu Studio": "BambuStudio", "OrcaSlicer": "OrcaSlicer"}  # and their folders
KEYS = ("printable_area", "printable_height", "extruder_printable_area")  # all that is read in the page of a printer
MAX_BYTES = 20_000_000
_NOZZLE = re.compile(r"\s+\d(?:\.\d+)? nozzle\Z")  # both name a printer together with it: “Bambu Lab A1 0.4 nozzle”


def where() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def found() -> list[dict[str, Any]]:
    """The printer that each of them is set to, with the ``slicer``. One whose size can't be found out is left out."""

    rows = []
    for slicer, folder in NAMES.items():
        presets = _read(where() / folder / f"{folder}.conf").get("presets")
        called = presets.get("machine") if isinstance(presets, dict) else None
        if isinstance(called, str) and (one := _printer(where() / folder, called)):
            rows.append({"slicer": slicer, **one})
    return rows


def _printer(home: Path, called: str) -> Printer | None:
    """The slicer knows how large it prints. The newest OrcaSlicer packs its pages, and then our list knows it."""

    known = next((one for one in listed().values() if _plain(one["name"]) == _plain(_NOZZLE.sub("", called))), None)
    said = _said(home, called)
    if said is None:
        return None
    size = _size(said) if said else known and known["size"]
    return sound({"name": known["name"] if known else "", "size": size})


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9+]", "", name.lower())


def _said(home: Path, name: Any) -> dict[str, Any] | None:
    """Inherit from the same account or a system profile. Never guess between accounts."""

    said: dict[str, Any] = {}
    users = list(home.glob("user/*/machine"))
    systems = list(home.glob("system/*/machine"))
    for _ in range(8):
        if not name:
            break
        for folders in (users, systems):
            matches = ((folder, page) for folder in folders if (page := _page(home, folder, name)))
            match = next(matches, None)
            if match is None:
                continue
            if next(matches, None) is not None:
                return None
            folder, page = match
            if folder in users:
                users = [folder]
            else:
                users, systems = [], [folder]
            break
        else:
            break
        said, name = {**{key: page[key] for key in KEYS if key in page}, **said}, page.get("inherits")
    return said


def _size(said: dict[str, Any]) -> list[float] | None:
    """With two nozzles, neither may reach all of the bed. Then it is as wide as the one that reaches further."""

    bed, high, each = _bounds(said.get("printable_area")), _number(said.get("printable_height")), said.get("extruder_printable_area")
    if not bed or not high:
        return None
    if "extruder_printable_area" not in said:
        return [bed[1] - bed[0], bed[3] - bed[2], high]
    if not isinstance(each, list) or not each:
        return None
    reach = []
    for one in each:
        if not isinstance(one, str) or not (area := _bounds(one.split(","))):
            return None
        width = min(bed[1], area[1]) - max(bed[0], area[0])
        depth = min(bed[3], area[3]) - max(bed[2], area[2])
        if width > 0 and depth > 0:
            reach.append((width, depth))
    return [*max(reach), high] if reach else None


def _page(home: Path, folder: Path, name: Any) -> dict[str, Any]:
    if not isinstance(name, str) or not name or name.startswith(".") or set(name) & set('/\\:"*?<>|\0'):
        return {}
    try:
        profile = within(folder, f"{name}.json")
        return _read(profile) if profile.resolve().is_relative_to(home.resolve()) else {}
    except (ValueError, OSError, RuntimeError):
        return {}


def _read(file: Path) -> dict[str, Any]:
    try:
        if not file.is_file() or file.stat().st_size > MAX_BYTES:
            return {}
        raw = file.read_text(encoding="utf-8")
        kept = understood(re.sub(r"\n# MD5 checksum (?:[a-fA-F0-9]{16}){1,2}\s*\Z", "", raw))
    except (OSError, ValueError, RecursionError):
        return {}
    return kept if isinstance(kept, dict) else {}


def _bounds(corners: Any) -> tuple[float, float, float, float] | None:
    """From the corners of the bed: ``["0x0", "256x0", "256x256", "0x256"]``. One that is round or has a corner cut off is none of ours."""

    if not isinstance(corners, list):
        return None
    try:
        points = {(float(x), float(y)) for x, y in (corner.split("x") for corner in corners)}
    except (AttributeError, TypeError, ValueError):
        return None
    if any(not math.isfinite(side) for pair in points for side in pair):
        return None
    across, along = sorted({x for x, _ in points}), sorted({y for _, y in points})
    return (across[0], across[1], along[0], along[1]) if len(points) == 4 and len(across) == len(along) == 2 else None


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None

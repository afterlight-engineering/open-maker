"""What the page asks for about a design in several parts. ``server.py`` hands over the addresses that begin like a version.

    /api/designs/<design>/<number>/parts        how they move, how they open, and whether they go together
    /api/designs/<design>/<number>/parts.zip    an STL for each
    /api/designs/<design>/<number>/parts/2.stl  the second one alone
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from ..designs import Design, Designs, Version
from ..engine.errors import MakerError, envelope
from ..files import file_name
from ..printers.printer import Room
from . import bed, look, save
from .measure import measured
from .named import Part, of

ASKED = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)/parts(?:/(\d+)\.stl|(\.zip))?\Z")


def answer(designs: Designs, path: str, room: Callable[[Design], Room]) -> tuple[str, bytes, dict[str, str]] | None:
    """The kind of the answer, the answer, and what else goes into its head. ``None`` if somebody else has to answer."""

    asked = ASKED.match(path)
    if not asked:
        return None
    design = designs.open(asked[1])
    version = designs.version(design, int(asked[2]))
    parts = of(version.posed, designs.triangles(design, version))
    if not parts:
        raise MakerError(404, "no_parts", "This design is in one part.")
    if asked[4]:
        return "application/zip", save.zipped(parts, design.title, version.number), saved_as(file_name(design.title, version.number, "zip"))
    if asked[3] is None:
        return "application/json; charset=utf-8", json.dumps(envelope(data=_about(design.id, version, parts, room(design))), ensure_ascii=False).encode("utf-8"), {}
    at = int(asked[3]) - 1
    if not 0 <= at < len(parts):
        raise MakerError(404, "no_parts", "This design has no such part.")
    return "model/stl", save.stl(parts[at]), saved_as(save.names(parts, design.title, version.number)[at])


def saved_as(name: str) -> dict[str, str]:
    return {"Content_Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"}


def _about(design: str, version: Version, parts: tuple[Part, ...], room: Room) -> dict[str, Any]:
    found = measured(design, version.number, parts)
    on_it = bed.laid(parts, room.size)
    return {
        "parts": [{"move": list(step.move), "begins": step.begins, "ends": step.ends, "opens": opens[0] if opens else None} for step, opens in zip(found.steps, found.opens, strict=True)],
        "together": look.together(parts, found),
        "bed": {"fits": on_it.beds == 1 and not on_it.too_large, "says": bed.says(on_it, room)},
    }

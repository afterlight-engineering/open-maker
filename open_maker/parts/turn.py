"""What a message to the AI, and the page, need of a design whether it is in one part or in several. So nobody else has to ask which."""

from __future__ import annotations

from typing import Any, cast

import numpy as np

from .. import checks, files
from ..designs import Design, Designs, Version
from ..engine import picture
from ..engine.geometry import binary_stl
from ..engine.stl import Triangle
from ..spot import Spot
from . import apart, look, rays, save
from .measure import measured
from .named import Part, of

ONE_SAYS = "Top left: from the front and right. Top right: the front. Bottom left: the right side. Bottom right: from the back."


def _parts(designs: Designs, design: Design, version: Version) -> tuple[Part, ...]:
    return of(version.posed, designs.triangles(design, version)) if version.parts else ()


def told(version: Version) -> dict[str, Any]:
    """What the AI hears of the parts after a drawing."""

    return {"parts": [{"name": part["name"], "size_mm": part["size_mm"], "lies_on": part["lies_on"]} for part in version.parts]} if version.parts else {}


def rows(designs: Designs, design: Design, version: Version) -> list[dict[str, str]]:
    """Will it print?"""

    parts = _parts(designs, design, version)
    return look.rows(parts, measured(design.id, version.number, parts)) if parts else checks.look(designs.triangles(design, version))


def sheet(designs: Designs, design: Design, version: Version) -> tuple[bytes, str]:
    """A picture of the design from several sides, and what is where in it."""

    parts = _parts(designs, design, version)
    if parts:
        return look.sheet_png(parts, measured(design.id, version.number, parts), tile=420), look.SHEET_SAYS
    return picture.sheet_png(designs.triangles(design, version), tile=420), ONE_SAYS


def at_the_spot(designs: Designs, design: Design, version: Version, spot: Spot) -> tuple[str, list[Triangle]]:
    """On which part the spot is, in words, and that part alone: with the others around it one might not see the spot."""

    parts = _parts(designs, design, version)
    if not parts:
        return "", designs.triangles(design, version)
    low, high = np.array(spot.low) - 0.05, np.array(spot.high) + 0.05

    def there(part: Part) -> int:
        """How many lines through the box around the spot meet the surface of this part inside it."""

        met, corners = 0, np.asarray(part.triangles, dtype=np.float64)
        for axis in range(3):
            lines = rays.grid(axis, low, high, 24)
            for ends in (inside := rays.through(corners, lines)).begin, inside.end:
                met += int(np.count_nonzero((ends >= low[axis]) & (ends <= high[axis])))
        return met

    part = max(parts, key=there)
    return f" It is on the part “{part.name}”.", part.triangles


def stands(designs: Designs, design: Design, version: Version) -> bytes:
    """The design as one sees it when it is opened, each joint as it stands at first: for the small pictures of the page."""

    parts = _parts(designs, design, version)
    if not any(part.bends for part in parts):
        return version.stl
    return binary_stl([face for _, faces in _standing(parts) for face in faces])


def standing(designs: Designs, design: Design, version: Version) -> list[tuple[str, list[Triangle]]]:
    """Each part by its name, as it stands when the design is opened. A design in one part is one without a name."""

    parts = _parts(designs, design, version)
    return _standing(parts) if parts else [("", designs.triangles(design, version))]


def _standing(parts: tuple[Part, ...]) -> list[tuple[str, list[Triangle]]]:
    if not any(part.bends for part in parts):
        return [(part.name, part.triangles) for part in parts]
    there = apart.posed(parts, [np.asarray(part.triangles, dtype=np.float64) for part in parts], apart.at_first(parts))
    return [(part.name, cast("list[Triangle]", [tuple(map(tuple, face)) for face in one.tolist()])) for part, one in zip(parts, there, strict=True)]


def three_mf(designs: Designs, design: Design, version: Version) -> bytes:
    parts = _parts(designs, design, version)
    return save.three_mf(parts, design.title, filament=design.filament, dressed=design.dressed) if parts else files.three_mf(designs.triangles(design, version), design.title, design.filament)

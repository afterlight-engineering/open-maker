"""What a message to the AI, and the page, need of a design whether it is in one part or in several. So nobody else has to ask which."""

from __future__ import annotations

from typing import Any

import numpy as np

from .. import checks, files
from ..designs import Design, Designs, Version
from ..engine import picture
from ..engine.geometry import binary_stl
from ..engine.stl import Triangle
from ..printers.printer import Room
from ..printing import resin_checks
from ..spot import Spot
from . import apart, look, rays, save
from .measure import measured
from .named import Part, of

ONE_SAYS = "Top left: from the front and right. Top right: the front. Bottom left: the right side. Bottom right: from the back."
ORTHO_SAYS = "Top left: the front straight on. Top right: from straight above. Bottom left: the right side straight on. Bottom right: from straight below."


def printable_parts(designs: Designs, design: Design, version: Version) -> tuple[Part, ...]:
    return of(version.posed, designs.triangles(design, version)) if version.parts else ()


def told(version: Version) -> dict[str, Any]:
    """What the AI hears of the parts after a drawing."""

    return {"parts": [{"name": part["name"], "size_mm": part["size_mm"], "lies_on": part["lies_on"]} for part in version.parts]} if version.parts else {}


def rows(designs: Designs, design: Design, version: Version, room: Room) -> list[dict[str, str]]:
    """Will it print, in a printer with this much room?"""

    parts = printable_parts(designs, design, version)
    found = look.rows(parts, measured(design.id, version.number, parts), room) if parts else checks.look(designs.triangles(design, version), room)
    if room.kind == "resin":
        # UVtools measures the whole plate, including supports shared between parts.
        ids = {key for key, _ in resin_checks.LABELS.values()}
        return [row for row in found if row["id"].split("-")[0] not in ids] + designs.resin_checks.rows(version, room)
    return found


def sheet(designs: Designs, design: Design, version: Version, *, orthographic: bool = False) -> tuple[bytes, str]:
    """A picture of the design from several sides, and what is where in it."""

    parts = printable_parts(designs, design, version)
    if orthographic:
        if parts:
            measured_parts = measured(design.id, version.number, parts)
            whole: list[Triangle] = [((a[0], a[1], a[2]), (b[0], b[1], b[2]), (c[0], c[1], c[2])) for one in apart.posed(parts, measured_parts.corners, apart.at_first(parts)) for a, b, c in one.tolist()]
            return picture.sheet_png(whole, tile=420, views=picture.ORTHO), ORTHO_SAYS
        return picture.sheet_png(designs.triangles(design, version), tile=420, views=picture.ORTHO), ORTHO_SAYS
    if parts:
        return look.sheet_png(parts, measured(design.id, version.number, parts), tile=420), look.SHEET_SAYS
    return picture.sheet_png(designs.triangles(design, version), tile=420), ONE_SAYS


def at_the_spot(designs: Designs, design: Design, version: Version, spot: Spot) -> tuple[str, list[Triangle]]:
    """On which part the spot is, in words, and that part alone: with the others around it one might not see the spot."""

    parts = printable_parts(designs, design, version)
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

    parts = printable_parts(designs, design, version)
    if not any(part.bends for part in parts):
        return version.stl
    there = apart.posed(parts, [np.asarray(part.triangles, dtype=np.float64) for part in parts], apart.at_first(parts))
    return binary_stl([tuple(map(tuple, face)) for one in there for face in one.tolist()])


def three_mf(designs: Designs, design: Design, version: Version, room: Room) -> bytes:
    parts = printable_parts(designs, design, version)
    return save.three_mf(parts, design.title, room.size, design.filament, design.dressed) if parts else files.three_mf(designs.triangles(design, version), design.title, design.filament)

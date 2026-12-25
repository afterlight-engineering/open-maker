"""A simple look at whether a shape will print. It measures the mesh, and says in plain words what it found, each time with the
number that it measured.

It is a first look and no promise. It does not measure how thin a wall is or how strong the part will be, and it knows
nothing about your printer except how large its bed is.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from . import pieces
from .engine.closed import open_edges
from .engine.stl import Triangle

BED_MM = (256.0, 256.0, 256.0)
ON_THE_BED_MM = 0.05
STEEPEST = float(np.cos(np.radians(44)))  # what leans out further than 46 degrees hangs: at 45 a drawn edge may be a little over
A_LITTLE_MM2 = 15.0  # hanging, which any printer bridges
LEANS_MM = 3.0  # a face that leans out no further than this over what is below, a step at a time, like a lithophane's photo
STEADY = 0.06  # of its shadow on the bed, less than this and a part easily comes loose


def look(triangles: list[Triangle], bed: tuple[float, float, float] = BED_MM, leaning: tuple[range, float] | None = None) -> list[dict[str, str]]:
    """``leaning``: which triangles lean out at most how far, like the face of a lithophane (relief.py). Up to ``LEANS_MM``
    the printer lays each layer a little further out on the one below, so that doesn't count as hanging in the air."""

    size, area, on_the_bed, down = _measured(triangles)
    return [_solid(triangles), _pieces(triangles), _fits(size, bed), _stands(area, on_the_bed, down), _hangs(triangles, area, on_the_bed, down, leaning)]


def on_the_bed(triangles: list[Triangle]) -> tuple[bool, float]:
    """Whether a part, lying as it is printed, stands steady, and how much of its surface hangs in the air as the check below
    counts it: none when that is little enough to bridge. Its slicer is told so (parts/printing.py)."""

    _, area, on_it, down = _measured(triangles)
    hanging = _hanging(triangles, area, on_it, down)
    return _stands(area, on_it, down)["status"] == "good", (hanging if hanging > A_LITTLE_MM2 else 0.0) / max(float(area.sum()), 1e-12)


def _measured(triangles: list[Triangle]) -> tuple[Any, Any, Any, Any]:
    """Its size, the area of each triangle, which of them lie on the bed, and how far each looks down."""

    corners = np.asarray(triangles, dtype=np.float64)
    low, high = corners.reshape(-1, 3).min(axis=0), corners.reshape(-1, 3).max(axis=0)
    across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    twice = np.linalg.norm(across, axis=1)
    return high - low, twice / 2, (corners[:, :, 2] < low[2] + ON_THE_BED_MM).all(axis=1), -across[:, 2] / np.maximum(twice, 1e-12)


def _row(name: str, label: str, good: bool, says: str) -> dict[str, str]:
    return {"id": name, "label": label, "status": "good" if good else "look", "says": says}


def _solid(triangles: list[Triangle]) -> dict[str, str]:
    """Nothing else becomes a version here. But a design may come from somebody else."""

    edges, missing = len(triangles) * 3 // 2, open_edges(triangles)
    if not missing:
        return _row("solid", "Closed all around", True, f"None of its {edges:,} edges is open.")
    return _row("solid", "Closed all around", False, f"{missing:,} of its {edges:,} edges are open, so a slicer may leave parts out.")


ENOUGH_AIR_MM = 0.35  # less, and two pieces that are printed in one go often stick together
SO_IT_MOVES = "leave 0.4 to 0.5 mm of air everywhere"


def _pieces(triangles: list[Triangle]) -> dict[str, str]:
    """Several are fine. What nothing carries isn't, nor a hinge that can't turn."""

    found = pieces.look(triangles)
    count = f"{found.count} piece{'s' if found.count != 1 else ''}"

    def at(spots: list[tuple[float, float, float]]) -> str:
        return ", ".join(f"({x:g}, {y:g}, {z:g})" for x, y, z in spots[:3])

    if found.stuck:
        return _row("pieces", "Pieces", False, f"1 piece, but something in it has only narrow air around it, about {found.air_mm:.2f} mm, like the pin of a hinge. It is joined to the rest somewhere, so it can't move until that is broken off. If it should move by itself, {SO_IT_MOVES}.")
    if found.count == 1:
        return _row("pieces", "Pieces", True, "1 piece: everything holds on to everything else.")
    if found.hanging:
        return _row("pieces", "Pieces", False, f"{count}, and {len(found.hanging)} of them hang{'s' if len(found.hanging) == 1 else ''} in the air, around {at(found.hanging)} mm. Nothing carries {'it' if len(found.hanging) == 1 else 'them'}.")
    if found.left_over:
        return _row("pieces", "Pieces", False, f"{count}, and {len(found.left_over)} of them {'is' if len(found.left_over) == 1 else 'are'} tiny, around {at(found.left_over)} mm. Perhaps left over from drawing.")
    if found.joined or (found.air_mm is not None and found.air_mm <= pieces.TOUCH_MM):
        return _row("pieces", "Pieces", True, f"{count}, and some of them touch, so these print as one. If they should move, {SO_IT_MOVES}.")
    if found.air_mm is None or found.air_mm > pieces.HELD_MM:
        return _row("pieces", "Pieces", True, f"{count} beside each other.")
    where = f"{found.air_mm:.2f} mm of air between them at the narrowest place"
    if found.air_mm < ENOUGH_AIR_MM:
        return _row("pieces", "Pieces", False, f"{count}, with only {where}, around {at([found.air_at])} mm. Printed in one go they may stick together: {SO_IT_MOVES}.")  # type: ignore[list-item]
    return _row("pieces", "Pieces", True, f"{count}, with {where}.")


def _fits(size: Any, bed: tuple[float, float, float]) -> dict[str, str]:
    x, y, z = (float(side) for side in size)
    fits = z <= bed[2] and ((x <= bed[0] and y <= bed[1]) or (y <= bed[0] and x <= bed[1]))
    room, own = (" × ".join(f"{side:g}" for side in sides) for sides in (bed, (round(x, 1), round(y, 1), round(z, 1))))
    return _row("fits", "Fits the printer", fits, f"{own} mm, {'in' if fits else 'and larger than'} a printer of {room} mm.")


def _stands(area: Any, on_the_bed: Any, down: Any) -> dict[str, str]:
    touching = float(area[on_the_bed].sum())
    shadow = float((area * np.maximum(down, 0)).sum())
    if touching >= STEADY * shadow:
        return _row("stands", "Lies flat", True, f"{touching / 100:.1f} cm² lie on the bed.")
    return _row("stands", "Lies flat", False, f"Only {touching / 100:.1f} cm² lie on the bed as it is drawn. Turn it onto a flat side, or give it a flat foot.")


def _hanging(triangles: list[Triangle], area: Any, on_the_bed: Any, down: Any) -> float:
    hanging = float(area[(down > STEEPEST) & ~on_the_bed].sum())
    return max(hanging - pieces.carried_mm2(triangles, STEEPEST), 0.0) if hanging > A_LITTLE_MM2 else hanging


def _hangs(triangles: list[Triangle], area: Any, on_the_bed: Any, down: Any, leaning: tuple[range, float] | None = None) -> dict[str, str]:
    leans, also = np.zeros(len(area), dtype=bool), ""
    if leaning and leaning[1] <= LEANS_MM and leaning[0].stop <= len(area):
        leans[leaning[0].start : leaning[0].stop] = True
        leant = float(area[leans & (down > STEEPEST) & ~on_the_bed].sum())
        also = f" Its relief leans out {leaning[1]:.1f} mm at most, {leant / 100:.1f} cm² of it, and prints standing without supports." if leant >= 5 else ""
    hanging = _hanging(triangles, area, on_the_bed, np.where(leans, 0.0, down))
    if hanging <= A_LITTLE_MM2:
        return _row("hangs", "Prints without supports", True, f"{'0' if hanging < 5 else f'{hanging / 100:.1f}'} cm² hang in the air{', which a printer bridges' if hanging >= 5 else ''}.{also}")
    return _row("hangs", "Prints without supports", False, f"{hanging / 100:.1f} cm² hang in the air as it is drawn. Turn it over, switch supports on in your slicer, or ask for a shape that needs none.{also}")

"""A simple look at whether a shape will print. It measures the mesh, and says in plain words what it found, each time with the
number that it measured.

It is a first look and no promise. It does not measure how thin a wall is or how strong the part will be, and it knows
nothing about your printer except how large a thing it prints.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from . import overhangs, pieces
from .engine.closed import open_edges
from .engine.stl import Triangle
from .printers.fit import fit
from .printers.printer import USUAL, Room, in_mm

STEADY = 0.06  # of its shadow on the bed, less than this and a part easily comes loose


def look(triangles: list[Triangle] | np.ndarray, room: Room = USUAL) -> list[dict[str, str]]:
    corners = np.asarray(triangles, dtype=np.float64)
    area, down, on_the_bed = overhangs.surfaces(corners)
    return [_solid(triangles), _pieces(triangles), _fits(corners, room), _stands(area, on_the_bed, down), _hangs(*overhangs.measure(triangles, corners, area, down, on_the_bed))]


def _row(name: str, label: str, good: bool, says: str) -> dict[str, str]:
    return {"id": name, "label": label, "status": "good" if good else "look", "says": says}


def _solid(triangles: list[Triangle] | np.ndarray) -> dict[str, str]:
    """Nothing else becomes a version here. But a design may come from somebody else."""

    edges, missing = len(triangles) * 3 // 2, open_edges(triangles)
    if not missing:
        return _row("solid", "Closed all around", True, f"None of its {edges:,} edges is open.")
    return _row("solid", "Closed all around", False, f"{missing:,} of its {edges:,} edges are open, so a slicer may leave parts out.")


ENOUGH_AIR_MM = 0.35  # less, and two pieces that are printed in one go often stick together
SO_IT_MOVES = "leave 0.4 to 0.5 mm of air everywhere"


def _pieces(triangles: list[Triangle] | np.ndarray) -> dict[str, str]:
    """Several are fine. What nothing carries isn't, nor a hinge that can't turn."""

    found = pieces.look(triangles)
    count = f"{found.count} piece{'s' if found.count != 1 else ''}"

    def at(spots: list[tuple[float, float, float]]) -> str:
        return ", ".join(f"({x:g}, {y:g}, {z:g})" for x, y, z in spots[:3])

    if not found.count:
        return _row("pieces", "Pieces", False, "Nothing solid was found in it. It is turned inside out, or smaller than anything one can print.")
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


def _fits(corners: Any, room: Room) -> dict[str, str]:
    found, own = fit(corners, room.size), in_mm(np.round(np.ptp(corners.reshape(-1, 3), axis=0), 1))
    if not found.over:
        return _row("fits", "Fits the printer", True, f"{own}, in {room.says}{', turned by a quarter' if found.turn else ''}.")
    if found.goes:
        helps = f"Turned by {found.turn} degrees on the bed, it fits."
    else:
        helps = f"Turned by a quarter, it is still {found.still}. " if found.still else "" if found.on_its_side else "Turning it doesn't help. "
        helps += "Laid on another side it fits, but then other places may hang in the air." if found.on_its_side else "Make it smaller, or ask for several parts that go together."
    return _row("fits", "Fits the printer", False, f"{own}, {found.over} for {room.says}. {helps}")


def _stands(area: Any, on_the_bed: Any, down: Any) -> dict[str, str]:
    touching = float(area[on_the_bed].sum())
    shadow = float((area * np.maximum(down, 0)).sum())
    if touching >= STEADY * shadow:
        return _row("stands", "Lies flat", True, f"{touching / 100:.1f} cm² lie on the bed.")
    return _row("stands", "Lies flat", False, f"Only {touching / 100:.1f} cm² lie on the bed as it is drawn. Turn it onto a flat side, or give it a flat foot.")


def _hangs(area: float, needed: bool) -> dict[str, str]:
    size = f"{area / 100:.1f} cm² of steep overhangs"
    if needed:
        return _row("hangs", "Supports recommended", False, f"{size} as it is drawn. Use removable supports and check that you can reach them.")
    return _row("hangs", "Overhangs", True, f"{size}. Supports are unlikely to be needed.")

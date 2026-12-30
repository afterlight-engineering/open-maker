"""From the file that a box handed back to a part we stand behind: read once, checked, and written anew."""

from __future__ import annotations

import struct
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from .box import left
from .closed import is_closed, welded, without_empty_faces
from .errors import MakerError
from .geometry import binary_stl
from .program import safe_traceback
from .stl import Triangle, read_stl_bytes


def proven(stl_path: Path) -> "Built":
    """The part that a program left in its box, if it is a closed solid."""

    return _closed(*_read(stl_path), "The shape")


def proven_each(stl_path: Path, parts: Sequence[tuple[str, int]]) -> list["Built"]:
    """The same for several parts that lie in the file one after the other: the name of each, and how many triangles it has."""

    triangles, at, each = _read(stl_path)[0], 0, []
    if sum(count for _, count in parts) != len(triangles):
        raise _unreadable(ValueError("its parts are not the whole of it"))
    for name, count in parts:
        mine = triangles[at : at + count]
        each.append(_closed(mine, binary_stl(mine), f"The part “{name}”"))
        at += count
    return each


def _read(stl_path: Path) -> tuple[list[Triangle], bytes]:
    try:
        # The one read of a file that somebody else's code wrote, and the last use of it: from here on there are
        # only its corners, and the file that is checked, kept and printed is our own.
        stl = _own_stl(read_stl_bytes(left(stl_path))[1])
        return read_stl_bytes(stl)[1], stl
    except (OSError, ValueError, struct.error) as exc:
        raise _unreadable(exc) from exc


def _closed(triangles: list[Triangle], stl: bytes, what: str) -> "Built":
    try:
        faces = whole = without_empty_faces(triangles)
        closed = is_closed(faces)
        if not closed:
            faces = welded(whole)
            closed = is_closed(faces)
        if not closed and is_closed(whole, side_by_side=True):  # several solids that stand against each other
            faces, closed = whole, True
    except ValueError as exc:
        raise _unreadable(exc) from exc
    if not closed:
        raise MakerError(422, "custom_cad_error", f"{what} is not a closed solid, so it cannot be printed.")
    removed = len(triangles) - len(faces)
    return Built(faces, binary_stl(faces), _cleaned(removed)) if removed else Built(triangles, stl, ())


def _unreadable(exc: Exception) -> MakerError:
    return MakerError(422, "custom_cad_error", "Open Maker could not read the shape that this program made.", traceback=safe_traceback("Reading the shape", str(exc)))


def _cleaned(slivers: int) -> tuple[str, ...]:
    return (f"Cleaned {slivers} zero-area sliver{'s' if slivers != 1 else ''} from the CAD export; the shape is unchanged.",)


class Built(NamedTuple):
    triangles: list[Triangle]
    stl: bytes
    notes: tuple[str, ...]


# Decimal places (mm) every vertex coordinate is snapped to: a 1e-5 mm grid.
VERTEX_GRID_DECIMALS = 5


def _own_stl(triangles: list[Triangle]) -> bytes:
    """A new STL from the corners alone, each snapped to a 1e-5 mm grid.

    Nothing else of the job's file is kept: its header, normals and extra bytes are whatever the design's
    code wrote there. The grid is because build123d/OCCT leaves float noise on some corners (for example
    z = 3.55e-15 next to z = 0.0), and a program that compares corners exactly would see open edges on a closed
    solid. Rounding welds those copies without changing the shape, and "+ 0.0" turns -0.0 into 0.0.
    """

    def snap(point: tuple[float, float, float]) -> tuple[float, float, float]:
        x, y, z = point
        return round(x, VERTEX_GRID_DECIMALS) + 0.0, round(y, VERTEX_GRID_DECIMALS) + 0.0, round(z, VERTEX_GRID_DECIMALS) + 0.0

    return binary_stl((snap(a), snap(b), snap(c)) for a, b, c in triangles)

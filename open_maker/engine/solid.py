"""From the file that a box handed back to a part we stand behind: read once, checked, and written anew."""

from __future__ import annotations

import struct
from collections.abc import Sequence
from itertools import compress
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .box import left
from .closed import exact_index, indexed_closed, is_closed, welded
from .errors import MakerError
from .geometry import STL_HEADER, binary_stl
from .program import safe_traceback
from .stl import VERTEX_GRID_DECIMALS, Triangle, binary_corners, read_stl_bytes, snapped_binary_stl

# Bound the temporary lookup and index, even for a disconnected mesh.
# Larger inputs use the ordinary reader and the same closure checks.
_INDEX_FROM = 16_384
_INDEX_POINTS = 262_144


def _indexed(stl: bytes) -> list[Triangle] | None:
    """Read each distinct corner once. Only clean, closed meshes can finish here."""

    n = (len(stl) - 84) // 50
    if not _INDEX_FROM <= n <= 2 * _INDEX_POINTS:
        return None
    numbers: dict[bytes, int] = {}
    indices: list[int] = []
    for a, b, c in struct.iter_unpack("<12x12s12s12s2x", memoryview(stl)[84:]):
        indices.append(numbers.setdefault(a, len(numbers)))
        indices.append(numbers.setdefault(b, len(numbers)))
        indices.append(numbers.setdefault(c, len(numbers)))
        if len(numbers) > _INDEX_POINTS:
            return None
    coordinates = b"".join(numbers)
    del numbers
    points = np.frombuffer(coordinates, dtype="<f4").reshape(-1, 3)
    faces = np.asarray(indices, dtype=np.int32).reshape(-1, 3)
    if not indexed_closed(points, faces):
        return None
    # The weld grid decides closure only. Keep the exact scrubbed coordinates,
    # even for two distinct points that happen to occupy the same cell.
    exact = list(struct.iter_unpack("<fff", coordinates))
    corners = map(exact.__getitem__, indices)
    return list(zip(corners, corners, corners, strict=True))


def proven(stl_path: Path) -> "Built":
    """The part that a program left in its box, if it is a closed solid."""

    stl = _read(stl_path)
    triangles = _indexed(stl)
    if triangles is not None:
        return Built(triangles, stl, ())
    return _closed(_triangles(stl), stl, "The shape")


def proven_each(stl_path: Path, parts: Sequence[tuple[str, int]]) -> list["Built"]:
    """The same for several parts that lie in the file one after the other: the name of each, and how many triangles it has."""

    stl = _read(stl_path)
    at, each = 0, []
    if not parts or any(type(count) is not int or count <= 0 for _, count in parts) or sum(count for _, count in parts) != (len(stl) - 84) // 50:
        raise _unreadable(ValueError("its parts are not the whole of it"))
    for name, count in parts:
        # The cleaned file already contains the exact records. Slice only
        # that trusted copy, never the header or attributes sent by a worker.
        records = memoryview(stl)[84 + 50 * at : 84 + 50 * (at + count)]
        piece = stl[:80] + struct.pack("<I", count) + records
        each.append(_closed(None, piece, f"The part “{name}”"))
        at += count
    return each


def _read(stl_path: Path) -> bytes:
    try:
        # The one read of a file that somebody else's code wrote, and the last use of it: from here on there are
        # only its corners, and the file that is checked, kept and printed is our own.
        data = left(stl_path)
        stl = snapped_binary_stl(data, STL_HEADER)
        if stl is None:  # ASCII can have more precision than float32 before rounding.
            stl = _own_stl(read_stl_bytes(data)[1])
        return stl
    except (OSError, ValueError, struct.error) as exc:
        raise _unreadable(exc) from exc


def _triangles(stl: bytes) -> list[Triangle]:
    try:
        return read_stl_bytes(stl)[1]
    except (OSError, ValueError, struct.error) as exc:
        raise _unreadable(exc) from exc


def _closed(triangles: list[Triangle] | None, stl: bytes, what: str) -> "Built":
    try:
        # Only our own scrubbed records reach this point. Signed zeros were
        # normalised by the grid snap, so the bytes of equal vertices match.
        points = np.frombuffer(stl, dtype="V50", offset=84)
        vertices = np.ndarray((len(points), 3), dtype="V12", buffer=stl, offset=96, strides=(50, 12))
        a, b, c = vertices.T
        keep = (a != b) & (a != c) & (b != c)
        clean = bool(keep.all())
        count = len(points) if clean else int(keep.sum())
        cleaned = stl if clean else stl[:80] + struct.pack("<I", count) + points[keep].tobytes()
        # A multipart job may have many medium-sized pieces. Check each
        # before unpacking its corners, with only one piece's scratch space.
        if triangles is None:
            if 1024 <= count <= 65_536:
                index = exact_index(binary_corners(cleaned))
                if index is not None:
                    vertices64, labels = index
                    coordinates = list(struct.iter_unpack("=ddd", vertices64))
                    ordered = map(coordinates.__getitem__, memoryview(labels))
                    result = list(zip(ordered, ordered, ordered, strict=True))
                    return Built(result, cleaned, () if clean else _cleaned(len(points) - count))
            triangles = _triangles(stl)
        faces = triangles if clean else list(compress(triangles, keep))
        whole = faces
        closed = is_closed(binary_corners(cleaned))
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
    if not removed:
        return Built(triangles, stl, ())
    return Built(faces, cleaned if faces is whole else binary_stl(faces), _cleaned(removed))


def _unreadable(exc: Exception) -> MakerError:
    return MakerError(422, "custom_cad_error", "Open Maker could not read the shape that this program made.", traceback=safe_traceback("Reading the shape", str(exc)))


def _cleaned(slivers: int) -> tuple[str, ...]:
    return (f"Cleaned {slivers} zero-area sliver{'s' if slivers != 1 else ''} from the CAD export; the shape is unchanged.",)


class Built(NamedTuple):
    triangles: list[Triangle]
    stl: bytes
    notes: tuple[str, ...]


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

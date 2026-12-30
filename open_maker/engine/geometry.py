"""A mesh as a file, as something the page can draw, and in numbers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from .stl import Triangle, binary_stl_bytes, mesh_dimensions

STL_HEADER = b"Open Maker"


def is_number(value: Any) -> bool:
    """A number to reckon with: no truth value, no NaN, and not a whole number of 400 digits, which no float can hold."""

    return type(value) in (int, float) and -1e300 < value < 1e300


def binary_stl(triangles: Iterable[Triangle]) -> bytes:
    return binary_stl_bytes(triangles, STL_HEADER)


def viewer_mesh(triangles: Sequence[Triangle]) -> dict[str, list[Any]]:
    """Indexed vertices for three.js; geometry is unchanged, only de-duplicated."""

    vertices: list[float] = []
    indices: list[int] = []
    lookup: dict[tuple[float, float, float], int] = {}
    for triangle in triangles:
        for point in triangle:
            index = lookup.get(point)
            if index is None:
                index = len(lookup)
                lookup[point] = index
                vertices.extend(point)
            indices.append(index)
    return {"vertices": vertices, "indices": indices}


def size_mm(triangles: list[Triangle] | tuple[Triangle, ...]) -> list[float]:
    return [round(extent, 4) for extent in mesh_dimensions(triangles)]

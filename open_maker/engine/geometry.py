"""A mesh as a file, as something the page can draw, and in numbers."""

from __future__ import annotations

from typing import Any

import numpy as np

from .stl import Triangle, binary_stl_bytes, mesh_dimensions

STL_HEADER = b"Open Maker"


def is_number(value: Any) -> bool:
    """A number to reckon with: no truth value, no NaN, and not a whole number of 400 digits, which no float can hold."""

    return type(value) in (int, float) and -1e300 < value < 1e300


def binary_stl(triangles: list[Triangle] | tuple[Triangle, ...]) -> bytes:
    return binary_stl_bytes(triangles, STL_HEADER)


def viewer_mesh(triangles: list[Triangle] | tuple[Triangle, ...]) -> dict[str, list[Any]]:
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


def volume_cm3(triangles: list[Triangle] | tuple[Triangle, ...]) -> float:
    """Of the part if it were solid."""

    six = sum(
        a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])
        for a, b, c in triangles
    )
    return abs(six) / 6000


def surface_cm2(triangles: list[Triangle] | tuple[Triangle, ...]) -> float:
    corners = np.asarray(triangles, dtype=np.float64)
    return float(np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1).sum()) / 200


def size_mm(triangles: list[Triangle] | tuple[Triangle, ...]) -> list[float]:
    return [round(extent, 4) for extent in mesh_dimensions(triangles)]

"""Sample one edge along a line on a closed final mesh. This says nothing about the rest of a hole or fit."""

from collections.abc import Sequence
from itertools import chain
from typing import Any

import numpy as np

from ..engine.errors import MakerError
from ..engine.geometry import is_number
from ..engine.stl import Triangle
from ..parts import named, rays

MAX_TRIANGLES = 100_000  # keep the arrays for a ray bounded, even on a densely folded surface
_FIELDS = {"metric", "axis", "u", "v", "count", "edge", "min", "max"}


def validate(checks: Any) -> list[dict[str, Any]]:
    """u and v are y,z along x, z,x along y, and x,y along z. Edges start at zero."""
    if not isinstance(checks, list) or not 1 <= len(checks) <= 12:
        raise MakerError(422, "bad_section", "Give 1 to 12 section checks.")
    for row in checks:
        if not isinstance(row, dict) or not _FIELDS <= row.keys() <= _FIELDS | {"part"} or row["metric"] != "section":
            raise MakerError(422, "bad_section", "Give a section with axis, u, v, count, edge, min, max and optionally part.")
        name = row.get("part", "")
        if "part" in row and (
            not isinstance(name, str)
            or not 1 <= len(name) <= named.LONGEST_NAME
            or not name.isprintable()
            or " ".join(name.split()) != name
        ):
            raise MakerError(422, "bad_section", "Give the exact name of the part.")
        if (
            row["axis"] not in ("x", "y", "z")
            or not all(is_number(row[k]) and abs(row[k]) <= 1e6 for k in ("u", "v", "min", "max"))
            or row["min"] > row["max"]
        ):
            raise MakerError(422, "bad_section", "Use x, y or z, coordinates in mm and ordered limits.")
        count, edge = row["count"], row["edge"]
        if type(count) is not int or not 2 <= count <= 64 or count % 2 or type(edge) is not int or not 0 <= edge < count:
            raise MakerError(422, "bad_section", "Give an even edge count from 2 to 64 and an edge starting at 0.")
    return [dict(row) for row in checks]


def _sample(check: dict[str, Any], triangles: Sequence[Triangle] | np.ndarray) -> np.ndarray | None:
    if len(triangles) < 4:
        return None
    corners = np.asarray(triangles)
    if corners.shape != (len(triangles), 3, 3) or corners.dtype.kind not in "fiu" or not np.isfinite(corners).all():
        return None
    line = rays.Lines("xyz".index(check["axis"]), np.array([check["u"]]), np.array([check["v"]]))
    hits = rays.through(corners.astype(float, copy=False), line)
    edges = np.column_stack((hits.begin, hits.end)).ravel()
    if len(edges) != check["count"] or not np.isfinite(edges).all() or not (np.diff(edges) > 0).all():
        return None  # a missed seam or a different number of crossings makes the edge ambiguous
    return edges


def evaluate(checks: Any, triangles: Sequence[Triangle], parts: Sequence[named.Part]) -> list[dict[str, Any]]:
    rows = validate(checks)
    meshes: dict[str | None, Sequence[Triangle]] = {}
    if len(parts) <= len(triangles) <= MAX_TRIANGLES:
        if not parts:
            meshes[None] = triangles
        elif (
            all(len(p.triangles) > 0 for p in parts)
            and len({p.name.casefold() for p in parts}) == len(parts)
            and sum(len(p.triangles) for p in parts) == len(triangles)
        ):
            joined = chain.from_iterable(p.triangles for p in parts)
            if all(a == b for a, b in zip(triangles, joined, strict=True)):
                meshes = {p.name: p.triangles for p in parts if p.bends is None and p.on is None}
    results = []
    lines: dict[tuple, np.ndarray | None] = {}
    for row in rows:
        try:
            with np.errstate(invalid="raise", divide="raise", over="raise"):
                key = (row.get("part"), row["axis"], row["u"], row["v"], row["count"])
                if key not in lines:
                    lines[key] = _sample(row, meshes.get(row.get("part"), ()))
                edges = lines[key]
                value = None if edges is None else float(edges[row["edge"]])
        except (ArithmeticError, ValueError, TypeError, IndexError):
            value = None
        if value is None:
            status, hint = "not_checked", "Check the fixed part, mesh size, sample line and expected edge count."
        elif row["min"] <= value <= row["max"]:
            status, hint = "pass", "This sampled edge is within the limits."
        else:
            status, hint = "fail", f"Move the sampled edge between {row['min']} and {row['max']} mm."
        results.append({**row, "measured": value, "unit": "mm", "status": status, "code": f"section_{status}", "hint": hint})
    return results


def opening(axis: str, u: float, v: float, centre: float, width: float, tolerance: float, part: str = "") -> list[dict[str, Any]]:
    """Locate both internal edges between two material intervals. Tolerance applies to each edge."""
    if not all(is_number(n) for n in (centre, width, tolerance)) or not 0 <= 2 * tolerance < width:
        raise MakerError(422, "bad_opening", "Give the centre, positive span and tolerance below half the span.")
    return validate(
        [
            {
                "metric": "section",
                "axis": axis,
                "u": u,
                "v": v,
                "count": 4,
                "edge": i,
                "min": at - tolerance,
                "max": at + tolerance,
                **({"part": part} if part else {}),
            }
            for i, at in enumerate((centre - width / 2, centre + width / 2), 1)
        ]
    )

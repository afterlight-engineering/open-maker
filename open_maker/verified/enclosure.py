"""Derive checks for a fixed Base and Lid from a saved mesh. All targets are finished millimetres.

The front is at low Y. Two through mounts straddle the origin on X. The rim gap is
sampled near the back. Unsupported shapes must be measured another way.
"""

from __future__ import annotations

import numpy as np

from ..designs import Version
from ..edits import percent
from ..engine.errors import MakerError
from ..engine.geometry import is_number
from ..engine.stl import Triangle
from ..parts import named, rays
from . import sections
from .edit import _results
from .intent import Row

_TOL = 0.02  # per sampled edge, in mm


def _unknown(feature: str) -> MakerError:
    return MakerError(422, "unknown_feature", f"Cannot identify the {feature} on this mesh. Check the part names and dimensions.")


def _line(mesh: np.ndarray, axis: str, u: float, v: float, count: int) -> Row | None:
    edges = sections._sample({"axis": axis, "u": u, "v": v, "count": count}, mesh)
    if edges is None:
        return None
    return {"metric": "section", "part": "Base", "axis": axis, "u": u, "v": v, "count": count, "edges": edges}


def _edge(line: Row, index: int, shift: float = 0) -> Row:
    expected = float(line["edges"][index]) + shift
    return {**{k: v for k, v in line.items() if k != "edges"}, "edge": index, "min": expected - _TOL, "max": expected + _TOL}


def _across(base: np.ndarray, y: float, count: int, feature: str) -> Row:
    # Sample inside each horizontal band, off centre to avoid coincident triangulation seams.
    heights = np.unique(base[:, :, 2])
    if len(heights) > 16:
        raise _unknown(feature)
    found = None
    probes = heights[:-1] + np.diff(heights) * 0.467
    for i, z in enumerate(probes):
        line = _line(base, "x", y, float(z), count)
        if line is None:
            continue
        if found is not None:
            raise _unknown(feature)
        # Require solid wall above and below a port. A missing front wall is not an opening.
        if count == 4 and (
            i == 0 or i == len(probes) - 1 or any(_line(base, "x", y, float(probes[j]), 2) is None for j in (i - 1, i + 1))
        ):
            raise _unknown(feature)
        found = line
    if found is None:
        raise _unknown(feature)
    return found


def plan(before: Version, triangles: list[Triangle], targets: dict[str, float]) -> list[Row]:
    """Check only requested features. Width is verified separately on the final mesh."""
    wanted = targets.keys() - {"width"}
    if not wanted or not wanted <= {"pitch", "gap", "port"} or len(triangles) > sections.MAX_TRIANGLES:
        raise _unknown("enclosure")
    parts = named.of(before.posed, triangles)
    if len(parts) != 2 or {p.name for p in parts} != {"Base", "Lid"} or any(p.on or p.bends for p in parts):
        raise _unknown("fixed Base and Lid")
    if any(not is_number(targets[k]) or not is_number(before.sizes.get(k)) for k in wanted):
        raise _unknown("slider dimensions")
    scale = percent(before.edits) / 100
    try:
        meshes = {p.name: np.asarray(p.triangles, dtype=float) for p in parts}
    except (TypeError, ValueError, OverflowError) as exc:
        raise _unknown("enclosure") from exc
    if any(len(m) < 4 or m.shape[1:] != (3, 3) or not (np.abs(m) <= 1e6).all() for m in meshes.values()):
        raise _unknown("enclosure")
    base = meshes["Base"]
    low, high = rays.box_of(base)
    dy = high[1] - low[1]
    inset = float(dy * 0.013)
    checks: list[Row] = []
    if "port" in wanted:
        front = _across(base, float(low[1] + inset), 4, "front opening")
        a, b = front["edges"][1:3]
        if abs((a + b) / 2 - scale * before.sizes["port"]) > _TOL:
            raise _unknown("port centre")
        checks.extend(sections.opening("x", front["u"], front["v"], targets["port"], float(b - a), _TOL, "Base"))
    if "gap" in wanted:
        x, y = float((low[0] + high[0]) / 2 + dy * 0.017), float(high[1] - inset)
        rim = _line(base, "z", x, y, 2)
        lid = _line(meshes["Lid"], "z", x, y, 2)
        if rim is None or lid is None:
            raise _unknown("rim")
        lid["part"] = "Lid"
        gap = float(lid["edges"][0] - rim["edges"][1])
        if abs(gap - scale * before.sizes["gap"]) > _TOL or targets["gap"] < 0:
            raise _unknown("lid gap")
        checks.extend([_edge(rim, 1), _edge(lid, 0, targets["gap"] - gap)])
    if "pitch" in wanted:
        mounts = _across(base, float(dy * 0.00071), 12, "two board mounts")
        for sign, start in ((-1, 2), (1, 6)):
            source, target = sign * before.sizes["pitch"] * scale / 2, sign * targets["pitch"] / 2
            a, b = mounts["edges"][start + 1 : start + 3]
            if abs((a + b) / 2 - source) > _TOL or targets["pitch"] <= 0:
                raise _unknown("mount spacing")
            probe = {"metric": "clear_diameter_z", "part": "Base", "x": source, "y": 0, "min": _TOL}
            diameter = _results([probe], triangles, parts)[0]["measured"]
            if diameter <= _TOL:
                raise _unknown("mount bore")
            checks.append({**probe, "x": target, "min": diameter - _TOL, "max": diameter + _TOL})
            checks.extend(_edge(mounts, i, target - source) for i in range(start, start + 4))
    return checks

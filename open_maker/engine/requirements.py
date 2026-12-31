"""Optional checks on the final mesh. Sizes are along the world axes, in the saved joint pose."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import chain
from typing import Any

import numpy as np

from ..parts import apart, named, rays
from .box import MAX_STL_BYTES
from .closed import is_closed
from .errors import MakerError
from .geometry import is_number
from .stl import Triangle

AXES = {"size_x": 0, "size_y": 1, "size_z": 2}
OPENING = "clear_diameter_z"
FLOOR = "floor_thickness_z"
POCKET = "pocket_depth_z"
AT_POINT = (OPENING, FLOOR, POCKET)
MOST_CHECKS = 12
MAX_MM = 1_000_000
SCHEMA: dict[str, Any] = {
    "type": "array", "minItems": 1, "maxItems": MOST_CHECKS,
    "description": f"Give min, max or both. Sizes in the saved pose are 0 to {MAX_MM} mm. Part counts are positive whole numbers for the whole design.",
    "items": {
        "type": "object", "required": ["metric"], "additionalProperties": False,
        "properties": {
            "metric": {"type": "string", "enum": [*AXES, "part_count", *AT_POINT],
                       "description": "For local checks give world x, y and a positive min in mm. clear_diameter_z measures a clear "
                                      "vertical path without checking circularity. floor_thickness_z measures from the lowest plane up to "
                                      "the first exit. pocket_depth_z measures from the highest plane down to the first surface. "
                                      "For floor and pocket checks in an assembly, name the part."},
            "x": {"type": "number", "minimum": -MAX_MM, "maximum": MAX_MM},
            "y": {"type": "number", "minimum": -MAX_MM, "maximum": MAX_MM},
            "part": {"type": "string", "minLength": 1, "maxLength": named.LONGEST_NAME, "description": "Exact part name."},
            "min": {"type": "number", "minimum": 0},
            "max": {"type": "number", "minimum": 0},
        },
    },
}


def _bad(message: str) -> MakerError:
    return MakerError(422, "bad_requirements", message)


def validate(raw: Any) -> list[dict[str, Any]]:
    """Reject the entire request before doing any work on the mesh."""

    if not isinstance(raw, list) or not 1 <= len(raw) <= MOST_CHECKS:
        raise _bad(f"Give a list of 1 to {MOST_CHECKS} requirements.")
    for index, check in enumerate(raw, 1):
        where = f"Requirement {index}"
        if not isinstance(check, dict) or len(check) > 6 or check.keys() - {"metric", "part", "min", "max", "x", "y"}:
            raise _bad(f"{where} accepts metric, min, max, part and coordinates x and y.")
        metric = check.get("metric")
        if not isinstance(metric, str) or metric not in (*AXES, "part_count", *AT_POINT):
            raise _bad(f"{where} needs size_x, size_y, size_z, part_count, {OPENING}, {FLOOR} or {POCKET}.")
        if metric in AT_POINT:
            if any(not is_number(check.get(k)) or abs(check[k]) > MAX_MM for k in ("x", "y")):
                raise _bad(f"{where} needs x and y for {metric} in mm.")
            if not is_number(check.get("min")) or check["min"] <= 0:
                raise _bad(f"{where} needs a positive min for {metric}.")
        elif "x" in check or "y" in check:
            raise _bad(f"{where} only takes x and y for {OPENING}, {FLOOR} or {POCKET}.")
        if "part" in check:
            name = check["part"]
            if metric == "part_count":
                raise _bad(f"{where} counts the whole design. Leave out part.")
            if not isinstance(name, str) or not 1 <= len(name) <= named.LONGEST_NAME or not name.isprintable() or name != " ".join(name.split()):
                raise _bad(f"{where} needs the exact name of a part, up to {named.LONGEST_NAME} characters.")
        if "min" not in check and "max" not in check:
            raise _bad(f"{where} needs a min, a max or both.")
        for key in ("min", "max"):
            if key not in check:
                continue
            value = check[key]
            if metric == "part_count":
                if not is_number(value) or value < 1 or int(value) != value:
                    raise _bad(f"{where} needs a positive whole number for {key}.")
            elif not is_number(value) or not 0 <= value <= MAX_MM:
                raise _bad(f"{where} needs a number from 0 to {MAX_MM} for {key}.")
        if "max" in check and check.get("min", 0) > check["max"]:
            raise _bad(f"{where} has a min larger than its max.")
    return [dict(check) for check in raw]


class _Opening:
    """Largest centred vertical cylinder clear of all triangles. Work one batch at a time."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.part = spec.get("part")
        self.centre = np.array([spec["x"], spec["y"]], dtype=float)
        self.squared = float("inf")
        self.sides = np.zeros((2, 2), dtype=bool)

    def include(self, corners: np.ndarray) -> None:
        if self.squared == 0:
            return
        a = corners[:, :, :2] - self.centre
        b = np.roll(a, -1, axis=1)
        d = b - a
        # A face covering the centre, including a cap on a blind hole, blocks the path.
        cross = a[:, :, 0] * b[:, :, 1] - a[:, :, 1] * b[:, :, 0]
        if (cross > 0).all(axis=1).any() or (cross < 0).all(axis=1).any():
            self.squared = 0
            return
        # Otherwise the closest point lies on a projected edge. Include vertical edges too.
        lengths = (d * d).sum(axis=2)
        t = np.divide(-(a * d).sum(axis=2), lengths, out=np.zeros_like(lengths), where=lengths > 0)
        nearest = a + np.clip(t, 0, 1)[:, :, None] * d
        self.squared = min(self.squared, float((nearest * nearest).sum(axis=2).min()))
        # Refuse to report empty space outside a part as a passing opening.
        for axis in (0, 1):
            cut = (a[:, :, axis] > 0) != (b[:, :, axis] > 0)
            hits = cross[cut] / d[:, :, axis][cut]
            self.sides[axis] |= [(hits < 0).any(), (hits > 0).any()]

    def measure(self) -> float | None:
        return 2 * self.squared**0.5 if self.squared == 0 or self.sides.all() else None


class _Surface:
    """Measure up through the bottom layer or down through the empty space above a part."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.part = spec.get("part")
        self.centre = np.array([spec["x"], spec["y"]], dtype=float)
        self.pocket = spec["metric"] == POCKET
        self.plane = -float("inf") if self.pocket else float("inf")
        self.near: list[np.ndarray] = []
        self.left = 1024**2  # bytes of candidate faces per check, even if every triangle spans this point

    def include(self, corners: np.ndarray) -> None:
        if self.left < 0:
            return
        if self.pocket:
            self.plane = max(self.plane, float(corners[:, :, 2].max()))
        else:
            self.plane = min(self.plane, float(corners[:, :, 2].min()))
        xy = corners[:, :, :2]
        spans = (xy.min(axis=1) <= self.centre + 1e-7) & (xy.max(axis=1) >= self.centre - 1e-7)
        near = np.asarray(corners[spans.all(axis=1)], dtype=float)
        if near.size:
            self.left -= near.nbytes
            if self.left >= 0:
                self.near.append(near)

    def measure(self) -> float | None:
        if self.left < 0 or not self.near:
            return None
        # Check either side of the point too. A line on a side wall can look like a whole solid column.
        x, y = self.centre
        lines = rays.Lines(2, x + np.array([-1e-7, 0, 1e-7]), y + np.array([-7e-8, 0, 7e-8]))
        inside = rays.through(np.concatenate(self.near), lines)
        lines_hit, first = np.unique(inside.line, return_index=True)
        if not np.isin([0, 2, 6, 8], lines_hit).all():
            return None
        # Intervals are sorted from the bottom. A bridge above the floor stops a probe from above.
        if self.pocket:
            hit = np.append(first[1:], len(inside.line)) - 1
            heights = self.plane - inside.end[hit]
        else:
            if np.any(np.abs(inside.begin[first] - self.plane) > 1e-6):
                return None
            hit = first
            heights = inside.end[hit] - inside.begin[hit]
        if np.ptp(heights) > 1e-5:
            return None
        if 4 in lines_hit:
            return float(heights[lines_hit == 4][0])
        # A triangle seam may double-count one crossing, so through() leaves that line out.
        # In that case require the neighbouring exit planes to agree at the centre.
        normals = inside.out[hit]
        if np.any(normals[:, 2] <= 1e-8):
            return None
        offsets = np.column_stack((lines.u[lines_hit % 3] - x, lines.v[lines_hit // 3] - y))
        centre = inside.end[hit] + (offsets * normals[:, :2]).sum(axis=1) / normals[:, 2]
        if np.ptp(centre) > 1e-6:
            return None
        z = float(centre.mean())
        return self.plane - z if self.pocket else z - self.plane


def _sizes(triangles: Sequence[Triangle], parts: Sequence[named.Part], probes: Sequence[_Opening | _Surface]) -> dict[str | None, np.ndarray]:
    """Read each part in small batches, once for all checks. None names the assembled design."""

    if not 4 <= len(triangles) <= (MAX_STL_BYTES - 84) // 50 or len(parts) > len(triangles):
        return {}
    groups = [p.triangles for p in parts] or [triangles]
    if parts:
        # Check the parent links before walking them, including for a version read from disk.
        named.read([{"name": p.name, "triangles": len(p.triangles), "on": p.on, "bends": p.bends} for p in parts], len(triangles))
        if any(a != b for a, b in zip(triangles, chain.from_iterable(groups), strict=True)):
            return {}
    angles = apart.at_first(parts)
    low = np.full((len(groups), 3), np.inf)
    high = -low
    batch = 2048
    for start in range(0, max(map(len, groups)), batch):
        corners = [np.asarray(group[start:start + batch]) for group in groups]
        if any(len(c) and (c.shape[1:] != (3, 3) or c.dtype.kind not in "fiu") for c in corners):
            return {}
        if angles:
            corners = apart.posed(parts, [c.reshape(-1, 3, 3) for c in corners], angles)
        for i, c in enumerate(corners):
            if c.size:
                a, b = rays.box_of(c)
                low[i], high[i] = np.minimum(a, low[i]), np.maximum(b, high[i])
                for probe in probes:
                    if probe.part is None or (parts and probe.part == parts[i].name):
                        probe.include(c)
    if not np.isfinite(high - low).all() or (high <= low).any():
        return {}
    sizes: dict[str | None, np.ndarray] = {p.name: high[i] - low[i] for i, p in enumerate(parts)}
    sizes[None] = high.max(axis=0) - low.min(axis=0)
    return sizes


def _reading(check: dict[str, Any], measured: float | None, code: str = "", hint: str = "") -> dict[str, Any]:
    """Use inclusive bounds. Allow one float32 relative step for STL coordinates, capped at 0.00001 mm."""

    metric = check["metric"]
    least, most = check.get("min"), check.get("max")
    count = metric == "part_count"
    unit = "parts" if count else "mm"
    status = "not_checked"
    if measured is not None:
        tolerance = 0 if count else min(measured * 2**-23, 0.00001)
        status, hint = "pass", "Within the requested limits."
        if least is not None and measured < least - tolerance:
            status, hint = "fail", f"Increase to at least {least} {unit}."
        elif most is not None and measured > most + tolerance:
            status, hint = "fail", f"Reduce to at most {most} {unit}."
        code = ("size" if metric in AXES else metric) + ("_within_limits" if status == "pass" else "_outside_limits")
    if metric in AT_POINT:
        hint = f"At x={check['x']}, y={check['y']} mm along Z. {hint}"
    return {**check, "min": least, "max": most, "code": code, "status": status, "measured": measured, "unit": unit, "hint": hint}


def passed(checks: list[dict[str, Any]], rows: Any) -> bool:
    """Every requested measurement must be present, applicable and within its own limits."""

    if not isinstance(rows, list) or len(rows) != len(checks):
        return False
    try:
        requested = validate(checks)
    except MakerError:
        return False
    for check, row in zip(requested, rows, strict=True):
        if not isinstance(row, dict) or row.get("status") != "pass":
            return False
        value = row.get("measured")
        if value is None or not is_number(value) or value <= 0 or (check["metric"] == "part_count" and type(value) is not int):
            return False
        if any(type(row.get(key)) is bool for key in check) or row != _reading(check, value):
            return False
    return True


def evaluate(raw: Any, triangles: Sequence[Triangle], parts: Sequence[named.Part]) -> list[dict[str, Any]]:
    """Local material measurements require a closed mesh, including after reopening a saved version."""

    checks = validate(raw)
    probes = {i: _Opening(check) if check["metric"] == OPENING else _Surface(check)
              for i, check in enumerate(checks) if check["metric"] in AT_POINT}
    try:
        with np.errstate(invalid="raise", divide="raise", over="raise"):
            sizes = _sizes(triangles, parts, list(probes.values()))
            readings = {i: probe.measure() for i, probe in probes.items()} if sizes else {}
            # Two opposite caps can look like a floor even when every side is missing.
            # Check each requested part only once, leaving unrelated measurements available.
            checked = {probes[i].part for i, value in readings.items() if value is not None}
            opened = {p.name for p in parts if (None in checked or p.name in checked) and not is_closed(p.triangles, side_by_side=True)}
            whole_open = bool(opened) if parts else None in checked and not is_closed(triangles, side_by_side=True)
    except (TypeError, ValueError, ArithmeticError, KeyError, IndexError, AttributeError):
        sizes, readings, opened, whole_open = {}, {}, set(), False
    results = []
    for i, check in enumerate(checks):
        metric, part = check["metric"], check.get("part")
        probe = probes.get(i)
        measured = None
        code = hint = ""
        if not sizes:
            code, hint = "unmeasurable_mesh", "Check the final mesh and its parts, then draw it again."
        elif part not in sizes:
            code, hint = "part_not_found", "Use the exact part name shown in the design."
        elif metric in (FLOOR, POCKET) and parts and part is None:
            code, hint = "part_required", "Name the part whose floor or pocket you want to check."
        elif probe and (whole_open if part is None else part in opened):
            code, hint = "open_mesh", "The mesh is open. Repair it and check again."
        elif isinstance(probe, _Surface) and probe.left < 0:
            code = "floor_too_dense" if metric == FLOOR else "pocket_too_dense"
            hint = "Too many faces cross this area. Choose another point away from edges."
        elif metric == POCKET and readings[i] is None:
            code, hint = "pocket_unmeasured", "Choose a point inside the pocket, away from edges or through holes."
        elif metric == FLOOR and readings[i] is None:
            code, hint = "floor_unmeasured", "Choose a point over a flat base, away from edges and openings."
        elif metric == OPENING and readings[i] is None:
            code, hint = "missing_sides", "Check the opening centre. Material is missing on one or more sides."
        elif probe:
            measured = readings[i]
        elif metric == "part_count":
            measured = len(parts) or 1
        else:
            measured = float(sizes[part][AXES[metric]])
        results.append(_reading(check, measured, code, hint))
    return results

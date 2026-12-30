"""Optional checks on the final mesh. Sizes are along the world axes, in the saved joint pose."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import chain
from typing import Any

import numpy as np

from ..parts import apart, named, rays
from .box import MAX_STL_BYTES
from .errors import MakerError
from .geometry import is_number
from .stl import Triangle

AXES = {"size_x": 0, "size_y": 1, "size_z": 2}
OPENING = "clear_diameter_z"
MOST_CHECKS = 12
MAX_MM = 1_000_000
SCHEMA: dict[str, Any] = {
    "type": "array", "minItems": 1, "maxItems": MOST_CHECKS,
    "description": f"Give min, max or both. Sizes in the saved pose are 0 to {MAX_MM} mm. Part counts are positive whole numbers for the whole design.",
    "items": {
        "type": "object", "required": ["metric"], "additionalProperties": False,
        "properties": {
            "metric": {"type": "string", "enum": [*AXES, "part_count", OPENING],
                       "description": "For clear_diameter_z give x, y and a positive min. Measures the clear vertical path at that world point, in mm. Does not test circularity."},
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
            raise _bad(f"{where} accepts metric, min, max, part and opening coordinates x and y.")
        metric = check.get("metric")
        if not isinstance(metric, str) or metric not in (*AXES, "part_count", OPENING):
            raise _bad(f"{where} needs size_x, size_y, size_z, part_count or {OPENING}.")
        if metric == OPENING:
            if any(not is_number(check.get(k)) or abs(check[k]) > MAX_MM for k in ("x", "y")):
                raise _bad(f"{where} needs x and y for the centre of the opening in mm.")
            if not is_number(check.get("min")) or check["min"] <= 0:
                raise _bad(f"{where} needs a positive min for the clear diameter.")
        elif "x" in check or "y" in check:
            raise _bad(f"{where} only takes x and y for {OPENING}.")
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

    def diameter(self) -> float | None:
        return 2 * self.squared**0.5 if self.squared == 0 or self.sides.all() else None


def _sizes(triangles: Sequence[Triangle], parts: Sequence[named.Part], openings: Sequence[_Opening]) -> dict[str | None, np.ndarray]:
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
                for opening in openings:
                    if opening.part is None or (parts and opening.part == parts[i].name):
                        opening.include(c)
    if not np.isfinite(high - low).all() or (high <= low).any():
        return {}
    sizes: dict[str | None, np.ndarray] = {p.name: high[i] - low[i] for i, p in enumerate(parts)}
    sizes[None] = high.max(axis=0) - low.min(axis=0)
    return sizes


def evaluate(raw: Any, triangles: Sequence[Triangle], parts: Sequence[named.Part]) -> list[dict[str, Any]]:
    """Use inclusive bounds. Allow one float32 relative step for STL coordinates, capped at 0.00001 mm."""

    checks = validate(raw)
    openings = {i: _Opening(check) for i, check in enumerate(checks) if check["metric"] == OPENING}
    try:
        with np.errstate(invalid="raise", divide="raise", over="raise"):
            sizes = _sizes(triangles, parts, list(openings.values()))
    except (TypeError, ValueError, ArithmeticError, KeyError, IndexError, AttributeError):
        sizes = {}
    results = []
    for i, check in enumerate(checks):
        metric, part = check["metric"], check.get("part")
        least, most = check.get("min"), check.get("max")
        count = metric == "part_count"
        unit = "parts" if count else "mm"
        diameter = openings[i].diameter() if i in openings else None
        measured = None
        status = "not_checked"
        if not sizes:
            code, hint = "unmeasurable_mesh", "Check the final mesh and its parts, then draw it again."
        elif part not in sizes:
            code, hint = "part_not_found", "Use the exact part name shown in the design."
        elif i in openings and diameter is None:
            code, hint = "missing_sides", "Check the opening centre. Material is missing on one or more sides."
        else:
            if diameter is not None:
                measured = diameter
            elif count:
                measured = len(parts) or 1
            else:
                measured = float(sizes[part][AXES[metric]])
            tolerance = 0 if count else min(measured * 2**-23, 0.00001)
            status, hint = "pass", "Within the requested limits."
            if least is not None and measured < least - tolerance:
                status, hint = "fail", f"Increase to at least {least} {unit}."
            elif most is not None and measured > most + tolerance:
                status, hint = "fail", f"Reduce to at most {most} {unit}."
            code = ("size" if metric in AXES else metric) + ("_within_limits" if status == "pass" else "_outside_limits")
        if i in openings:
            hint = f"At x={check['x']}, y={check['y']} mm along Z. {hint}"
        results.append({**check, "min": least, "max": most, "code": code, "status": status, "measured": measured, "unit": unit, "hint": hint})
    return results

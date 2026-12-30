"""Make a first through cut in a plain plate. Never interpolate chat text into a program."""

from __future__ import annotations

import ast
import re

import numpy as np

from ..designs import Version
from ..engine.closed import is_closed
from ..engine.program import params_for, source, validate_source
from ..engine.stl import Triangle
from .intent import Request, Row
from .sections import opening

_MM = r"(-?[0-9]{1,4}(?:\.[0-9]{1,3})?) *mm"
_CENTER = r"cent(?:er|re)"
_HOLE = rf"drill (?:a )?{_MM} (?:{_CENTER} hole|hole at x ?=? ?{_MM},? y ?=? ?{_MM})"
_SLOT = rf"cut (?:a )?{_MM} by {_MM} {_CENTER} slot"
_PLATE = "Choose a saved, unscaled rectangular plate with no other features."
_HEADER = "from build123d import *\nPARAMS = {}\n\ndef build(p):\n"
_AXES = (("width", "depth", "thickness"), ("width", 20, "high"))


def _plate(before: Version, triangles: list[Triangle]) -> tuple[Row, str, list[float]]:
    if not before.ours or before.parts or before.bent or before.edits or len(triangles) != 12 or len(before.code) > 8192:
        raise ValueError(_PLATE)
    schema = validate_source(source(before.code))
    if schema != before.schema or params_for(schema, before.sizes) != before.sizes:
        raise ValueError(_PLATE)
    tree = ast.parse(before.code)
    if len(tree.body) != 3 or not isinstance(tree.body[1], ast.Assign):
        raise ValueError(_PLATE)
    assignment = tree.body[1]
    params = ast.literal_eval(assignment.value)
    assignment.value = ast.Dict(keys=[], values=[])
    for axes in _AXES:
        args = ", ".join(f"p[{name!r}]" if isinstance(name, str) else str(name) for name in axes)
        template = ast.parse(_HEADER + f"    return Box({args})")
        if ast.dump(tree) == ast.dump(template):
            break
    else:
        raise ValueError(_PLATE)
    if set(schema) != {k for k in axes if isinstance(k, str)} or any(
        s.get("kind", "length") != "length" for s in schema.values()
    ):
        raise ValueError(_PLATE)
    dims = [before.sizes[k] if isinstance(k, str) else float(k) for k in axes]
    mesh = np.asarray(triangles, dtype=float)
    if (
        not 0.5 <= min(dims) <= max(dims) <= 1000
        or mesh.shape != (12, 3, 3)
        or not np.allclose(np.abs(mesh), np.asarray(dims) / 2, atol=1e-5, rtol=1e-7)
        or len(np.unique(np.sign(mesh.reshape(-1, 3)), axis=0)) != 8
        or not np.all((np.ptp(mesh, axis=1) == 0).sum(axis=1) == 1)
        or not is_closed(triangles)
    ):
        raise ValueError(_PLATE)
    return params, args, dims


def plan(text: str, before: Version, triangles: list[Triangle]) -> tuple[str, Request] | None:
    """Width of a slot is its end diameter. Length includes both rounded ends."""
    if len(text) > 512 or not text.isascii():
        return None
    words = " ".join(text.lower().split()).removeprefix("please ").removesuffix(".")
    hole = re.fullmatch(_HOLE, words)
    slot = re.fullmatch(_SLOT, words)
    if not hole and not slot:
        if words.startswith(("drill ", "cut ")):
            raise ValueError("Which cut? Give a hole diameter with a centre or X and Y, or a centred slot length by width in mm.")
        return None
    params, args, dims = _plate(before, triangles)
    width, depth, thick = dims
    if hole:
        size, x, y = map(float, hole.groups("0"))
        length = size
        values = {"hole_diameter": size, "hole_x": x, "hole_y": y}
        body = """    d, x, y = p['hole_diameter'], p['hole_x'], p['hole_y']
    if 2*abs(x)+d+2 > w or 2*abs(y)+d+2 > h:
        raise ValueError('Leave at least 1 mm around the hole.')
    return Box(w, h, t) - Pos(x, y, 0) * Cylinder(d/2, t+2)
"""
    else:
        if slot is None:
            return None
        length, size = map(float, slot.groups())
        x = y = 0.0
        values = {"slot_length": length, "slot_width": size}
        body = """    length, d = p['slot_length'], p['slot_width']
    if length < d+1 or length+2 > w or d+2 > h:
        raise ValueError('Keep the slot longer than its width and leave at least 1 mm around it.')
    return Box(w, h, t) - extrude(SlotOverall(length, d), amount=t, both=True)
"""
    if size < 1 or (slot and length < size + 1) or 2 * abs(x) + length + 2 > width or 2 * abs(y) + size + 2 > depth:
        raise ValueError("Use at least 1 mm for the diameter, edge margin and difference between slot length and width.")
    for key, value in values.items():
        low, high = {
            "hole_x": (1 - width / 2, width / 2 - 1),
            "hole_y": (1 - depth / 2, depth / 2 - 1),
            "slot_length": (2, width - 2),
        }.get(key, (1, min(width, depth) - 2))
        params[key] = {"label": key.replace("_", " ").capitalize(), "value": value, "min": low, "max": high, "step": 0.1}
    program = _HEADER.format(repr(params)) + f"    w, h, t = {args}\n" + body
    params_for(validate_source(source(program)), before.sizes | values)
    checks: list[Row] = [{"metric": "size_" + axis, "min": n, "max": n} for axis, n in zip("xyz", dims, strict=True)]
    # Check the long and short spans, then a chord at 60% of the end radius to distinguish a rectangle.
    checks.extend(opening("x", y + 0.007, thick * 0.13, x, length, 0.05))
    checks.extend(opening("y", -thick * 0.17, x + 0.009, y, size, 0.05))
    checks.extend(opening("x", y + 0.3 * size, -thick * 0.23, x, length - 0.2 * size, 0.05))
    for dx in [0.0] if hole else [0.0, (length - size) / 2, -(length - size) / 2]:
        checks.append({"metric": "clear_diameter_z", "x": x + dx, "y": y, "min": size - 0.08, "max": size + 0.01})
    operations = tuple({"feature": k.replace("_", " "), "mode": "create", "target_mm": v, "slider": k} for k, v in values.items())
    return program, Request(values, checks, source="local plate cut", operations=operations)

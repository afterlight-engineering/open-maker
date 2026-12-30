"""Reuse a local dimension, relative change or plate cut only on an explicit request."""

from __future__ import annotations

import re
from dataclasses import replace

from ..designs import Version
from ..engine.geometry import is_number
from ..engine.stl import Triangle
from ..turn import Turn, may_run
from . import features, planning
from .edit import Revision, _results
from .intent import Request, Row, previous
from .language import Action

_INVALID = "Which verified version should I use? Choose an intact local version of this design."
_AXIS = r"(?:width|depth|height)"
_SUBSET = rf"{_AXIS}(?:(?:, | and |, and ){_AXIS}){{0,2}}"


def _version(turn: Turn, number: int) -> Version:
    old = may_run(turn.designs.version(turn.design, number))
    if getattr(old, "damaged_parts", False) or old.number != number:
        raise ValueError(_INVALID)
    return old


def _recipe(sizes: object) -> str:
    """Only a fixed template and bounded numbers may enter the plate generator."""
    if not isinstance(sizes, dict) or not all(is_number(n) and abs(n) <= 1000 for n in sizes.values()):
        raise ValueError(_INVALID)
    if sizes.keys() == {"hole_diameter", "hole_x", "hole_y"}:
        return f"drill {sizes['hole_diameter']:.3f} mm hole at x {sizes['hole_x']:.3f} mm y {sizes['hole_y']:.3f} mm"
    if sizes.keys() == {"slot_length", "slot_width"}:
        return f"cut {sizes['slot_length']:.3f} mm by {sizes['slot_width']:.3f} mm center slot"
    raise ValueError(_INVALID)


def _relative(operations: object) -> tuple[Action, ...]:
    if not isinstance(operations, list) or not 1 <= len(operations) <= 8:
        raise ValueError(_INVALID)
    actions = []
    known = ("width", "depth", "height", "bore", "reach", "pitch", "port", "gap")
    for op in operations:
        if not isinstance(op, dict) or op.get("feature") not in known:
            raise ValueError(_INVALID)
        value = op.get("value_mm")
        if op.get("mode") == "keep" and value is None:
            actions.append(Action(op["feature"], "keep"))
        elif op.get("mode") == "by" and value is not None and is_number(value) and 0 < abs(value) <= 1e6:
            actions.append(Action(op["feature"], "by", value))
        else:
            raise ValueError("Which relative change should I repeat? Use a change such as widening by 4 mm.")
    if not any(a.mode == "by" for a in actions):
        raise ValueError(_INVALID)
    return tuple(actions)


def _matches(record: Row, request: Request, version: Version) -> bool:
    asked = record["requested"]
    return (
        asked.get("operations") == list(request.operations)
        and asked.get("sizes") == request.sizes
        and asked.get("checks") == request.checks
        and all(version.sizes.get(k) == v for k, v in request.sizes.items())
        and bool(record["measured"])
        and all(row.get("status") == "pass" for row in record["measured"])
    )


def plan(text: str, turn: Turn, base: Revision, triangles: list[Triangle]) -> tuple[str, Request] | None:
    if len(text) > 512 or not text.isascii():
        return None
    words = " ".join(text.lower().split()).removeprefix("please ").removesuffix(".")
    before = base.before
    if words == "repeat the last verified change":
        record = base.intent
        if not record or record["revision"] != before.number or record["design"] != turn.design.id:
            raise ValueError(_INVALID)
        actions = _relative(record["requested"].get("operations"))
        parent = _version(turn, record["parent"])
        if parent.code != before.code or parent.schema != before.schema:
            raise ValueError(_INVALID)
        original = planning.plan(parent, turn.designs.triangles(turn.design, parent), actions)
        if not _matches(record, original, before):
            raise ValueError(_INVALID)
        request = planning.plan(before, triangles, actions)
        return before.code, replace(request, source=f"repeated version {before.number}")

    match = re.fullmatch(rf"reuse (feature|{_SUBSET}) from version ([1-9][0-9]{{0,7}})", words)
    if not match:
        return None
    what, number = match.groups()
    old = _version(turn, int(number))
    if what == "feature":
        record = previous(turn.design, old)
        if not record:
            raise ValueError(_INVALID)
        parent = _version(turn, record["parent"])
        if parent.code != before.code or old.parts or old.edits:
            raise ValueError(_INVALID)
        recipe = _recipe(record["requested"].get("sizes"))
        made = features.plan(recipe, parent, turn.designs.triangles(turn.design, parent))
        if not made or made[0] != old.code or not _matches(record, made[1], old):
            raise ValueError(_INVALID)
        _results(made[1].checks, turn.designs.triangles(turn.design, old), ())
        current = features.plan(recipe, before, triangles)
        if not current:
            raise ValueError(_INVALID)
        return current[0], replace(current[1], source=f"reused feature from version {number}")

    if old.number >= before.number or old.code != before.code or old.schema != before.schema:
        raise ValueError(_INVALID)
    names = re.findall(_AXIS, what)
    if len(set(names)) != len(names):
        raise ValueError("Which dimensions should I reuse? Give each name once.")
    # A keep plan verifies that the saved slider actually describes the finished span, including scale.
    held = tuple(Action(name, "keep") for name in names)
    prior = planning.plan(old, turn.designs.triangles(turn.design, old), held)
    targets = tuple(Action(op["feature"], "set", op["target_mm"]) for op in prior.operations)
    request = planning.plan(before, triangles, targets)
    return before.code, replace(request, source=f"reused dimensions from version {number}")

"""Resolve English actions against the saved program and independent observations of the starting mesh."""

from __future__ import annotations

import math

from ..designs import Version
from ..edits import percent
from ..engine.errors import MakerError
from ..engine.stl import Triangle
from ..parts import named
from . import enclosure, sections
from .edit import _results
from .intent import Request, Row
from .language import Action

_AXES = {"width": "x", "height": "z", "depth": "y"}
_CASE = ("port", "pitch", "gap")
_BORE = {"radius": 2, "hole_radius": 2, "bore_radius": 2, "bore": 1, "diameter": 1, "hole_diameter": 1, "bore_diameter": 1}


def _control(before: Version, feature: str) -> tuple[str, int]:
    matches = []
    aliases = _BORE if feature == "bore" else {feature: 1}
    for key, spec in before.schema.items():
        label = str(spec.get("label", "")).lower().replace(" ", "_")
        names = {key.lower(), label} & aliases.keys()
        if names:
            known = {*_AXES, *_BORE, *_CASE, "reach"}
            if ({key.lower(), label} & known) - names:
                raise ValueError(f"The slider name and label conflict. Which slider controls {feature}?")
            factors = {aliases[n] for n in names}
            if len(factors) != 1 or key not in before.sizes or spec.get("kind", "length") != "length":
                raise ValueError(f"Which length slider controls {feature}? Check its name, label and units.")
            matches.append((key, factors.pop()))
    if len(matches) != 1:
        raise ValueError(f"Which single length slider controls {feature}? Check the available sliders.")
    return matches[0]


def _target(action: Action, current: float) -> float:
    if action.mode == "keep":
        return current
    if action.value is None:
        raise ValueError("Which dimension and value should change?")
    target = action.value + current if action.mode == "by" else action.value
    if action.mode == "percent":
        target = current * (1 + action.value / 100)
    if action.feature != "port" and target <= 0:
        raise ValueError(f"The current {action.feature} is {current:g} mm. What positive size should it have?")
    if action.direction and (target - current) * action.direction <= 0:
        raise ValueError(f"The current {action.feature} is {current:g} mm. Which direction and final size do you mean?")
    return round(target, 8)


def _dimension(feature: str, current: float, target: float, triangles, parts) -> list[Row]:
    if feature == "bore":
        if parts or min(current, target) <= 0.12:
            raise ValueError("Which vertical through-hole should change? Supply a centre and limits with clear-z.")
        # A long slot can admit a cylinder of the requested diameter. Also check two
        # near-centre spans in the lowest material band. This cannot certify roundness.
        if not triangles or len(triangles) > sections.MAX_TRIANGLES:
            raise ValueError("Which smaller mesh should be checked for a centred hole?")
        heights = sorted({z for triangle in triangles for _, _, z in triangle})
        if len(heights) < 2:
            raise ValueError("Which solid contains the opening?")
        z = heights[0] + (heights[1] - heights[0]) * 0.421

        def opening(diameter: float) -> list[Row]:
            return [
                {"metric": "clear_diameter_z", "x": 0, "y": 0, "min": diameter - 0.06, "max": diameter + 0.01},
                *sections.opening("x", 0.007, z, 0, diameter, 0.04),
                *sections.opening("y", z, 0.009, 0, diameter, 0.04),
            ]

        _results(opening(current), triangles, parts)
        return opening(target)
    if feature == "reach":
        if not any(part.name == "Arm" and part.bends for part in parts):
            raise ValueError("Which jointed Arm should be extended?")
        probes = [{"metric": "size_" + a, "part": "Arm", "min": 0} for a in "xyz"]
    else:
        check = {"metric": "size_" + _AXES[feature], "min": 0}
        if {p.name for p in parts} == {"Base", "Lid"} and feature == "width":
            probes = [{**check, "part": part} for part in ("Base", "Lid")]
        else:
            probes = [check]
    rows = _results(probes, triangles, parts)
    matched = [p for p, r in zip(probes, rows, strict=True) if math.isclose(r["measured"], current, abs_tol=1e-5, rel_tol=1e-7)]
    if len(matched) != (1 if feature == "reach" else len(probes)):
        raise ValueError(f"The {feature} slider doesn't identify a unique finished dimension. Which axis should be measured?")
    return [{**p, "min": target, "max": target} for p in matched]


def plan(before: Version, triangles: list[Triangle], actions: tuple[Action, ...]) -> Request:
    """No guess from a design title. One proposal contains all edits or none of them."""
    parts = named.of(before.posed, triangles)
    if before.parts and not parts:
        raise MakerError(422, "damaged_parts", "Cannot measure the saved parts.")
    scale = percent(before.edits) / 100
    sizes: dict[str, float] = {}
    checks: list[Row] = []
    keep: list[Row] = []
    operations: list[Row] = []
    controls = set()
    targets: dict[str, float] = {}
    retained: dict[str, float] = {}
    for action in actions:
        feature = action.feature
        key, factor = _control(before, feature)
        if key in controls:
            raise ValueError(f"Two instructions use {key}. What should its single value be?")
        controls.add(key)
        current = before.sizes[key] * scale * factor
        target = _target(action, current)
        keeping = action.mode == "keep"
        if not keeping:
            sizes[key] = target / (scale * factor)
        operations.append(
            {
                "feature": feature,
                "mode": action.mode,
                **({"percent": action.value} if action.mode == "percent" else {"value_mm": action.value}),
                "from_mm": current,
                "target_mm": target,
                "slider": key,
            }
        )
        if feature in _CASE:
            if key != feature:
                raise ValueError(f"Which {feature} control is linked to this enclosure?")
            (retained if keeping else targets)[feature] = target
        else:
            (keep if keeping else checks).extend(_dimension(feature, current, target, triangles, parts))
    # On known Base/Lid designs, guard neighbouring features for this edit only.
    if {p.name for p in parts} == {"Base", "Lid"}:
        for feature in _CASE:
            if feature in before.sizes and feature not in controls:
                targets[feature] = before.sizes[feature] * scale
    if targets:
        checks.extend(enclosure.plan(before, triangles, targets))
    if retained:
        keep.extend(enclosure.plan(before, triangles, retained))
    if parts:
        checks.append({"metric": "part_count", "min": len(parts), "max": len(parts)})
    return Request(sizes, checks, tuple(keep), source="local English", operations=tuple(operations))

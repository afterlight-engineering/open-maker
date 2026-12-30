"""A local, read-only view of a single saved version. No chat, drawing or slicing."""

from __future__ import annotations

import re
from importlib import import_module
from typing import Any

from ..designs import Designs, Version
from ..engine.errors import MakerError
from ..engine.geometry import is_number
from ..engine.stl import Triangle
from ..parts import named
from ..turn import may_run
from .edit import _groups, _results
from .intent import Row, previous


def _invalid() -> MakerError:
    return MakerError(409, "review_changed", "The saved checks no longer match. Open the original version or verify a new edit.")


def _checks(intent: Row, version: Version, mesh: list[Triangle]) -> list[Row]:
    """Use the writer's ordering. Keep a protection even if it also meets a new request."""
    asked = intent["requested"].get("checks")
    kept = intent["protected"]
    if not isinstance(asked, list) or not 1 <= len(asked) <= 24:
        raise _invalid()
    unique = []
    for row in asked + kept:
        if row not in unique:
            unique.append(row)
    geometry, samples = _groups(unique)
    saved = intent["measured"]
    # Turn-only limits can be present alongside the persistent protections.
    checks = [
        {k: v for k, v in row.items() if v is not None and k not in {"status", "code", "hint", "unit", "measured"}}
        for row in saved
    ]
    if any(row not in checks for row in geometry + samples) or any(r in checks[:i] for i, r in enumerate(checks)):
        raise _invalid()
    parts = named.of(version.posed, mesh)
    if version.parts and not parts:
        raise _invalid()
    fresh = _results(checks, mesh, parts)
    evidence = []
    for index, (check, row, old) in enumerate(zip(checks, fresh, saved, strict=True)):
        if old["status"] != "pass" or old["unit"] != row["unit"] or old["measured"] != row["measured"]:
            raise _invalid()
        roles = [role for role, group in (("edit", asked), ("protected", kept)) if check in group]
        evidence.append(
            {
                "id": f"{version.number}/{index}",
                "roles": roles or ["turn"],
                **check,
                "value": row["measured"],
                "unit": row["unit"],
            }
        )
    return evidence


def report(store: Designs, given: Row, slicing: Any = None) -> Row:
    if given.keys() - {"design", "shown", "batch"} or type(given.get("shown")) is not int:
        raise MakerError(422, "review_request", "Choose a saved version.")
    design = store.open(given.get("design"))
    with design.lock:
        if design.shown != given["shown"] or str(design.shown) in design.unsaved or design.archived:
            raise MakerError(409, "review_stale", "Save any changes and review the shown version again.")
        version = may_run(store.version(design, design.shown))
        if getattr(version, "damaged_parts", False):
            raise _invalid()
        view = {"format": 1, "design": design.id, "revision": version.number}
        intent = previous(design, version)
        if intent is None:
            return {**view, "state": "missing"}
        try:
            mesh, bound = store.review_mesh(design, version, intent)
            checks = _checks(intent, version, mesh)
            sizes = intent["requested"]["sizes"]
            if (
                not isinstance(sizes, dict)
                or not sizes
                or any(k not in version.sizes or not is_number(v) for k, v in sizes.items())
            ):
                raise _invalid()
            sliders = [{"name": k, "proposed": v, "saved": version.sizes[k]} for k, v in sizes.items()]
        except (OSError, KeyError, TypeError, ValueError, MakerError) as exc:
            raise _invalid() from exc
        source = intent["source"]
        if not re.fullmatch(
            r"user|agent|local English|measured fit|minimum mesh volume|local plate cut|(?:user from|repeated|reused (?:feature|dimensions) from) version [0-9]{1,10}",
            source,
        ):
            source = "verified edit"
        return {
            **view,
            "state": "current",
            "parent": intent["parent"],
            "source": source,
            "sliders": sliders,
            "corrected": bool(intent["assumed"]),
            "trials": intent["requested"].get("volume_trials", []) if bound and source == "minimum mesh volume" else [],
            "checks": checks,
            "make": _recorded(slicing if bound else None, design.id, version.number, given.get("batch")),
        }


def _plate(slicing: Any, item: Any) -> Row:
    """Only compare opposite supports settings for an identical owner fingerprint."""
    row = item.result
    delta = None
    other = slicing.outputs.lookup(item.fingerprint, not row["supports"], reviewing=False)
    if other and all(is_number(r.get(k)) for r in (row, other) for k in ("seconds", "grams")):
        compare = import_module("open_maker.printing.supports").compare
        off, on = (other, row) if row["supports"] else (row, other)
        delta = compare(off, on, f"Plate {row['plate']}")
    return {
        "plate": row["plate"],
        "parts": row["parts"],
        "supports": row["supports"],
        "delta": delta,
        "warnings": len(row.get("warnings", [])),
        "layer_mm": row["process"].get("layer_height"),
        **{k: row[k] if is_number(row.get(k)) and row[k] >= 0 else None for k in ("seconds", "grams")},
    }


def _recorded(slicing: Any, design: str, number: int, batch: object) -> Row:
    """Read retained outputs only. Never assume the current profile still matches the recorded one."""
    missing = {"state": "missing"}
    if slicing is None:
        return missing
    try:
        if batch is not None:
            if not isinstance(batch, str):
                return missing
            items = slicing.outputs.batch(batch).items
        else:
            item = slicing.outputs.previous({"design": design, "number": number})
            if item is None:
                return missing
            items = [item]
        plates = []
        for index, item in enumerate(items, 1):
            row = item.result
            if (row["design"], row["number"], row["plate"]) != (design, number, index) or not item.fingerprint:
                return missing
            if not item.present() or item.expired:
                return {"state": "stale"}
            slicing._check_review(item)
            plates.append(_plate(slicing, item))
        first = items[0].result
        if batch is not None and (
            any(i.result["plates"] != len(items) for i in items) or slicing.outputs.batch(batch).items != items
        ):
            return missing
        if batch is None and slicing.outputs.previous({"design": design, "number": number}) is not items[0]:
            return {"state": "stale"}
        profile = first.get("profile") or {}
        result: Row = {
            "state": "recorded",
            "printer": first["printer"],
            "material": first["material"],
            "filament": profile.get("filament"),
            "slicer": first["slicer"],
            "version": first["version"],
            "plates": plates,
            "total": first["plates"],
        }
        if len(plates) == first["plates"]:
            for k in ("seconds", "grams"):
                if all(p[k] is not None for p in plates):
                    result[k] = sum(p[k] for p in plates)
        return result
    except MakerError:
        return {"state": "stale"}

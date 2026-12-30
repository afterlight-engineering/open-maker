"""Validate the actual final drawing, then publish that same drawing under the normal writer lock."""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from importlib import import_module
from inspect import signature
from typing import Any

from ..designs import Design, Designs, Version, writes
from ..engine import Drawing
from ..engine.closed import bodies
from ..engine.errors import MakerError
from ..engine.geometry import is_number
from ..engine.program import params_for, source, validate_source
from ..parts import named
from ..turn import Turn, may_run
from . import sections
from .intent import Request, Row, previous


@dataclass(frozen=True)
class Revision:
    before: Version
    state: Row
    intent: Row | None
    transient: list[Row]


def capture(turn: Turn) -> Revision:
    design = turn.design
    with design.lock:
        before = may_run(turn.designs.version(design, design.shown))
        if getattr(before, "damaged_parts", False):
            raise MakerError(409, "damaged_parts", "Check this version’s saved parts before editing.")
        if str(before.number) in design.unsaved:
            raise MakerError(409, "draft", "Save your manual changes first.")
        return Revision(
            before, copy.deepcopy(design.describe()), previous(design, before), copy.deepcopy(getattr(turn, "protected", []))
        )


class Rejected(MakerError):
    def __init__(self, rows: list[Row]):
        self.rows = rows
        bad = next(row for row in rows if row["status"] != "pass")
        value = bad["measured"]
        seen = "unknown" if value is None else f"{value:g} {bad['unit']}"
        super().__init__(422, bad["code"], f"Kept the original. {bad.get('part', '')} {bad['metric']} was {seen}. {bad['hint']}")


def _requirements():
    try:
        return import_module("open_maker.engine.requirements")
    except ModuleNotFoundError as exc:
        raise MakerError(409, "needs_core", "This edit needs the core geometry checks.") from exc


def _groups(checks: list[Row]) -> tuple[list[Row], list[Row]]:
    geometry, samples = [], []
    for row in checks:
        (samples if isinstance(row, dict) and row.get("metric") == "section" else geometry).append(row)
    return (_requirements().validate(geometry) if geometry else [], sections.validate(samples) if samples else [])


def _results(checks, triangles, pieces) -> list[Row]:
    geometry, samples = _groups(checks)
    checks = geometry + samples
    rows = _requirements().evaluate(geometry, triangles, pieces) if geometry else []
    if samples:
        rows.extend(sections.evaluate(samples, triangles, pieces))
    if len(rows) != len(checks) or any(
        not isinstance(row, dict)
        or row.get("status") not in ("pass", "fail", "not_checked")
        or not isinstance(row.get("code"), str)
        or not isinstance(row.get("hint"), str)
        or "measured" not in row
        or row.get("part") != check.get("part")
        or any(row.get(k) != v for k, v in check.items())
        or row.get("unit") != ("parts" if check["metric"] == "part_count" else "mm")
        or (row.get("status") != "not_checked" and not is_number(row.get("measured")))
        for check, row in zip(checks, rows, strict=True)
    ):
        raise MakerError(422, "missing_measurement", "The final mesh could not be measured reliably.")
    if not all(row["status"] == "pass" for row in rows):
        raise Rejected(rows)
    return rows


def _check_current(turn: Turn, base: Revision) -> None:
    if turn.stopped or turn.over:
        raise MakerError(409, "stopped", "This edit has stopped.")
    if capture(turn) != base:
        raise MakerError(409, "stale", "The design changed. Read the shown version again.")


@writes
def _publish(
    store: Designs, design: Design, turn: Turn, base: Revision, drawn: Drawing, bent: dict[str, float], record: Row
) -> Version:
    with design.lock:
        _check_current(turn, base)
        # The ordinary writer can recover a damaged manifest from memory. Require the saved state here.
        if store._load(design.id, design.folder).describe() != base.state:
            raise MakerError(409, "stale", "The saved design changed. Read the shown version again.")
        # Only the integration patch supports saving evidence in the same immutable version.
        writer: Any = store.add
        return writer(design, drawn, "Verified edit", bent, ai_before=base.before, intent=record)


@dataclass(frozen=True)
class Candidate:
    drawn: Drawing
    bent: dict[str, float]
    record: Row


def _candidate(turn: Turn, base: Revision, request: Request) -> Candidate:
    request = copy.deepcopy(request)
    _check_current(turn, base)
    if request.unresolved or not request.sizes or not request.checks:
        raise MakerError(422, "question", "Specify the edit and the final dimensions to measure.")
    if "intent" not in signature(Designs.add).parameters:
        raise MakerError(409, "needs_writer", "This edit needs the verified version writer.")
    before = base.before
    protected = list(base.intent["protected"]) if base.intent else []
    for check in request.keep:
        if set(check) == {"metric"} and check["metric"] in ("size_x", "size_y", "size_z"):
            mesh = turn.designs.triangles(turn.design, before)
            pieces = named.of(before.posed, mesh)
            probe = {**check, "min": 0}
            value = _results([probe], [] if before.parts and not pieces else mesh, pieces)[0]["measured"]
            check = {**check, "min": value, "max": value}
        if check not in protected:
            protected.append(check)
    if request.operations and protected:
        _groups(protected)  # validate stored limits before comparing them
        for check in request.checks:
            for held in protected:
                if check.keys() != held.keys() or any(check[k] != held[k] for k in check if k not in ("min", "max")):
                    continue
                if "min" in held and "max" in held and (check["max"] < held["min"] or held["max"] < check["min"]):
                    raise MakerError(
                        422, "protected", "This change conflicts with a protected measurement. Keep its original value."
                    )
    checks = []
    for row in request.checks + protected + base.transient:
        if row not in checks:
            checks.append(row)
    _groups(checks)
    program = source(request.program if request.program is not None else before.code)
    schema = validate_source(program)
    if request.program is not None and any(schema.get(key) != spec for key, spec in before.schema.items()):
        raise MakerError(422, "changed_schema", "The new feature would replace existing controls.")
    optional = request.restore_on_miss
    if optional is not None and (
        not isinstance(optional, str)
        or len(request.sizes) != 2
        or optional not in request.sizes
        or optional not in before.sizes
        or schema[optional].get("kind", "length") != "length"
        or request.sizes[optional] == before.sizes[optional]
        or request.fit
        or request.origin is not None
        or request.operations
        or request.program is not None
    ):
        raise MakerError(422, "retry", "Name one optional length in a two-slider proposal.")
    proposed = request.sizes
    assumptions = []
    for attempt in range(2):
        sizes = params_for(schema, {**before.sizes, **proposed})
        if pinned := getattr(turn.design, "pinned", None):
            for key, value in pinned(before).items():
                if sizes.get(key) != value or schema[key].get("kind") != before.schema[key].get("kind"):
                    raise MakerError(422, "locked_size", f"Keep the locked slider {key} at {value:g}.")
        if sizes == before.sizes and not request.widths:
            raise MakerError(422, "unchanged", "The slider values are already set.")
        drawn = turn.engine.draw(program, sizes, lambda: turn.stopped, before.edits)
        if drawn.program != program or drawn.schema != schema:
            raise MakerError(422, "wrong_program", "The final drawing did not match the requested program.")
        bent = named.left_so(drawn.parts, before.parts, before.bent)
        if bent != before.bent or drawn.edits != before.edits or drawn.sizes != sizes:
            raise MakerError(422, "manual_change", "Could not keep the saved pose, edits or slider values.")
        pieces = tuple(
            p._replace(bends={**p.bends, "at": bent[p.name]}) if p.bends and p.name in bent else p for p in drawn.parts
        )
        prior_joints = {p["name"]: (p["on"], p["bends"]["at"]) for p in before.posed if p["bends"]}
        if {p.name: (p.on, p.bends["at"]) for p in pieces if p.bends} != prior_joints:
            raise MakerError(422, "changed_joint", "The parts no longer have the same joints and angles.")
        try:
            rows = _results(checks, drawn.triangles, pieces)
            break
        except Rejected as exc:
            if optional is not None and not attempt:
                misses = [row for row in exc.rows if row["status"] != "pass"]
                if len(misses) != 1 or misses[0]["status"] != "fail":
                    raise
                # Only the caller's optional length may revert. Recheck every limit on the new drawing.
                original = before.sizes[optional]
                assumptions.append(
                    {
                        "source": "saved slider",
                        "slider": optional,
                        "initial": proposed[optional],
                        "retry": original,
                        "failed_check": misses[0],
                    }
                )
                proposed = {**proposed, optional: original}
                del drawn, pieces
                _check_current(turn, base)
                continue
            failure = exc.rows[0]
            if (
                not request.fit
                or attempt
                or len(proposed) != 1
                or failure["status"] != "fail"
                or any(r["status"] != "pass" for r in exc.rows[1:])
                or failure["code"] != "size_outside_limits"
                or failure["min"] != failure["max"]
                or failure["measured"] <= 0
                or checks[0]["metric"] != failure["metric"]
            ):
                raise
            key, seed = next(iter(proposed.items()))
            if request.origin is None:
                candidate = seed * failure["min"] / failure["measured"]
            else:
                # One secant step only, using the saved result and the private miss.
                delta = failure["measured"] - request.origin
                if abs(delta) < 1e-5 or (seed - before.sizes[key]) * delta <= 0:
                    raise
                candidate = seed + (failure["min"] - failure["measured"]) * (seed - before.sizes[key]) / delta
            if schema[key].get("kind", "length") != "length" or candidate in (seed, before.sizes[key]):
                raise
            proposed = {key: candidate}
            assumptions.append(
                {
                    "source": "proportional estimate" if request.origin is None else "two measured points",
                    **({"starting_mm": request.origin} if request.origin is not None else {}),
                    "slider": key,
                    "initial": seed,
                    "observed_mm": failure["measured"],
                    "retry": candidate,
                }
            )
            del drawn, pieces
            _check_current(turn, base)
    else:
        raise MakerError(422, "budget", "No more attempts for this edit.")
    record = {
        "format": 1,
        "design": turn.design.id,
        "parent": before.number,
        "source": request.source,
        "requested": {"sizes": request.sizes, "checks": request.checks, "fit": request.fit},
        "assumed": assumptions,
        "measured": rows,
        "protected": protected,
        "unresolved": [],
    }
    if optional is not None:
        record["requested"]["restore_on_miss"] = optional
    if request.operations:
        record["requested"]["operations"] = list(request.operations)
    _check_current(turn, base)
    return Candidate(drawn, bent, record)


def evaluate(turn: Turn, base: Revision, request: Request) -> Candidate:
    if not request.widths:
        return _candidate(turn, base, request)
    if not 2 <= len(request.widths) <= 4 or len(request.sizes) != 1 or request.fit:
        raise MakerError(422, "budget", "Compare two to four widths.")
    key = next(iter(request.sizes))
    best: Candidate | None = None
    smallest = float("inf")
    trials = []
    for width in request.widths:
        trial = replace(request, sizes={key: width}, checks=[{"metric": "size_x", "min": width, "max": width}])
        result = _candidate(turn, base, trial)
        if result.drawn.parts or len(result.drawn.triangles) > sections.MAX_TRIANGLES:
            raise MakerError(422, "volume", "Compare smaller single solids.")
        volume = float(bodies(result.drawn.triangles)[1].sum())
        if not is_number(volume) or volume <= 0:
            raise MakerError(422, "volume", "The volume could not be measured.")
        trials.append({"width_mm": width, "volume_mm3": volume})
        if volume < smallest:
            smallest, best = volume, result
        del result
    if best is None:
        raise MakerError(422, "volume", "No volume could be compared.")
    best.record["requested"]["volume_trials"] = trials
    if best.drawn.sizes == base.before.sizes:
        raise MakerError(
            422, "unchanged", f"The current width already uses the least material among these choices ({smallest:g} mm³)."
        )
    return best


def edit(turn: Turn, base: Revision, request: Request) -> Version:
    candidate = evaluate(turn, base, request)
    return _publish(turn.designs, turn.design, turn, base, candidate.drawn, candidate.bent, candidate.record)

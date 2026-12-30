"""Check a local program with python -m tools.parameter_sweep PROGRAM [--draw].

By default, sample the defaults, slider extremes and linked limits. --all-steps
checks each slider independently with all others at their defaults. Rejected
combinations are reported, never drawn. --corners adds pairwise extrema and linked boundaries.
Only --draw starts isolated workers. Full mesh coverage means every requested
case drew without adjustments. It cannot verify dimensions or unsampled combinations.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from collections.abc import Iterator
from contextlib import closing, nullcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

from open_maker.engine import requirements
from open_maker.engine.box import NoBox
from open_maker.engine.errors import MakerError, error_payload
from open_maker.engine.geometry import size_mm
from open_maker.engine.native import Native
from open_maker.engine.program import MAX_SOURCE_CHARS, params_for, submitted, validate_source
from open_maker.words import understood

MAX_SAMPLE = 32
MAX_ALL = 1024
Schema = dict[str, dict[str, float | str]]
Sizes = dict[str, float]


def _too_many() -> MakerError:
    return MakerError(422, "trial_limit", f"Checking all steps would exceed {MAX_ALL} trials. Use a bounded sample instead.")


def _steps(spec: dict[str, float | str]) -> Iterator[float]:
    # Decimal steps avoid skipping or repeating the endpoint.
    low, high, step = (Fraction(str(spec[k])) for k in ("min", "max", "step"))
    steps = (high - low) // step
    if steps >= MAX_ALL:
        raise _too_many()
    for index in range(steps + 1):
        yield float(low + index * step)
    if low + steps * step < high:
        yield float(high)


def _probes(schema: Schema, defaults: Sizes, all_steps: bool, corners: bool) -> Iterator[tuple[str, Sizes]]:
    yield "defaults", defaults
    for name, spec in schema.items():
        if all_steps:
            for value in _steps(spec):
                yield "step", {name: value}
        else:
            yield "min", {name: float(spec["min"])}
            yield "max", {name: float(spec["max"])}

    if all_steps:
        if corners:
            adjustable = [key for key, spec in schema.items() if spec["min"] != spec["max"]]
            for a, b in itertools.combinations(adjustable, 2):
                for x, y in itertools.product(("min", "max"), repeat=2):
                    yield "corner", {a: float(schema[a][x]), b: float(schema[b][y])}
        else:
            return
    for name, spec in schema.items():
        other = spec.get("max_from")
        if not isinstance(other, str):
            continue
        low, high = float(spec["min"]), float(spec["max"])
        parent = schema[other]
        sources = itertools.chain([float(parent["value"])], _steps(parent)) if all_steps else (float(parent[key]) for key in ("value", "min", "max"))
        for source in sources:
            limit = source * float(spec["max_factor"]) + float(spec["max_offset"])
            if spec.get("kind") == "count":
                limit = math.floor(limit + 1e-12)
            edge = min(high, max(low, limit))
            yield "linked limit", {other: source, name: edge}
            if low <= limit < high:
                yield "above limit", {other: source, name: min(high, edge + float(spec["step"]))}


def _select(schema: Schema, trials: int, all_steps: bool, corners: bool = False) -> tuple[list[dict[str, Any]], bool]:
    defaults = params_for(schema, None)
    rows: list[dict[str, Any]] = []
    seen: set[tuple[float, ...]] = set()
    for reason, changes in _probes(schema, defaults, all_steps, corners):
        sizes = defaults | {name: int(value) if schema[name].get("kind") == "count" else value for name, value in changes.items()}
        key = tuple(sizes.values())
        if key in seen:
            continue
        if len(rows) == trials:
            if all_steps:
                raise _too_many()
            return rows, True
        seen.add(key)
        row: dict[str, Any] = {"reason": reason, "sizes": sizes}
        try:
            sizes = params_for(schema, sizes)
            row.update(status="validated", sizes=sizes)
        except MakerError as error:
            row.update(status="rejected", error=error_payload(error)["error"])
        row["covers"] = {name: sizes[name] for name in changes}
        rows.append(row)
    return rows, False


def _coverage(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        if row["reason"] != "defaults" and len(row["covers"]) > 1:
            continue
        for key in row["covers"]:
            tally = counts.setdefault(key, {"planned": 0, "drawn": 0, "rejected": 0, "failed": 0, "adjusted": 0})
            tally["planned"] += 1
            if row["status"] in {"drawn", "rejected", "failed"}:
                tally[row["status"]] += 1
            if row.get("notes"):
                tally["adjusted"] += 1
    return counts


def _suggest(rows: list[dict[str, Any]], schema: Schema) -> None:
    """Suggest a measured, unadjusted combination without changing any other inputs."""

    passing = [row["sizes"] for row in rows if row.get("met") is True and not row["notes"]]
    for row in rows:
        if row["reason"] == "defaults" or row.get("met") is True:
            continue
        current = row["sizes"]
        keys = row["covers"]
        others = current.keys() - keys.keys()
        candidates = (s for s in passing if all(s[k] == current[k] for k in others))
        # Compare in units of slider steps. Prefer smaller values in an exact tie.
        best = min(candidates, default=None, key=lambda s: (
            sum(abs(s[k] - current[k]) / float(schema[k]["step"]) for k in keys), tuple(s[k] for k in keys),
        ))
        if best is not None:
            row["suggestion"] = {k: {"from": current[k], "to": best[k]} for k in keys if current[k] != best[k]}


def sweep(program: str, *, trials: int = 12, draw: bool = False, all_steps: bool = False, corners: bool = False,
          checks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """A validation rejection is evidence about the slider domain, not a failed drawing."""
    report: dict[str, Any] = {"ok": True, "draw": draw, "all_steps": all_steps, "trials": [], "truncated": False, "full_mesh_coverage": False, "corners": corners}
    try:
        if checks is not None:
            checks = requirements.validate(checks)
            if not draw:
                raise MakerError(422, "bad_sample", "Use --draw to measure the final meshes.")
            report["requirements_verified"] = False
        if corners and not all_steps:
            raise MakerError(422, "bad_sample", "Use --corners with --all-steps.")
        if not 1 <= trials <= MAX_SAMPLE:
            raise MakerError(422, "trial_limit", f"Choose 1 to {MAX_SAMPLE} trials.")
        code = submitted(program)
        schema = validate_source(code)
        rows, report["truncated"] = _select(schema, MAX_ALL if all_steps else trials, all_steps, corners)
        if draw and (reason := Native.why_not()):
            raise OSError(reason)
        with closing(Native()) if draw else nullcontext() as engine:
            for row in rows:
                report["trials"].append(row)
                if engine is None or row["status"] == "rejected":
                    continue
                try:
                    shape = engine.draw(code, row["sizes"])
                    row.update(
                        status="drawn", size_mm=size_mm(shape.triangles), triangles=len(shape.triangles),
                        parts=[part.name for part in shape.parts], notes=list(shape.notes), peak_bytes=shape.peak_bytes,
                    )
                    if checks:
                        found = requirements.evaluate(checks, shape.triangles, shape.parts)
                        row.update(measurements=found, met=all(r["status"] == "pass" for r in found))
                        if not row["met"]:
                            report["ok"] = False
                    del shape
                except MakerError as error:
                    report["ok"] = False
                    row.update(status="failed", error=error_payload(error)["error"])
                    if error.status >= 500 or error.code in {"drawing_memory", "stopped"}:
                        report["truncated"] |= len(report["trials"]) < len(rows)
                        break
        if all_steps:
            report["controls"] = _coverage(rows)
            report["full_mesh_coverage"] = draw and not report["truncated"] and all(row["status"] == "drawn" and not row["notes"] for row in rows)
            if checks:
                report["requirements_verified"] = report["full_mesh_coverage"] and all(row.get("met") for row in rows)
                _suggest(report["trials"], schema)
    except OSError as error:
        report.update(ok=False, truncated=True, error=error_payload(NoBox(str(error)))["error"])
    except MakerError as error:
        report.update(ok=False, error=error_payload(error)["error"])
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--trials", type=int, choices=range(1, MAX_SAMPLE + 1), default=12, help="Maximum sample size, including rejected cases (default 12).")
    modes.add_argument("--all-steps", action="store_true", help=f"Every step, endpoint and default, up to {MAX_ALL} unique trials.")
    parser.add_argument("--draw", action="store_true", help="Make final meshes in isolated workers.")
    parser.add_argument("--requirements", help="With --draw, a JSON list of check requirements for every final mesh.")
    parser.add_argument("--corners", action="store_true", help="With --all-steps, add endpoint pairs and linked limits at each parent stop.")
    args = parser.parse_args(argv)
    try:
        if not args.program.is_file():
            raise OSError("Choose an existing local program file.")
        with args.program.open(encoding="utf-8") as source:
            code = source.read(MAX_SOURCE_CHARS + 1)
        checks = None
        if args.requirements is not None:
            checks = understood(args.requirements)
            if not isinstance(checks, list):
                raise ValueError("Give requirements as a JSON list.")
    except (OSError, ValueError) as error:
        report = {"ok": False, "error": {"code": "input", "message": str(error)}, "trials": []}
    else:
        report = sweep(code, trials=args.trials, draw=args.draw, all_steps=args.all_steps, corners=args.corners, checks=checks)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

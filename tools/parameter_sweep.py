"""Check a local program with python -m tools.parameter_sweep PROGRAM [--draw].

By default, sample the defaults, slider extremes and linked limits. --all-steps
checks each slider independently with all others at their defaults. Rejected
combinations are reported, never drawn. --corners adds pairwise extrema and linked boundaries.
Only --draw starts isolated workers. Full mesh coverage means every requested
case drew without adjustments. It cannot verify dimensions or unsampled combinations.
--verify REPORT checks saved evidence against the current program and requirements without drawing.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import platform
from collections.abc import Iterator
from contextlib import closing, nullcontext
from fractions import Fraction
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from open_maker.engine import box, requirements
from open_maker.engine.box import NoBox
from open_maker.engine.errors import MakerError, error_payload
from open_maker.engine.geometry import size_mm
from open_maker.engine.native import Native
from open_maker.engine.program import MAX_SOURCE_CHARS, params_for, submitted, validate_source
from open_maker.words import understood

MAX_SAMPLE = 32
MAX_ALL = 1024
MAX_REPORT_BYTES = 32 * 1024**2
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


def _digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _inputs(code: str, schema: Schema, checks: list[dict[str, Any]], corners: bool) -> dict[str, Any]:
    """Name the exact inputs. Reading distribution metadata keeps CAD imports inside the worker."""

    root = Path(requirements.__file__).resolve().parents[1]
    sources = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
               for folder in ("engine", "parts", "edits") for p in (root / folder).glob("*.py")}
    sources["sweep"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    runtime = {name: version(name) for name in ("open-maker", "build123d", "nanocct", "numpy", "scipy")}
    runtime.update(python=platform.python_version(), system=platform.system(), machine=platform.machine())
    return {
        "format": 1, "program_sha256": hashlib.sha256(code.encode()).hexdigest(),
        "controls": schema, "defaults": params_for(schema, None), "requirements": checks,
        "scope": {"fresh_final_mesh": True, "single_controls_at_defaults": True, "corners": corners,
                  "arbitrary_typed_values": False, "saved_edits": False, "pins": False},
        "runtime": runtime, "wall_seconds": box.WALL_SECONDS,
        "worker_sha256": hashlib.sha256(box.RUNNER.read_bytes()).hexdigest(), "validation_sha256": _digest(sources),
    }


def matches(report: Any, program: str, checks: list[dict[str, Any]], *, corners: bool = False) -> bool:
    """Check for stale or accidentally changed evidence, without treating a checksum as a signature."""

    if not isinstance(report, dict) or not isinstance(report.get("evidence"), dict):
        return False
    try:
        payload = dict(report)
        record = payload.pop("evidence")
        schema = validate_source(submitted(program))
        expected = _inputs(program, schema, requirements.validate(checks), corners)
        if _digest(record) != _digest({**expected, "report_sha256": _digest(payload)}):
            return False
        if not all(payload[k] is True for k in ("ok", "draw", "all_steps", "full_mesh_coverage", "requirements_verified")):
            return False
        if payload["truncated"] is not False or payload["corners"] is not corners or not schema:
            return False
        planned, _ = _select(schema, MAX_ALL, True, corners)
        rows = payload["trials"]
        if len(rows) != len(planned) or payload["controls"] != _coverage(rows):
            return False
        for wanted, row in zip(planned, rows, strict=True):
            if wanted["status"] != "validated" or any(row[key] != wanted[key] for key in ("reason", "covers", "sizes")):
                return False
            if row["status"] != "drawn" or row["notes"] != [] or row["met"] is not True:
                return False
            if not requirements.passed(checks, row["measurements"]):
                return False
        return True
    except (MakerError, PackageNotFoundError, OSError, ValueError, TypeError, KeyError, RecursionError):
        return False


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
        initial = _inputs(code, schema, checks, corners) if checks and all_steps and schema else None
        with closing(Native()) if draw else nullcontext() as engine:
            for row in rows:
                report["trials"].append(row)
                if engine is None or row["status"] == "rejected":
                    continue
                try:
                    shape = engine.draw(code, row["sizes"])
                    if initial and (shape.program != code or shape.schema != schema or shape.sizes != row["sizes"] or shape.edits):
                        raise MakerError(422, "changed_inputs", "The final drawing used different inputs. Run the sweep again.")
                    row.update(
                        status="drawn", size_mm=size_mm(shape.triangles), triangles=len(shape.triangles),
                        parts=[part.name for part in shape.parts], notes=list(shape.notes), peak_bytes=shape.peak_bytes,
                    )
                    if checks:
                        found = requirements.evaluate(checks, shape.triangles, shape.parts)
                        row.update(measurements=found, met=requirements.passed(checks, found))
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
                if initial and report["requirements_verified"]:
                    report["evidence"] = {**initial, "report_sha256": _digest(report)}
                    if not matches(report, program, checks, corners=corners):
                        del report["evidence"]
                        report["requirements_verified"] = report["full_mesh_coverage"] = False
                        raise MakerError(422, "changed_inputs", "The sweep inputs or runtime changed. Run the sweep again.")
    except PackageNotFoundError:
        report.update(ok=False, error={"code": "runtime", "message": "Cannot identify the installed CAD runtime."})
    except OSError as error:
        report.update(ok=False, truncated=True, error=error_payload(NoBox(str(error)))["error"])
    except MakerError as error:
        report.update(ok=False, error=error_payload(error)["error"])
    return report


def _program(path: Path) -> str:
    if not path.is_file():
        raise OSError("Choose an existing local program file.")
    with path.open(encoding="utf-8", newline="") as source:
        return source.read(MAX_SOURCE_CHARS + 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--trials", type=int, choices=range(1, MAX_SAMPLE + 1), default=12, help="Maximum sample size, including rejected cases (default 12).")
    modes.add_argument("--all-steps", action="store_true", help=f"Every step, endpoint and default, up to {MAX_ALL} unique trials.")
    modes.add_argument("--verify", type=Path, help="Check a complete measured sweep against current inputs without running CAD.")
    parser.add_argument("--draw", action="store_true", help="Make final meshes in isolated workers.")
    parser.add_argument("--requirements", help="With --draw, a JSON list of check requirements for every final mesh.")
    parser.add_argument("--corners", action="store_true", help="With --all-steps, add endpoint pairs and linked limits at each parent stop.")
    args = parser.parse_args(argv)
    try:
        code = _program(args.program)
        checks = None
        if args.requirements is not None:
            checks = understood(args.requirements)
            if not isinstance(checks, list):
                raise ValueError("Give requirements as a JSON list.")
        if args.verify:
            if args.draw or not checks or not args.verify.is_file():
                raise ValueError("Use --verify with a local report and --requirements, without --draw.")
            with args.verify.open("rb") as saved:
                data = saved.read(MAX_REPORT_BYTES + 1)
            if len(data) > MAX_REPORT_BYTES:
                raise ValueError("Choose a report of at most 32 MiB.")
            prior = understood(data)
            if not matches(prior, code, checks, corners=args.corners):
                raise ValueError("Missing, incomplete or stale evidence. Repeat the measured sweep.")
            report = {"ok": True, "requirements_verified": True, "scope": prior["evidence"]["scope"]}
        else:
            report = sweep(code, trials=args.trials, draw=args.draw, all_steps=args.all_steps, corners=args.corners, checks=checks)
        if report.get("requirements_verified") and _program(args.program) != code:
            raise ValueError("The program changed during the check. Run it again.")
    except (OSError, ValueError) as error:
        report = {"ok": False, "error": {"code": "input", "message": str(error)}, "trials": []}
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

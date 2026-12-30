"""Measure an edit to a trusted local program in the ordinary isolated CAD engine.

python -m tools.design_benchmark part.py --sizes '{"width":60}' --requirements '[{"metric":"size_x","min":60,"max":60}]'

Each run starts cold at defaults, primes the preview, previews the edit, then draws
the edit in a fresh box. A primed preview can still need a new box. Peak bytes are
sampled only for the two full draws. The check timer covers the requested final
measurements. Timings exclude rendering, transfers to the browser and persistence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import statistics
from contextlib import closing, suppress
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter
from typing import Any

from open_maker.engine import requirements
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native
from open_maker.engine.program import params_for, submitted, validate_source
from open_maker.parts import named
from open_maker.words import understood
from tools.parameter_sweep import _program


def _trial(code: str, sizes: dict[str, float], checks: list[dict[str, Any]]) -> dict[str, Any]:
    with closing(Native()) as engine:
        start = perf_counter()
        before = engine.draw(code)
        cold = perf_counter() - start
        if engine.rough(code, before.sizes) is None:
            raise ValueError("Preview cancelled")
        start = perf_counter()
        preview = engine.rough(code, sizes)
        primed = perf_counter() - start
        if preview is None or not preview.triangles:
            raise ValueError("Preview unavailable")
        start = perf_counter()
        after = engine.draw(code, sizes)
        final = perf_counter() - start
    start = perf_counter()
    readings = requirements.evaluate(checks, after.triangles, after.parts)
    verified = requirements.passed(checks, readings)
    check = perf_counter() - start
    parts = named.kept(after.parts)
    identity = hashlib.sha256(json.dumps(parts, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return {
        "ms": {"cold": cold * 1000, "primed_preview": primed * 1000, "final": final * 1000, "check": check * 1000},
        "peak_full_draw_bytes": max(before.peak_bytes, after.peak_bytes) or None,
        "preview_triangles": len(preview.triangles), "final_triangles": len(after.triangles),
        "stl_sha256": hashlib.sha256(after.stl).hexdigest(), "parts_sha256": identity,
        "checks": readings, "verified": verified, "adjusted": bool(before.notes or after.notes),
        "edited": after.sizes == sizes and after.stl != before.stl,
        "same_parts": [p["name"] for p in preview.parts] == [p.name for p in after.parts],
    }


def benchmark(code: str, change: Any, requested: Any, runs: int) -> dict[str, Any]:
    checks = requirements.validate(requested)
    code = submitted(code)
    schema = validate_source(code)
    defaults = params_for(schema, None)
    if not isinstance(change, dict) or runs < 1:
        raise ValueError("Give changed sizes and a positive run count.")
    sizes = params_for(schema, {**defaults, **change})
    if sizes == defaults:
        raise ValueError("Change at least one slider.")
    versions = {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine()}
    for name in ("build123d", "nanocct", "cadquery-ocp-novtk", "numpy"):
        with suppress(PackageNotFoundError):
            versions[name] = version(name)
    samples: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "ok": False, "program_sha256": hashlib.sha256(code.encode()).hexdigest(), "sizes": sizes,
        "runs": runs, "samples": samples, "versions": versions,
    }
    for _ in range(runs):
        try:
            row = _trial(code, sizes, checks)
        except (OSError, ValueError) as error:
            return {**report, "error": error.code if isinstance(error, MakerError) else "trial_incomplete"}
        samples.append(row)
        if not row["verified"] or row["adjusted"] or not row["edited"] or not row["same_parts"]:
            return {**report, "error": "edit_not_verified"}
        if any(row[key] != samples[0][key] for key in ("stl_sha256", "parts_sha256")):
            return {**report, "error": "different_final"}
    series = {name: sorted(row["ms"][name] for row in samples) for name in samples[0]["ms"]}
    report.update(
        ok=True, median_ms={k: round(statistics.median(v), 3) for k, v in series.items()},
        p95_ms={k: round(v[math.ceil(runs * 0.95) - 1], 3) for k, v in series.items()},
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("--sizes", required=True, help="JSON object of changes from defaults")
    parser.add_argument("--requirements", required=True, help="JSON list of checks on the edited final mesh")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        code = _program(args.program)
        report = benchmark(code, understood(args.sizes), understood(args.requirements), args.runs)
        if _program(args.program) != code:
            report = {"ok": False, "error": "changed_program"}
    except (ValueError, OSError) as error:
        report = {"ok": False, "error": error.code if isinstance(error, MakerError) else "invalid_input"}
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

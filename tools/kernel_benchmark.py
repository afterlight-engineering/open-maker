"""Run from the repository root with python -m tools.kernel_benchmark --runs 3.

Compare the same programs using each environment's Python. Each trial starts a new
Native. Cold includes worker startup. A first preview primes the slider worker.
Warm is the next preview, then final is a full draw of that edit (the engine opens
the next worker ahead of time). Measurements of the resulting meshes are untimed.
Peak MiB is the largest worker sample from either full draw, never a process total.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import time
from contextlib import closing, suppress
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import numpy as np

from open_maker.engine import Drawing, Rough
from open_maker.engine.closed import bodies
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native
from open_maker.parts.named import divided

# Two synthetic parts with known volumes and the crank from tests/test_in_use.py.
VASE = '''from build123d import *
PARAMS = {
    "height": {"kind": "length", "value": 80, "min": 50, "max": 120, "step": 1, "label": "Height"},
    "twist": {"kind": "angle", "value": 90, "min": 45, "max": 120, "step": 5, "label": "Twist"},
}
def build(p):
    h = p["height"]
    outer = Solid.extrude_linear_with_rotation(RegularPolygon(30, 8).face(), (0, 0, 0), (0, 0, h), p["twist"])
    return outer - Pos(0, 0, 2) * Cylinder(25, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
'''

BRACKET = '''from build123d import *
PARAMS = {
    "holes": {"kind": "count", "value": 4, "min": 2, "max": 6, "step": 1, "label": "Holes"},
    "radius": {"kind": "length", "value": 3, "min": 2, "max": 4, "step": 0.5, "label": "Radius"},
}
def build(p):
    bracket = Pos(0, 0, 2) * Box(84, 26, 4) + Pos(0, 11, 15) * Box(84, 4, 30)
    for i in range(p["holes"]):
        bracket -= Pos(12 * i - 6 * (p["holes"] - 1), -2, 2) * Cylinder(p["radius"], 8)
    return bracket
'''

CRANK = '''from build123d import *
PARAMS = {
    "crank": {"value": 90, "min": 0, "max": 360, "step": 1, "label": "Crank"},
    "wall": {"value": 3, "min": 2, "max": 5, "step": 1, "label": "Wall"},
}
def build(p):
    arm = Rot(0, 0, p["crank"]) * (Pos(8, 0, 0) * Box(24, 5, p["wall"]) + Pos(18, 0, 3) * Cylinder(2, 6))
    return {"Stand": {"shape": Pos(0, 0, -8) * Box(40, 40, 6)}, "Arm": {"shape": arm}}
'''

CASES = {"vase": (VASE, {"height": 100}), "bracket": (BRACKET, {"holes": 6}), "crank": (CRANK, {"crank": 0})}


def measure(name: str, shape: Drawing | Rough, edited: bool) -> dict[str, Any]:
    """Check the actual mesh against the requested dimensions, parts and material volumes."""
    if name == "vase":
        h = 100 if edited else 80
        expected = {"vase": ([60, 60, h], 2 * math.sqrt(2) * 30**2 * h - math.pi * 25**2 * (h - 2))}
    elif name == "bracket":
        holes = 6 if edited else 4
        # The volumes of the two brackets are within 2%. Check the through holes
        # independently by the Euler characteristic of the closed triangle mesh.
        vertices = {point for face in shape.triangles for point in face}
        if len(vertices) - len(shape.triangles) / 2 != 2 - 2 * holes:
            raise ValueError(f"Expected {holes} through holes in the bracket.")
        expected = {"bracket": ([84, 26, 30], 84 * 4 * (26 + 30 - 4) - holes * math.pi * 3**2 * 4)}
    else:
        expected = {"Stand": ([40, 40, 6], 9600), "Arm": ([24, 5, 7.5] if edited else [5, 24, 7.5], 360 + math.pi * 4 * 4.5)}

    parts = shape.parts if isinstance(shape, Drawing) else divided(shape.parts, shape.triangles)
    meshes = {part.name: part.triangles for part in parts} if parts else {name: shape.triangles}
    if meshes.keys() != expected.keys():
        raise ValueError(f"Unexpected parts in {name}: {list(meshes)}")
    result = {}
    for part, triangles in meshes.items():
        points = np.asarray(triangles).reshape(-1, 3)
        volumes = bodies(triangles)[1]
        low, high = points.min(axis=0), points.max(axis=0)
        dims, volume = expected[part]
        if len(volumes) != 1 or not np.allclose(high - low, dims, atol=0.15) or not math.isclose(volumes[0], volume, rel_tol=0.02):
            raise ValueError(f"{part} measured {high - low} mm and {volumes} mm³, expected {dims} mm and {volume:g} mm³")
        result[part] = {"min_mm": low.round(4).tolist(), "max_mm": high.round(4).tolist(), "volumes_mm3": volumes.round(4).tolist(), "triangles": len(triangles)}
    return result


def trial(name: str) -> dict[str, Any]:
    code, change = CASES[name]
    with closing(Native()) as engine:
        start = time.perf_counter()
        before = engine.draw(code)
        cold = time.perf_counter() - start
        if engine.rough(code, before.sizes) is None:
            raise ValueError("The first preview was cancelled.")
        start = time.perf_counter()
        preview = engine.rough(code, change)
        warm = time.perf_counter() - start
        if preview is None:
            raise ValueError("The edit preview was cancelled.")
        start = time.perf_counter()
        after = engine.draw(code, change)
        final = time.perf_counter() - start
    peak = max(before.peak_bytes, after.peak_bytes)
    return {
        "ms": {"cold": cold * 1000, "warm": warm * 1000, "final": final * 1000},
        "peak_mib": round(peak / 1024**2, 2) if peak else None,
        "before": measure(name, before, False), "preview": measure(name, preview, True), "after": measure(name, after, True),
        "notes": before.notes + after.notes,
    }


def benchmark(runs: int) -> dict[str, Any]:
    versions = {"python": platform.python_version(), "platform": platform.platform()}
    for package in ("build123d", "cadquery-ocp-novtk", "nanocct", "numpy"):
        with suppress(PackageNotFoundError):
            versions[package] = version(package)
    cases: dict[str, Any] = {}
    for name, (_, change) in CASES.items():
        samples, errors = [], []
        for _ in range(runs):
            try:
                samples.append(trial(name))
            except MakerError as exc:
                errors.append(exc.traceback or str(exc))
            except (ValueError, OSError) as exc:
                errors.append(str(exc))
        cases[name] = {"edit": change, "samples": samples, "errors": errors}
        if not errors:
            cases[name]["median_ms"] = {phase: round(statistics.median(sample["ms"][phase] for sample in samples), 2) for phase in ("cold", "warm", "final")}
            cases[name]["max_peak_mib"] = max((sample["peak_mib"] for sample in samples if sample["peak_mib"]), default=None)
    return {"versions": versions, "runs": runs, "cases": cases, "ok": not any(case["errors"] for case in cases.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    report = benchmark(args.runs)
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(0 if report["ok"] else 1)

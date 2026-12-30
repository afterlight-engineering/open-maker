"""Offline tool replay, no inference. Time and worker samples exclude drawing the seed."""

import json
import os
import time

import numpy as np
import pytest
from conftest import draws
from verified_cases import CASES, sections_for

from open_maker.engine.errors import MakerError
from open_maker.parts import named, rays
from open_maker.turn import Turn
from open_maker.verified.edit import capture, edit
from open_maker.verified.intent import Request


def oracle(store, design, case):
    version = store.version(design, design.shown)
    triangles = store.triangles(design, version)
    pieces = {p.name: p.triangles for p in named.of(version.parts, triangles)}
    if case.name == "assembly":
        return set(pieces) == {"Arm", "Foot"} and version.bent == {"Arm": 90} and np.ptp(np.asarray(pieces["Arm"])[:, :, 0]) == 36
    if case.name == "spiral-vase":
        return np.ptp(np.asarray(triangles)[:, :, 2]) == 60
    base = np.asarray(pieces.get("Base", triangles))
    if np.ptp(base[:, :, 0]) != case.target:
        return False

    def edges(y, z):
        inside = rays.through(base, rays.Lines(0, np.array([y]), np.array([z])))
        return np.column_stack((inside.begin, inside.end)).ravel().tolist()

    if case.name == "bracket":
        return edges(0.031, -0.46)[1:-1] == pytest.approx([-3, 3], abs=0.06)
    lid = np.asarray(pieces["Lid"])
    return (
        edges(-21.19, 11.2)[1:-1] == pytest.approx([-2, 8])
        and edges(0.027, 5.31)[2:-2] == pytest.approx([-19, -16.5, -13.5, -11, 11, 13.5, 16.5, 19], abs=0.06)
        and np.min(lid[:, :, 2]) == 18.5
        and np.max(lid[:, :, 2]) == 23
    )


@draws
@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
@pytest.mark.parametrize("fault", [False, True], ids=["correct", "wrong"])
def test_replay(case, fault, maker, engine, monkeypatch):
    store = maker.designs
    design = store.new(case.name)
    drawn = engine.draw(case.program)
    store.add(design, drawn, "Start", {"Arm": 90} if case.name == "assembly" else {})
    peaks = []
    draw = engine.draw

    def watch(*args, **kwargs):
        result = draw(*args, **kwargs)
        peaks.append(result.peak_bytes)
        return result

    monkeypatch.setattr(engine, "draw", watch)
    turn = Turn(engine, store, design, maker.plugins, case.prompt)
    sizes = case.wrong if fault else {case.slider: case.target}
    start = time.perf_counter()
    phase = os.getenv("VERIFIED_PHASE", "V0")
    reason = ""
    blocked = case.name in {"bracket", "enclosure"} and phase == "V1"
    fitting = phase in ("V3", "V4") and case.name in {"spiral-vase", "assembly"}
    if phase == "V0":
        reply = turn.use("resize", {"sizes": sizes})
        assert not reply.failed, reply.text
    else:
        checks = [{"metric": case.metric, "min": case.target, "max": case.target}]
        if case.part:
            checks[0]["part"] = case.part
            checks.append({"metric": "part_count", "min": 2, "max": 2})
        if phase == "V4":
            if case.name == "bracket":
                checks.append({"metric": "clear_diameter_z", "x": 0, "y": 0, "min": 5.94, "max": 6.01})
            if case.name == "enclosure":
                for x in (-15, 15):
                    checks.append({"metric": "clear_diameter_z", "part": "Base", "x": x, "y": 0, "min": 2.94, "max": 3.01})
        if phase in ("V2", "V3", "V4"):
            checks.extend(sections_for(case.name))
        try:
            request = Request(sizes, checks, unresolved=("feature sections",) if blocked else (), fit=fitting)
            edit(turn, capture(turn), request)
        except MakerError as exc:
            reason = exc.code
            expected = "section_fail" if case.name in {"bracket", "enclosure"} else "size_outside_limits"
            if phase == "V4" and case.name == "bracket":
                expected = "clear_diameter_z_outside_limits"
            assert reason == ("question" if blocked else expected) and (fault or blocked), str(exc)
    elapsed = time.perf_counter() - start
    accepted = design.shown == 2
    correct = accepted and bool(oracle(store, design, case))
    assert correct == ((not fault or fitting) and not blocked)
    assert len(peaks) == (0 if blocked else 1 + int(fitting and fault))
    assert accepted == (phase == "V0" or correct)
    assert len(design.versions) == 1 + int(accepted)
    record = {
        "version": phase,
        "reason": reason,
        "case": case.name,
        "fault": fault,
        "accepted": accepted,
        "verified": correct,
        "ms": round(elapsed * 1000, 2),
        "peaks": peaks,
        "retries": max(0, len(peaks) - 1),
        "provider_calls": 0,
    }
    if os.getenv("VERIFIED_REPORT"):
        with open(os.environ["VERIFIED_REPORT"], "a") as log:
            log.write(json.dumps(record) + "\n")

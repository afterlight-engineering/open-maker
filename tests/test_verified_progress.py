"""Identical local prompts and saved-mesh assertions across six successive implementations."""

import json
import os
import time

import numpy as np
import pytest
from conftest import draws
from test_verified_edit import wired
from verified_cases import ARM, VASE, program
from verified_language_cases import CASES, _section, oracle

from open_maker.verified.intent import previous

PLATE = program(
    {"width": (60, 40, 100), "depth": (40, 30, 90), "thickness": (5, 2, 10)},
    '    return Box(p["width"], p["depth"], p["thickness"])\n',
)
OFFSET = PLATE.replace('Box(p["width"],', 'Box(p["width"]+4,')
CURVE = PLATE.replace('p["thickness"]', '4+(p["width"]-50)**2/20')
CONTROL = {CASES[i].name: CASES[i] for i in (0, 2, 4, 8)}
# The phase is only used in assertions after the turn. Every release receives all prompts.
CASES_BY_ID = {
    **{name: (5, c.program, c.prompt) for name, c in CONTROL.items()},
    "clarify": (6, VASE, "Make the vase taller|60 mm"),
    "fraction": (6, VASE, "Could you make the vase 2 1/2 inches tall?"),
    "percent": (6, PLATE, "Increase the width by 20%"),
    "drill": (7, PLATE, "Drill a 6 mm hole at x 8 mm y 4 mm"),
    "slot": (7, PLATE, "Cut a 14 mm by 6 mm center slot"),
    "repair": (8, OFFSET, "Fit width to 70 mm"),
    "optimize": (8, CURVE, "Minimize volume at widths 44, 50, 56 mm"),
    "reuse": (9, PLATE, "Reuse width and depth from version 1"),
    "repeat": (9, PLATE, "Repeat the last verified change"),
    "preview": (10, PLATE, "Preview widen by 5 mm"),
    "preview-hole": (10, PLATE, "Preview drill a 6 mm center hole"),
    "negation": (0, VASE, "Please do not make the vase 60 mm tall"),
    "edge": (0, PLATE, "Drill a 6 mm hole at x 29 mm y 0 mm"),
    "budget": (0, CURVE, "Minimize volume at widths 41, 42, 43, 44, 45, 46 mm"),
    "missing": (0, PLATE, "Reuse width and depth from version 99"),
    "ambiguous": (0, ARM, "Extend the arm and shorten it a bit"),
}


@pytest.fixture(scope="module")
def starts(engine):
    return {s: engine.draw(s) for s in dict.fromkeys(v[1] for v in CASES_BY_ID.values())}


def correct(name, saved, triangles):
    if name in CONTROL:
        return oracle(CONTROL[name], saved, triangles)
    a = np.asarray(triangles)
    x, y, z = np.ptp(a, axis=(0, 1))
    if name in ("clarify", "fraction"):
        return np.isclose(z, 60 if name == "clarify" else 63.5)
    if name in ("drill", "slot"):
        cx, cy, half = (8, 4, 3) if name == "drill" else (0, 0, 7)
        return (
            np.allclose((x, y, z), (60, 40, 5))
            and _section(a, 0, cy + 0.031, 0.77, [-30, cx - half, cx + half, 30])
            and _section(a, 1, -0.63, cx + 0.017, [-20, cy - 3, cy + 3, 20])
            and _section(a, 2, cx + 0.05, cy - 0.08, [])
            and ("hole_diameter" if name == "drill" else "slot_width") in saved.schema
        )
    dims = {"percent": (72, 40, 5), "repair": (70, 40, 5), "optimize": (50, 40, 4), "reuse": (66, 42, 5), "repeat": (68, 40, 5)}
    return np.allclose((x, y, z), dims[name], atol=0.0001, rtol=0)


@wired
@draws
@pytest.mark.skipif("VCAD_PHASE" not in os.environ, reason="explicit comparison run only")
@pytest.mark.parametrize("name", CASES_BY_ID)
def test_progress(name, maker, engine, starts, monkeypatch):
    minimum, code, prompt = CASES_BY_ID[name]
    store = maker.designs
    design = store.new("Test")
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("Unexpected provider"))
    monkeypatch.setattr(maker, "_not_used_up", lambda: pytest.fail("Unexpected metering"))

    def say(text):
        events = list(maker.say({"message": "/verify " + text, "design": design.id, "shown": design.shown}))
        assert events[-1][0] == "over" and "trouble" not in dict(events)
        return events

    if name == "reuse":
        store.add(design, engine.draw(code, {"width": 66, "depth": 42}), "Earlier")
    store.add(design, starts[code], "Seed", {"Arm": 90} if code == ARM else {})
    if name == "repeat":
        say("Widen by 4 mm")
        assert design.shown == 2
    original = store.version(design, design.shown)
    pristine = original.stl
    peaks = []
    drawings = []
    draw = engine.draw

    def watch(*args, **kwargs):
        drawing = draw(*args, **kwargs)
        peaks.append(drawing.peak_bytes)
        drawings.append(drawing)
        return drawing

    monkeypatch.setattr(maker.engine, "draw", watch)
    t = time.perf_counter()
    for clause in prompt.split("|"):
        events = say(clause)
        if clause != prompt.split("|")[-1]:
            assert "questions" in dict(events) and design.shown == original.number
    ms = round((time.perf_counter() - t) * 1000, 2)
    now = store.version(design, design.shown)
    answer = store.talk(design)[-1]
    saved = now.number != original.number
    assert len(design.versions) == original.number + int(saved)
    assert store.version(design, original.number).stl == pristine
    assert not (design.folder / str(len(design.versions) + 1)).exists()
    passed = False
    if saved:
        evidence = previous(design, now)
        assert (
            minimum and not name.startswith("preview") and evidence and all(r["status"] == "pass" for r in evidence["measured"])
        )
        passed = bool(correct(name, now, store.triangles(design, now)))
        assert passed
        view = maker.post("/api/verified-review", {"design": design.id, "shown": now.number})
        assert view["state"] == "current" and len(view["checks"]) == len(evidence["measured"])
        if name == "optimize":
            assert [round(row["volume_mm3"]) for row in view["trials"]] == [10208, 8000, 12992]
        if name == "repair":
            assert view["corrected"] and view["sliders"][0]["saved"] == 66
    elif name.startswith("preview") and drawings:
        mesh = np.asarray(drawings[-1].triangles)
        passed = bool(
            "not saved" in answer["text"].lower()
            and (np.isclose(np.ptp(mesh[:, :, 0]), 65) if name == "preview" else _section(mesh, 0, 0.033, 0.73, [-30, -3, 3, 30]))
        )
    phase = int(os.environ["VCAD_PHASE"])
    row = {
        "phase": phase,
        "name": name,
        "prompt": prompt,
        "minimum": minimum,
        "passed": passed,
        "saved": saved,
        "asked": "questions" in dict(events),
        "answer": answer["text"],
        "ms": ms,
        "peaks": peaks,
        "provider_calls": 0,
    }
    if path := os.getenv("VCAD_REPORT"):
        with open(path, "a") as log:
            log.write(json.dumps(row) + "\n")
    assert passed == bool(minimum and phase >= minimum), row
    assert len(peaks) == ({"repair": 2, "optimize": 3}.get(name, 1) if passed else 0), row

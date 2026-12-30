"""Identical English requests through the real local message path, with synthetic CAD only."""

import inspect
import json
import os
import time

import pytest
from conftest import draws
from verified_language_cases import CASES, oracle

from open_maker.designs import Designs
from open_maker.verified.intent import previous


@pytest.fixture(scope="module")
def seeds(engine):
    # Each program gets one immutable final seed. No candidate or version is reused.
    return {program: engine.draw(program) for program in dict.fromkeys(c.program for c in CASES)}


@draws
@pytest.mark.skipif("intent" not in inspect.signature(Designs.add).parameters, reason="needs the verified writer")
@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_english(case, maker, engine, seeds, monkeypatch):
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("Unexpected provider selection"))
    monkeypatch.setattr(maker, "_not_used_up", lambda: pytest.fail("Unexpected metering"))
    store = maker.designs
    design = store.new("Untitled")
    before = store.add(design, seeds[case.program], "Original", dict(case.initial_bent))
    pristine = before.stl
    peaks = []

    def measured(*args, **kwargs):
        result = engine.draw(*args, **kwargs)
        peaks.append(result.peak_bytes)
        return result

    monkeypatch.setattr(maker.engine, "draw", measured)
    start = time.perf_counter()
    events = list(maker.say({"design": design.id, "shown": before.number, "message": "/verify " + case.prompt}))
    elapsed = (time.perf_counter() - start) * 1000
    kinds = [kind for kind, _ in events]
    answer = store.talk(design)[-1]
    published = len(design.versions) - 1
    assert kinds[-1] == "over" and "trouble" not in kinds and not maker.turns
    assert published in (0, 1) and kinds.count("version") == published
    assert store.version(design, 1).stl == pristine and store.version(design, 1) == before
    assert design.shown == 1 + published
    verified = False
    if published:
        saved = store.version(design, design.shown)
        evidence = previous(design, saved)
        verified = bool(oracle(case, saved, store.triangles(design, saved)))
        assert evidence and evidence["measured"] and all(r["status"] == "pass" for r in evidence["measured"])
    else:
        assert not (design.folder / "2").exists()
    run = os.environ.get("LANGUAGE_BASELINE") == "V4"
    row = {
        "version": "V4" if run else "V5",
        "name": case.name,
        "prompt": case.prompt,
        "supported": case.expected is not None,
        "published": published,
        "verified": verified,
        "asked": "questions" in kinds,
        "response": answer["text"] or answer["questions"][0]["question"],
        "ms": round(elapsed, 2),
        "peaks": peaks,
        "provider_calls": 0,
    }
    if path := os.environ.get("LANGUAGE_REPORT"):
        with open(path, "a") as stream:
            stream.write(json.dumps(row) + "\n")
    assert published == int(verified), row
    if run:
        assert not published and row["asked"] and not peaks, row
    elif case.expected is not None:
        assert verified and len(peaks) == 1, row
    else:
        assert not published and not peaks and (row["asked"] or answer["text"]), row

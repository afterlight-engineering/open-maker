"""Preview, final worker selection and lossless mesh transfer."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import draws

from open_maker.engine import live
from open_maker.engine.box import Boxes
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.stl import read_stl_bytes
from open_maker.server import _moving_json


def test_mesh_json_matches_the_standard_encoder() -> None:
    payload = {"ok": True, "data": {"mesh": {"vertices": [0.0, 0.000001, -1234.567890123, 1e15, 0.5, 5e-324], "indices": [1, 0, 1] * 5000, "parts": [{"name": "Tête 角", "triangles": 5000}]}}}
    for obj in (payload, {"ok": True, "data": {"mesh": None}}):
        assert json.loads(_moving_json(obj)) == obj


def test_preview_rounding_keeps_float64_ties_and_the_ascii_fallback(tmp_path: Path) -> None:
    stl = tmp_path / "test.stl"
    stl.write_bytes(binary_stl([((3.12345, -0.0, 6.7), (0.0, 1.98765, -7.76545), (1.2, 2.3, 2.4))]))
    old = read_stl_bytes(stl.read_bytes())[1]
    expected = [tuple(tuple(round(v, 4) + 0.0 for v in p) for p in t) for t in old]
    assert live._corners(stl) == expected
    stl.write_text("solid x\nfacet normal 0 0 1\nouter loop\nvertex 1 0 0\nvertex 0 1 0\nvertex 0 0 1\nendloop\nendfacet\nendsolid x\n")
    assert live._corners(stl) == [((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    stl.write_bytes(bytes(84))
    with pytest.raises(MakerError):
        live._corners(stl)


@draws
def test_only_an_unused_direct_worker_is_consumed_once() -> None:
    boxes = Boxes()
    try:
        boxes.prepare_direct(parts=True)
        spare = boxes._ahead
        assert spare and not spare.drew
        spare.load()
        boxes.prepare_direct(parts=False)
        with boxes.one(direct=True, prefer_loaded=True) as used:
            assert used is spare
            assert not used.drew
        assert not spare.root.exists()
        boxes.prepare_direct(parts=False)
        other = boxes._ahead
        assert other and other is not spare
        with boxes.take() as full:
            assert full is not other and not other.root.exists()
    finally:
        boxes.close()
    boxes.prepare_direct(parts=True)
    assert boxes._ahead is None


@draws
def test_preview_and_release_do_not_share_a_process_or_changed_values(engine: Native) -> None:
    code = """from build123d import *
PARAMS = {"w": {"value":10,"min":5,"max":20,"step":1,"label":"Width"}}
def build(p):
    return {"Base":Box(p['w'], 20, 5), "Top":Pos(0, 0, 20)*Box(4,4,4)}
"""
    expected = engine.draw(code, {"w": 15})
    assert engine.rough(code, {"w": 6})
    spare = engine._boxes._ahead
    assert spare and spare is not engine._live._box and not spare.drew
    spare.load()
    got = engine.draw(code, {"w": 15})
    assert not spare.root.exists()
    assert got.stl == expected.stl and got.parts == expected.parts
    assert engine.rough(code, {"w": 17})
    assert engine.draw(code, {"w": 15}).stl == expected.stl


@draws
def test_next_slider_size_replaces_only_the_unused_spare(engine: Native, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    from test_execution import SHORT

    boxes = engine._boxes
    boxes._open_ahead()
    unused = boxes._ahead
    assert unused and not unused.direct
    first = engine.draw(SHORT, {"n": 3})
    assert boxes._ahead is unused
    original = boxes._open_ahead
    ready = threading.Event()

    def observed(*, mesh: bool = False) -> None:
        original(mesh=mesh)
        ready.set()

    monkeypatch.setattr(boxes, "_open_ahead", observed)
    engine.next_size(first)
    assert ready.wait(10)
    spare = boxes._ahead
    assert spare and spare is not unused and spare.direct and not spare.drew
    assert not unused.root.exists()
    spare.load()
    assert not (spare.root / "request.json").exists()
    second = engine.draw(SHORT, {"n": 4})
    assert second.stl != first.stl and not spare.root.exists()
    assert engine.draw(SHORT, {"n": 3}).stl == first.stl
    boxes._open_ahead(mesh=True)
    with boxes.take() as full:
        assert not full.direct

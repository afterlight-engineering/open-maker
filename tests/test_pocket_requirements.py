"""Protect the empty space above a floor even if the outside and the floor stay the same."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from conftest import draws
from test_in_use import block

from open_maker.engine.native import Native
from open_maker.engine.requirements import evaluate
from open_maker.parts import rays
from open_maker.parts.named import Part
from open_maker.server import Maker
from open_maker.turn import Turn

DEPTH = {"metric": "pocket_depth_z", "x": 0, "y": 0, "min": 8, "max": 8}


def test_depth_stops_at_a_bridge_even_when_floor_and_height_still_pass() -> None:
    base = block((-5, -5, -6), (5, 5, -4)).tolist()
    rim = block((6, -5, -6), (7, 5, 4)).tolist()
    bridge = block((-2, -5, -1), (2, 5, 1)).tolist()
    checks = [DEPTH, {"metric": "floor_thickness_z", "x": 0, "y": 0, "min": 2, "max": 2},
              {"metric": "size_z", "min": 10, "max": 10}]
    before = evaluate(checks, base + rim, ())
    assert [row["measured"] for row in before] == [8, 2, 10]
    assert all(row["status"] == "pass" for row in before)
    depth, floor, height = evaluate(checks, base + rim + bridge, ())
    assert floor["status"] == height["status"] == "pass"
    assert depth["status"] == "fail" and depth["measured"] == 3
    assert "x=0" in depth["hint"] and "8 mm" in depth["hint"]


def test_named_pocket_uses_the_saved_pose_and_excludes_other_pieces() -> None:
    floor = block((2, 0, 7), (10, 8, 9)).tolist()
    rim = block((11, 0, 7), (12, 8, 17)).tolist()
    lid = block((-12, -12, 18), (12, 12, 19)).tolist()
    joint = {"label": "Swing", "round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 120, "at": 90}
    parts = (Part("Tray", floor + rim, bends=joint), Part("Lid", lid))
    point = {**DEPTH, "x": -3, "y": 6}
    checks = [point, *[{**point, "part": key} for key in ("Tray", "Lid", "Missing")]]
    whole, tray, cover, gone = evaluate(checks, floor + rim + lid, parts)
    assert whole["status"] == "not_checked" and whole["code"] == "part_required"
    assert tray["status"] == "pass" and tray["measured"] == pytest.approx(8)
    assert cover["status"] == "fail" and cover["measured"] == 0
    assert gone["status"] == "not_checked" and gone["code"] == "part_not_found"


def test_an_edge_a_missing_bottom_and_an_open_mesh_cannot_pass() -> None:
    floor = block((-5, -5, 0), (5, 5, 2)).tolist()
    bridge = block((-2, -5, 9), (2, 5, 10)).tolist()
    edge, missing, clear = evaluate([{**DEPTH, "x": x} for x in (2, 7, 4)], floor + bridge, ())
    assert edge["status"] == missing["status"] == "not_checked"
    assert clear["status"] == "pass"
    caps = [face for face in floor if len({v[2] for v in face}) == 1]
    assert evaluate([{**DEPTH, "x": 4}], caps + bridge, ())[0]["code"] == "open_mesh"
    assert evaluate([DEPTH], floor * 4000, ())[0]["code"] == "pocket_too_dense"


def recipe() -> tuple[str, dict]:
    doc = (Path(__file__).resolve().parents[1] / "docs" / "component-recipes.md").read_text(encoding="utf-8")
    tray = doc.split("## Recipe 3, revision 1")[1]
    return tray.split("```python\n")[1].split("```")[0], json.loads(tray.split("```json\n")[1].split("```")[0])


@draws
@pytest.mark.parametrize("floor", [2, 3, 4])
def test_fitted_tray_at_each_stop(engine: Native, floor: int) -> None:
    code, protection = recipe()
    result = engine.draw(code, {"floor": floor})
    assert [part.name for part in result.parts] == ["Tray", "Cover"] and not result.notes
    rows = evaluate(protection["requirements"], result.triangles, result.parts)
    assert all(row["status"] == "pass" for row in rows)
    assert [row["measured"] for row in rows] == pytest.approx([12, 12 - floor, 12 - floor, 9])
    tray, cover = (np.asarray(part.triangles) for part in result.parts)
    assert rays.overlap_mm3(tray, cover) == 0
    assert cover[:, :, 2].min() - floor == 5 - floor


@draws
def test_protected_pocket_refuses_a_bridge_before_saving(maker: Maker) -> None:
    code, protection = recipe()
    design = maker.designs.new("Fitted tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Keep the space for the cover")
    assert not turn.use("draw", {"program": code}).failed
    report = json.loads(turn.use("check", protection).text)
    assert report["protected"] == protection["requirements"]
    bridge = code.replace("return tray", "return tray + Pos(-10, 0, 8.5) * Box(18, 4, 1)")
    rejected = turn.use("draw", {"program": bridge})
    assert rejected.failed and "pocket_depth_z" in rejected.text and "x=-10" in rejected.text
    assert design.shown == 1 and len(design.versions) == 1 and not (design.folder / "2").exists()
    assert not turn.use("resize", {"sizes": {"floor": 4}}).failed
    assert maker.designs.version(design, 2).sizes["floor"] == 4

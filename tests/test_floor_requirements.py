"""A measured floor belongs to a location and a part in the saved pose."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from conftest import draws
from test_in_use import block

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.requirements import evaluate, validate
from open_maker.parts.named import Part
from open_maker.server import Maker
from open_maker.turn import Turn

FLOOR = {"metric": "floor_thickness_z", "x": 0, "y": 0, "min": 3, "max": 3}


@pytest.mark.parametrize("change", [{"x": True}, {"y": math.nan}, {"x": -1e8}, {"min": 0}, {"min": None}])
def test_floor_needs_a_world_point_and_positive_minimum(change) -> None:
    with pytest.raises(MakerError):
        validate([{**FLOOR, **change}])
    for key in ("x", "y", "min"):
        with pytest.raises(MakerError):
            validate([{k: v for k, v in FLOOR.items() if k != key}])


def test_floor_starts_at_the_bottom_and_stops_at_the_first_exit() -> None:
    floor = block((-4, -6, -8), (4, 6, -5)).tolist()
    shelf = block((-10, -10, 0), (10, 10, 3)).tolist()
    middle, edge, below_shelf, outside = evaluate([{**FLOOR, "x": x} for x in (0, 4, 5, 20)], floor + shelf, ())
    assert middle["status"] == "pass" and middle["measured"] == 3
    for row in (edge, below_shelf, outside):
        assert row["status"] == "not_checked" and row["measured"] is None and row["hint"]
    # Missing the lower face must not let the intact upper exit act as an entry.
    open_floor = [t for t in floor if any(v[2] != -8 for v in t)]
    assert evaluate([FLOOR], open_floor, ())[0]["status"] == "not_checked"


def test_floor_uses_the_named_parts_saved_pose_and_never_picks_a_lid() -> None:
    floor = block((2, 0, 7), (10, 8, 10)).tolist()
    lid = block((-12, -12, 12), (12, 12, 13)).tolist()
    joint = {"label": "Swing", "round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 120, "at": 90}
    parts = (Part("Box", floor, bends=joint), Part("Lid", lid))
    point = {**FLOOR, "x": -3, "y": 6}
    checks = [point, {**point, "part": "Box"}, {**point, "part": "Lid"}, {**point, "part": "Gone"}]
    whole, box, cover, gone = evaluate(checks, floor + lid, parts)
    assert whole["status"] == "not_checked" and whole["code"] == "part_required"
    assert box["status"] == "pass" and box["measured"] == pytest.approx(3)
    assert cover["status"] == "fail" and cover["measured"] == pytest.approx(1) and "x=-3" in cover["hint"]
    assert gone["status"] == "not_checked" and gone["code"] == "part_not_found"


def test_dense_floor_check_fails_closed_without_affecting_all_other_checks() -> None:
    faces = block((-2, -2, 0), (2, 2, 3)).tolist() * 4000
    thickness, height = evaluate([FLOOR, {"metric": "size_z", "min": 3}], faces, ())
    assert thickness["status"] == "not_checked" and thickness["code"] == "floor_too_dense"
    assert height["status"] == "pass"


def test_facing_caps_of_an_open_saved_mesh_cannot_establish_a_floor() -> None:
    box = block((-5, -5, 0), (5, 5, 3)).tolist()
    caps = [t for t in box if len({v[2] for v in t}) == 1]
    assert len(caps) == 4
    result, size = evaluate([FLOOR, {"metric": "size_z", "min": 3}], caps, ())
    assert result["status"] == "not_checked" and result["measured"] is None
    assert result["code"] == "open_mesh" and size["status"] == "pass"
    parts = (Part("Plate", box), Part("Open", caps))
    good, bad = evaluate([{**FLOOR, "part": p.name} for p in parts], box + caps, parts)
    assert good["status"] == "pass" and bad["status"] == "not_checked"


def test_reopened_open_mesh_can_be_inspected_but_cannot_protect_a_floor(maker: Maker) -> None:
    box = block((-5, -5, 0), (5, 5, 3)).tolist()
    caps = [t for t in box if len({v[2] for v in t}) == 1]
    design = maker.designs.new("Open")
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, caps, binary_stl(caps), ()), "Imported")
    maker.designs._meshes.clear()  # Read the STL back from disk.
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Check the floor")
    report = json.loads(turn.use("check", {"requirements": [FLOOR], "protect": True}).text)
    assert not report["requirements_met"] and not report["protected"]
    assert report["requirements"][0]["code"] == "open_mesh"
    assert design.shown == 1 and len(design.versions) == 1


def tray() -> str:
    doc = (Path(__file__).resolve().parents[1] / "docs" / "component-recipes.md").read_text(encoding="utf-8")
    return doc.split("```python\n")[2].split("```")[0]


@draws
@pytest.mark.parametrize("thickness", [2, 2.5, 3, 3.5, 4])
def test_stepped_floor_recipe_at_every_slider_stop(engine: Native, thickness: float) -> None:
    result = engine.draw(tray(), {"floor": thickness})
    checks = [{**FLOOR, "x": x, "min": expected, "max": expected} for x, expected in [(-7, thickness), (7, thickness + 1.25)]]
    checks.append({**FLOOR, "x": -15, "min": 12, "max": 12})
    rows = evaluate(checks, result.triangles, result.parts)
    assert [r["measured"] for r in rows] == pytest.approx([thickness, thickness + 1.25, 12])
    assert all(r["status"] == "pass" for r in rows)
    assert evaluate([FLOOR], result.triangles, result.parts)[0]["status"] == "not_checked"


@draws
def test_protected_floor_refuses_thinning_and_filling_before_save(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Keep the floor")
    assert not turn.use("draw", {"program": tray()}).failed
    point = {**FLOOR, "x": -7}
    report = json.loads(turn.use("check", {"requirements": [point], "protect": True}).text)
    assert report["protected"] == [point]
    for thickness in (2, 4):
        result = turn.use("resize", {"sizes": {"floor": thickness}})
        assert result.failed and "floor_thickness_z" in result.text and "x=-7" in result.text
        assert design.shown == 1 and len(design.versions) == 1 and not (design.folder / "2").exists()

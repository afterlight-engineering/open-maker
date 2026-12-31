"""The same saved mesh feeds the existing print checks and optional dimension checks."""

from __future__ import annotations

import json

import pytest
from conftest import TRAY, draws
from test_designs import box_of
from test_parts import kept_in
from test_printers import a_block

from open_maker.parts.named import Part
from open_maker.server import Maker
from open_maker.turn import TOOLS, Turn


def test_requirements_are_optional_and_never_turn_an_unknown_into_a_pass(maker: Maker) -> None:
    design = a_block(maker, 20, 30, 4)
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Check the width")
    old = json.loads(turn.use("check", {}).text)
    assert isinstance(old, list) and old
    wanted = [{"metric": "size_x", "max": 19}, {"metric": "size_y", "min": 30}, {"metric": "size_z", "part": "Lid", "max": 5}]
    report = json.loads(turn.use("check", {"requirements": wanted}).text)
    assert report["version"] == 1 and report["print_checks"] == old
    assert not report["requirements_met"]
    assert [r["status"] for r in report["requirements"]] == ["fail", "pass", "not_checked"]
    assert report["requirements"][0]["measured"] == 20
    assert turn.failures == 0 and design.shown == 1
    assert "nothing found" not in turn.lines[-1]["says"]
    assert not json.loads(turn.use("check", {"requirements": wanted[2:]}).text)["requirements_met"]
    assert json.loads(turn.use("check", {}).text) == old


def test_check_advertises_and_validates_the_same_input_before_measuring(maker: Maker) -> None:
    schema = next(tool for tool in TOOLS if tool["name"] == "check")["input_schema"]
    assert schema["properties"]["requirements"]["maxItems"] == 12
    turn = Turn(maker.engine, maker.designs, a_block(maker, 5, 6, 7), maker.plugins, "Test")
    for invalid in (None, [], [{"metric": "size_x", "max": True}]):
        assert turn.use("check", {"requirements": invalid}).failed
    assert turn.failures == 0


def test_check_of_named_part_uses_its_shown_pose(maker: Maker) -> None:
    joint = {"round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 90, "at": 90, "label": "Swing"}
    arm = Part("Arm", box_of((0, 0, 1), (20, 4, 2)), bends=joint)
    stand = Part("Stand", box_of((-5, -5, -2), (10, 10, 2)))
    turn = Turn(maker.engine, maker.designs, kept_in(maker, (arm, stand)), maker.plugins, "Check")
    wanted = [{"metric": "part_count", "min": 2}, {"metric": "size_x", "max": 4.01, "part": "Arm"}]
    report = json.loads(turn.use("check", {"requirements": wanted}).text)
    assert report["requirements_met"]
    assert report["requirements"][1]["measured"] == pytest.approx(4)


@draws
def test_changed_dimension_is_remeasured_on_the_new_final_mesh(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Make it fit")
    assert not turn.use("draw", {"program": TRAY, "change": "Tray"}).failed
    spec = {"requirements": [{"metric": "size_x", "max": 35}]}
    assert not json.loads(turn.use("check", spec).text)["requirements_met"]
    assert not turn.use("resize", {"sizes": {"width": 32}}).failed
    report = json.loads(turn.use("check", spec).text)
    assert report["version"] == 2 and report["requirements_met"]
    assert report["requirements"][0]["measured"] == 32


@draws
def test_protection_checks_geometry_before_publishing_an_ai_edit(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Keep the width within 45 mm")
    assert not turn.use("draw", {"program": TRAY}).failed
    spec = {"requirements": [{"metric": "size_x", "max": 45}], "protect": True}
    assert json.loads(turn.use("check", spec).text)["protected"] == spec["requirements"]
    assert json.loads(turn.use("check", spec).text)["protected"] == spec["requirements"]
    assert isinstance(json.loads(turn.use("check", {}).text), list)
    wrong = TRAY.replace('Box(p["width"]', 'Box(2 * p["width"]')
    failed = turn.use("draw", {"program": wrong, "title": "Wrong", "change": "Thickness"})
    assert failed.failed and "size_x" in failed.text and "80" in failed.text and "45" in failed.text
    assert design.shown == 1 and len(design.versions) == len(turn.made) == 1
    assert not (design.folder / "2").exists()
    assert turn.use("resize", {"sizes": {"width": 46}}).failed
    assert not turn.use("resize", {"sizes": {"width": 45}}).failed
    assert maker.designs.version(design, 2).sizes["width"] == 45
    another = Turn(maker.engine, maker.designs, design, maker.plugins, "Wider now")
    assert not another.use("resize", {"sizes": {"width": 50}}).failed


def test_turn_protection_requires_an_explicit_successful_check(maker: Maker) -> None:
    turn = Turn(maker.engine, maker.designs, a_block(maker, 20, 30, 4), maker.plugins, "Check")
    assert turn.use("check", {"protect": True}).failed
    assert turn.use("check", {"requirements": [{"metric": "size_x", "max": 20}], "protect": 1}).failed
    for wanted in ([{"metric": "size_z", "min": 20}], [{"metric": "size_x", "part": "Missing", "max": 80}]):
        result = json.loads(turn.use("check", {"requirements": wanted, "protect": True}).text)
        assert not result["requirements_met"] and result["protected"] == []


@draws
def test_protected_opening_rejects_a_moved_or_filled_hole_and_allows_a_thicker_plate(maker: Maker) -> None:
    code = """from build123d import *
PARAMS = {"span": {"value": 32, "min": 30, "max": 40, "step": 1, "label": "Span"}}
def build(p):
    return Box(p["span"], 18, 4) - Pos(-8, 1, 0) * Cylinder(2, 12)
"""
    design = maker.designs.new("Plate")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Keep the bolt path open")
    assert not turn.use("draw", {"program": code}).failed
    path = {"metric": "clear_diameter_z", "x": -8, "y": 1, "min": 3.95, "max": 4.01}
    result = json.loads(turn.use("check", {"requirements": [path], "protect": True}).text)
    assert result["protected"] == [path]
    for wrong in (code.replace("-8", "-7"), code.split(" - Pos")[0], code.replace("2, 12", "2, 2")):
        rejected = turn.use("draw", {"program": wrong})
        assert rejected.failed and "clear_diameter_z" in rejected.text and "-8" in rejected.text
        assert design.shown == 1 and len(design.versions) == 1
    assert not turn.use("draw", {"program": code.replace("18, 4", "18, 6")}).failed
    assert design.shown == 2

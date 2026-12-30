"""A plate template is the only allowed starting point for a new cut."""

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import TRAY
from test_designs import box_of
from verified_cases import BRACKET, program

from open_maker.designs import Version
from open_maker.edits import Edit
from open_maker.engine.program import params_for, validate_source
from open_maker.verified.features import plan
from open_maker.verified.sections import validate

PLATE = program(
    {"width": (60, 40, 100), "depth": (40, 30, 90), "thickness": (5, 2, 10)},
    '    return Box(p["width"], p["depth"], p["thickness"])\n',
)
MESH = box_of((-30, -20, -2.5), (30, 20, 2.5))


def version(code=PLATE):
    schema = validate_source(code)
    return Version(1, code, schema, params_for(schema, None), [], [], "", "", True, Path("."))


@pytest.mark.parametrize(
    "words,expected",
    [
        ("Drill a 6 mm center hole", {"hole_diameter": 6, "hole_x": 0, "hole_y": 0}),
        ("Drill a 6 mm hole at x 8 mm y 4 mm", {"hole_diameter": 6, "hole_x": 8, "hole_y": 4}),
        ("Please drill a 4mm hole at x=-7mm, y=2.5mm.", {"hole_diameter": 4, "hole_x": -7, "hole_y": 2.5}),
        ("Cut a 14 mm by 6 mm center slot", {"slot_length": 14, "slot_width": 6}),
    ],
)
def test_cut(words, expected):
    before = version()
    made = plan(words, before, MESH)
    assert made
    code, request = made
    schema = validate_source(code)
    assert before.code == PLATE and set(before.schema).isdisjoint(expected)
    assert all(schema[k] == spec for k, spec in before.schema.items())
    assert params_for(schema, None) == before.sizes | expected
    assert request.sizes == expected
    assert [r["metric"] for r in request.checks[:3]] == ["size_x", "size_y", "size_z"]
    edges = validate([r for r in request.checks if r["metric"] == "section"])
    assert len(edges) == 6
    paths = [r for r in request.checks if r["metric"] == "clear_diameter_z"]
    assert len(paths) == (3 if "slot_length" in expected else 1)
    assert (paths[0]["x"], paths[0]["y"]) == (expected.get("hole_x", 0), expected.get("hole_y", 0))
    assert all(r["mode"] == "create" for r in request.operations)


@pytest.mark.parametrize(
    "words",
    [
        "Drill a 6 mm hole",
        "Drill a 6 mm hole at x 4 mm",
        "Drill a 6 mm center hole and move it left",
        "Drill a 0 mm center hole",
        "Drill a 6 mm hole at x -27 mm y 4 mm",
        "Drill a 6 mm hole at x 8 mm y 17 mm",
        "Cut a 6 mm by 8 mm center slot",
        "Cut a 60 mm by 8 mm center slot",
        "Cut a 14 mm by 6 mm center slot; raise ValueError()",
    ],
)
def test_question(words):
    with pytest.raises(ValueError):
        plan(words, version(), MESH)


@pytest.mark.parametrize(
    "before",
    [
        version(BRACKET),
        version(PLATE.replace("return Box", "return Pos(1,0,0) * Box")),
        version(PLATE + "\nextra = 2"),
        replace(version(), edits=(Edit(1, "scale", {"percent": 150}),)),
        replace(version(), ours=False),
        replace(version(), parts=[{"name": "Plate"}]),
        replace(version(), sizes=version().sizes | {"width": 65}),
    ],
)
def test_unknown_plate(before):
    with pytest.raises(ValueError, match="plate"):
        plan("Drill a 6 mm center hole", before, MESH)


def test_preserves_existing_command_and_accepts_fixed_depth():
    assert plan("Widen by 5 mm", version(), MESH) is None
    assert plan("Drill a 5 mm centre hole", version(TRAY), box_of((-20, -10, -5), (20, 10, 5)))


def test_duplicated_plate_face():
    with pytest.raises(ValueError, match="plate"):
        plan("Drill a 6 mm center hole", version(), MESH[:-1] + [MESH[0]])

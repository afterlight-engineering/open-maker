"""One print may be several pieces. What counts is that nothing hangs in the air, and that a hinge can turn."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import draws
from test_designs import box_of

from open_maker import checks, pieces
from open_maker.engine.closed import is_closed
from open_maker.engine.native import Native

HINGES = Path(__file__).parent / "hinges"
HOW = 'from build123d import *\nPARAMS = {"a": {"value": 10, "min": 5, "max": 20, "step": 1, "label": "A"}}\n\ndef build(p):\n    a, low = p["a"], (Align.CENTER, Align.CENTER, Align.MIN)\n    return '


def row(triangles: list) -> dict[str, str]:
    return next(one for one in checks.look(triangles) if one["id"] == "pieces")


def test_pieces_beside_each_other_are_fine_and_one_in_the_air_is_not() -> None:
    feet = [*box_of((0, 0, 0), (10, 10, 5)), *box_of((30, 0, 0), (40, 10, 5))]
    assert (row(feet)["status"], row(feet)["says"]) == ("good", "2 pieces beside each other.")
    kite = row([*feet, *box_of((0, 0, 20), (10, 10, 25))])
    assert kite["status"] == "look" and "1 of them hangs in the air, around (5, 5, 22.5) mm" in kite["says"]
    assert row([*box_of((0, 0, 0), (10, 10, 5)), *box_of((0, 0, 5.4), (10, 10, 9))])["status"] == "good"  # it is printed onto the first


def test_a_shape_that_is_turned_inside_out_is_said_to_be_so() -> None:
    inside_out = row([face[::-1] for face in box_of((0, 0, 0), (10, 10, 5))])
    assert inside_out["status"] == "look" and "turned inside out" in inside_out["says"]


def test_a_crumb_that_was_left_over_is_noticed() -> None:
    cup = [*box_of((0, 0, 0), (40, 40, 30)), *[face[::-1] for face in box_of((2, 2, 2), (38, 38, 28))]]
    assert row(cup)["says"].startswith("1 piece:")
    assert "is tiny, around (10, 10, 3.5) mm" in row([*cup, *box_of((9, 9, 2.5), (11, 11, 4.5))])["says"]
    assert "is tiny" in row([*box_of((0, 0, 0), (10, 10, 5)), *box_of((20, 0, 0), (21, 1, 1))])["says"]


@pytest.mark.parametrize(("air", "status", "says"), [(0.45, "good", "0.45 mm of air"), (0.25, "look", "only 0.25 mm of air"), (0, "good", "touch, so these print as one"), (-1, "good", "print as one")])
def test_the_air_between_two_pieces_is_measured_where_it_is_narrowest(air: float, status: str, says: str) -> None:
    # Two blocks that are 5 mm apart, and a nose on one of them that comes near the other.
    nose = [*box_of((0, 0, 0), (10, 20, 10)), *box_of((15 - air, 8, 2), (30, 12, 6))]
    wall = box_of((15, 0, 0), (25, 20, 1.5))
    found = row([*box_of((0, 0, 0), (15 - air, 20, 10)), *box_of((15, 8, 2), (30, 12, 6)), *wall]) if air > 0 else row(nose[:12] + box_of((10 + air, 3, 1), (30, 12, 6)))
    assert found["status"] == status and says in found["says"]


def test_solids_that_stand_against_each_other_are_closed_and_a_torn_one_is_not() -> None:
    against = [*box_of((0, 0, 0), (10, 10, 10)), *box_of((0, 0, 10), (10, 10, 20))]
    assert not is_closed(against) and is_closed(against, side_by_side=True)
    assert not is_closed(against[:-1], side_by_side=True)


@draws
@pytest.mark.parametrize(
    "shape",
    ["[Box(a, a, a, align=low), Pos(30, 0, 0) * Box(a, a, a, align=low)]", "Compound([Box(a, a, a, align=low), Pos(0, 0, a) * Box(a, a, a, align=low)])", "Box(a, a, a, align=low) + Pos(a, a, 0) * Box(a, a, a, align=low)", '{"Feet": [Box(a, a, a, align=low), Pos(30, 0, 0) * Box(a, a, a, align=low)]}'],
    ids=["a list", "face to face", "edge to edge", "in one named part"],
)
def test_several_solids_are_no_reason_to_refuse_a_design(engine: Native, shape: str) -> None:
    drawn = engine.draw(HOW + shape)
    assert len(drawn.triangles) == 24 and {one["status"] for one in checks.look(drawn.triangles)} == {"good"}


@draws
@pytest.mark.parametrize(
    ("hinge", "status", "says"),
    [
        ("stuck", "look", "like the pin of a hinge. It is joined to the rest somewhere, so it can't move"),
        ("bridges-028", "look", "about 0.28 mm, like the pin of a hinge"),
        ("free-037", "good", "2 pieces, with 0.37 mm of air"),
        ("free-043", "good", "2 pieces, with 0.43 mm of air"),
        ("free-045", "good", "2 pieces, with 0.45 mm of air"),
    ],
)
def test_a_box_whose_lid_turns_on_a_hinge(engine: Native, hinge: str, status: str, says: str) -> None:
    """Four boxes that an AI drew for the same sentence, one of them twice. The first was stuck, and used to be called good."""

    drawn = engine.draw((HINGES / f"{hinge}.py").read_text(encoding="utf-8"))
    found = row(drawn.triangles)
    assert found["status"] == status and says in found["says"]
    assert pieces.look(drawn.triangles).count == (2 if hinge.startswith("free") else 1)

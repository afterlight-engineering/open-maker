"""Parts that go in at an angle, like a holder pegged into the curved side of a lamp: they come apart along their slant."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest
from test_designs import box_of

from open_maker.engine.errors import MakerError
from open_maker.parts import apart
from open_maker.parts.measure import measure
from open_maker.parts.named import Part, read
from open_maker.steps import order
from open_maker.steps.said import read as read_steps

SLANT = (round(math.cos(math.radians(20)), 6), round(math.sin(math.radians(20)), 6), 0.0)  # as a program's slant is kept


def slanted(*boxes: tuple[tuple[float, float, float], tuple[float, float, float]]) -> list[Any]:
    """Boxes drawn along the slant, across it and up, and turned so that they stand 20 degrees from x at the side of a block, at x = 30."""

    across = (-SLANT[1], SLANT[0], 0.0)
    turn = np.array([SLANT, across, (0.0, 0.0, 1.0)])
    return [tuple(tuple(float(at) for at in np.array(corner) @ turn + (30, 0, 0)) for corner in triangle) for low, high in boxes for triangle in box_of(low, high)]


@pytest.fixture(scope="module")
def pegged() -> tuple[Part, Part]:
    """A block with a slanted square hole in its side, and a holder whose peg sits in it with 0.3 mm of air on each side."""

    block = slanted(((-24, -12, -10), (0, 12, -4)), ((-24, -12, 4), (0, 12, 10)), ((-24, -12, -4), (0, -4, 4)), ((-24, 4, -4), (0, 12, 4)), ((-24, -4, -4), (-20, 4, 4)))
    holder = slanted(((-15, -3.7, -3.7), (8.5, 3.7, 3.7)), ((8, -15, -9), (18, 15, 9)))
    return Part("Block", block), Part("Holder", holder, opens={"along": list(SLANT), "by": 30.0})


def test_a_slanted_peg_comes_out_along_its_slant_and_is_held_along_x(pegged: tuple[Part, Part]) -> None:
    found = measure(pegged)
    how = found.how
    assert apart._ahead(how, found.corners, 1, 0, "right")[0] > 0  # straight out to the side it runs into the walls of its hole
    assert apart._ahead(how, found.corners, 1, 0, SLANT)[0] == 0
    assert apart.best_way(how, found.corners, 1, [0], SLANT) == (SLANT, 0.0)
    move = np.array(found.steps[1].move)
    assert np.linalg.norm(np.cross(move, SLANT)) < 1e-6 < move @ SLANT  # pulled apart along the slant, and away
    assert not any(found.steps[0].move)


def test_put_together_brings_it_in_along_its_slant(pegged: tuple[Part, Part]) -> None:
    found = measure(pegged)
    steps = order.worked_out(pegged, found)
    assert steps[1]["parts"] == ["Holder"] and steps[1]["from"] == {"along": list(SLANT), "by": 0.0}
    begins = np.array(order.placed(steps, pegged, found)[1]["from"])
    assert np.linalg.norm(np.cross(begins, SLANT)) < 1e-3 and begins @ SLANT > 5
    # Where it begins, it is clear of the block.
    low, high = (np.array(pegged[1].triangles).reshape(-1, 3) + begins).min(axis=0), (np.array(pegged[1].triangles).reshape(-1, 3) + begins).max(axis=0)
    block = np.array(pegged[0].triangles).reshape(-1, 3)
    assert ((low >= block.max(axis=0) - 0.01) | (high <= block.min(axis=0) + 0.01)).any()


def test_a_step_that_comes_straight_from_the_side_hears_that_the_slant_is_freer(pegged: tuple[Part, Part]) -> None:
    found = measure(pegged)
    steps = read_steps([{"do": "put", "parts": ["Block"], "says": "Stand it."}, {"do": "slide", "parts": ["Holder"], "from": {"right": 40}, "says": "Push it in."}], ["Block", "Holder"])
    says = order.ways(steps, pegged, found)
    assert says and "can't come from right" in says[0] and "along (0.939693, 0.34202, 0)" in says[0]
    said = read_steps([{"do": "put", "parts": ["Block"], "says": "Stand it."}, {"do": "slide", "parts": ["Holder"], "says": "Push it in."}], ["Block", "Holder"])
    assert not order.ways(said, pegged, found) and said[1]["from"] == {"along": list(SLANT), "by": 0.0}  # left out, it comes along its slant


def test_slanted_ways_are_read_with_care() -> None:
    def opens(said: Any) -> Any:
        return read([{"name": "Base", "triangles": 1}, {"name": "Holder", "triangles": 1, "opens": said}], 2)[1]["opens"]

    assert opens({"along": [3, 4, 0], "by": 40}) == {"along": [0.6, 0.8, 0.0], "by": 40.0}
    assert opens({"along": [0, 0, 2], "by": 40}) == {"to": "up", "by": 40.0}  # no slant at all is the word for it
    assert opens(opens({"along": [3, 4, 0], "by": 40})) == {"along": [0.6, 0.8, 0.0], "by": 40.0}  # as it is kept
    for wrong in ({"along": [0, 0, 0], "by": 40}, {"along": [1, float("nan"), 0], "by": 40}, {"along": [1, 0], "by": 40}, {"along": [1, 0, 0], "by": 0}, {"along": [1, 0, 0], "by": 2000}, {"along": "up", "by": 40}):
        with pytest.raises(MakerError, match="along"):
            opens(wrong)
    step = read_steps([{"do": "put", "parts": ["Base"], "says": "Stand it."}, {"do": "press", "parts": ["Holder"], "from": {"along": [3, 4, 0], "by": 25}, "says": "Press it in."}], ["Base", "Holder"])
    assert step[1]["from"] == {"along": [0.6, 0.8, 0.0], "by": 25.0}
    with pytest.raises(MakerError, match="slanted"):
        read_steps([{"do": "put", "parts": ["Base"], "says": "Stand it."}, {"do": "press", "parts": ["Holder"], "from": {"along": [0, 0, 0], "by": 25}, "says": "Press it in."}], ["Base", "Holder"])


def test_a_box_is_clear_along_a_slant_once_it_has_left_on_any_side() -> None:
    box, other = (np.zeros(3), np.array([10.0, 10, 10])), (np.array([5.0, 0, 0]), np.array([15.0, 10, 10]))
    assert apart.until_clear(box, other, np.zeros(3), np.array([1.0, 0, 0])) == 15  # straight along x, as always
    assert apart.until_clear(box, other, np.zeros(3), np.array([0.0, 0, 1])) == 10
    assert apart.until_clear(box, other, np.zeros(3), np.array([0.6, 0.8, 0])) == pytest.approx(12.5)  # out at the side after 10 / 0.8
    assert apart.until_clear(box, (np.array([20.0, 0, 0]), np.array([30.0, 10, 10])), np.zeros(3), np.array([0.0, 0, 1])) == 0  # it passes beside it

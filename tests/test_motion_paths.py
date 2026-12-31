"""Short collisions between old sample positions, including parts carried by a moving parent."""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_designs import box_of

from open_maker.parts import apart
from open_maker.parts.named import Part


@pytest.mark.parametrize("child", [True, False])
def test_a_short_obstruction_along_a_slide_is_found_between_samples(child: bool) -> None:
    moving = Part("Slide", box_of((0, 0, 0), (4, 4, 4)), opens={"to": "up", "by": 100})
    knob = Part("Knob", box_of((4, 0, 0), (8, 4, 4)), on="Slide")
    x = 4 if child else 0
    stop = Part("Stop", box_of((x, 0, 53), (x + 4, 4, 57)))
    parts = (moving, knob, stop)
    path, hit = apart.opening(parts, [np.asarray(p.triangles) for p in parts], 0)
    assert path == {"move": [0, 0, 100]}
    assert hit == "Stop"


def test_a_guide_touching_a_carried_part_is_allowed() -> None:
    parts = (Part("Slide", box_of((0, 0, 0), (4, 4, 4)), opens={"to": "up", "by": 100}),
             Part("Knob", box_of((4, 0, 0), (8, 4, 4)), on="Slide"),
             Part("Rail", box_of((8, 0, 0), (10, 4, 120))))
    assert apart.opening(parts, [np.asarray(p.triangles) for p in parts], 0)[1] is None


def test_a_slide_turns_with_its_support_before_testing_the_obstacle() -> None:
    pivot = {"round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 90, "at": 90}
    parts = (Part("Support", box_of((-4, 0, 0), (0, 4, 4)), bends=pivot),
             Part("Slide", box_of((0, 0, 0), (4, 4, 4)), opens={"to": "right", "by": 100}, on="Support"),
             Part("Stop", box_of((-4, 53, 0), (0, 57, 4))))
    path, hit = apart.opening(parts, [np.asarray(p.triangles) for p in parts], 1)
    assert path == {"move": [100, 0, 0]} and hit == "Stop"


@pytest.mark.parametrize(("angle", "at"), [(22.5, 0), (-67.5, 0), (14, 14)])
def test_a_grandchild_can_hit_an_obstacle_part_way_or_at_its_saved_angle(angle: float, at: float) -> None:
    x, y = 60 * math.cos(math.radians(angle)), 60 * math.sin(math.radians(angle))
    pivot = {"round": [[0, 0, 0], [0, 0, 1]], "from": -90, "to": 90, "at": at}
    parts = (Part("Joint", box_of((-2, -2, 0), (2, 2, 4)), bends=pivot),
             Part("Arm", box_of((0, -2, 4), (60, 2, 8)), on="Joint"),
             Part("Tip", box_of((58, -2, 8), (62, 2, 12)), on="Arm"),
             Part("Stop", box_of((x - 2, y - 2, 8), (x + 2, y + 2, 12))))
    assert apart.bending(parts, [np.asarray(p.triangles) for p in parts], 0) == ("Tip", "Stop", angle)

"""Small obstructions between saved, quarter and end poses."""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_designs import box_of

from open_maker.parts import apart
from open_maker.parts.named import Part

AXIS = [[0, 0, 0], [0, 0, 1]]


def stop(angle: float, radius: float = 100, z: float = 0, name: str = "Stop") -> Part:
    x, y = radius * math.cos(math.radians(angle)), radius * math.sin(math.radians(angle))
    return Part(name, box_of((x - 2, y - 2, z), (x + 2, y + 2, z + 4)))


def joint() -> Part:
    return Part("Joint", box_of((-2, -2, -4), (2, 2, 0)), bends={"round": AXIS, "from": -90, "to": 90, "at": 0})


@pytest.mark.parametrize("angle", [6.7, -79.3, 86.2])
def test_a_remote_stop_in_between_regular_samples(angle: float) -> None:
    parts = (joint(), Part("Tip", box_of((98, -2, 0), (102, 2, 4)), on="Joint"), stop(angle))
    corners = [np.asarray(p.triangles) for p in parts]
    hit = apart.bending(parts, corners, 0)
    assert hit and hit[:2] == ("Tip", "Stop")
    assert apart.in_the_same_place(apart.posed(parts, corners, {0: hit[2]}), corners, 1, 2)


@pytest.mark.parametrize(("angle", "radius", "z"), [(34, 100, 4), (34, 100, 4.25), (34, 110, 0), (120, 100, 0), (0, 100, 0)])
def test_a_touch_a_clearance_an_unreachable_stop_and_existing_overlap_are_allowed(angle: float, radius: float, z: float) -> None:
    parts = (joint(), Part("Tip", box_of((98, -2, 0), (102, 2, 4)), on="Joint"), stop(angle, radius, z))
    assert apart.bending(parts, [np.asarray(p.triangles) for p in parts], 0) is None


def test_the_hinge_axis_follows_its_support() -> None:
    support = Part("Support", box_of((-4, -4, -8), (4, 4, -4)),
                   bends={"round": [[0, 0, 0], [0, 1, 0]], "from": 0, "to": 90, "at": 90})
    tip = Part("Tip", box_of((98, -2, 0), (102, 2, 4)), on="Joint")
    obstacle = Part("Stop", apart.turned(np.asarray(stop(32).triangles), support.bends["round"], 90).tolist())
    parts = (support, Part("Joint", joint().triangles, bends=joint().bends, on="Support"), tip, obstacle)
    hit = apart.bending(parts, [np.asarray(p.triangles) for p in parts], 1)
    assert hit and hit[:2] == ("Tip", "Stop") and hit[2] == pytest.approx(32)


@pytest.mark.parametrize("angle", [12, -168])
def test_both_ends_of_a_bar_pivoting_at_its_centre(angle: float) -> None:
    bar = Part("Bar", box_of((-105, -2, 0), (105, 2, 4)), bends=joint().bends)
    parts = (bar, stop(angle))
    hit = apart.bending(parts, [np.asarray(p.triangles) for p in parts], 0)
    assert hit and hit[:2] == ("Bar", "Stop") and hit[2] == pytest.approx(12)


def test_a_lid_turning_beyond_a_half_turn_carries_a_knob() -> None:
    lid = Part("Lid", joint().triangles, opens={"round": AXIS, "turn": 250})
    knob = Part("Knob", box_of((98, -2, 0), (102, 2, 4)), on="Lid")
    # A frame below the lid makes the positive turn open away from it.
    frame = Part("Frame", box_of((-4, -302, -10), (4, -298, -6)))
    parts = (lid, knob, stop(214), frame)
    path, hit = apart.opening(parts, [np.asarray(p.triangles) for p in parts], 0)
    assert path["turn"] == 250 and hit == "Stop"


def test_unreachable_parts_do_not_exhaust_the_extra_checks() -> None:
    tip = Part("Tip", box_of((98, -2, 0), (102, 2, 4)), on="Joint")
    parts = (joint(), tip, *(stop(27, 150 + 5 * i, name=f"Far {i}") for i in range(101)), stop(34))
    hit = apart.bending(parts, [np.asarray(p.triangles) for p in parts], 0)
    assert hit and hit[:2] == ("Tip", "Stop")


def test_extra_mesh_checks_have_a_joint_wide_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    tip = Part("Tip", box_of((98, -2, 0), (102, 2, 4)), on="Joint")
    parts = (joint(), tip, *(stop(10 + i * 0.01, name=f"Near {i}") for i in range(101)))
    calls = 0

    def miss(_a: np.ndarray, _b: np.ndarray) -> float:
        nonlocal calls
        calls += 1
        return 0

    monkeypatch.setattr(apart.rays, "overlap_mm3", miss)
    assert apart.bending(parts, [np.asarray(p.triangles) for p in parts], 0) is None
    assert 0 < calls <= 32

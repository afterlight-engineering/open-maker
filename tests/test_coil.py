"""The accelerated coil follows a round wire normal to a right-handed helix."""

from __future__ import annotations

import math

import numpy as np
import pytest
from conftest import draws

from open_maker.box.run_design import _coil_grid
from open_maker.engine import reading
from open_maker.engine.closed import bodies, is_closed
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native

COIL = """
PARAMS = {
    "height": {"value": 180, "min": 120, "max": 240, "step": 10, "label": "Height"},
    "turns": {"kind": "count", "value": 16, "min": 1, "max": 32, "step": 1, "label": "Turns"}
}
def build(p):
    return maker_coil(height=p["height"], radius=36, wire_radius=3, turns=p["turns"])
"""


@draws
def test_coil_keeps_its_round_section_pitch_and_end_caps(engine: Native) -> None:
    rough = engine.rough(COIL, {"height": 120})
    assert rough and is_closed(rough.triangles)
    result = engine.draw(COIL, {"height": 240})
    assert not result.notes
    _, volumes = bodies(result.triangles)
    assert len(volumes) == 1
    rise = 240 - 6
    slope = rise / (16 * math.tau)
    assert volumes[0] == pytest.approx(math.pi * 3**2 * math.hypot(16 * math.tau * 36, rise), rel=0.01)
    corners = np.asarray(result.triangles)
    # The two flat ends meet the centre line at right angles.
    tangent = np.array([0, 36, slope]) / math.hypot(36, slope)
    caps = np.zeros(len(corners), dtype=bool)
    for z, sign in ((3, -1), (237, 1)):
        plane = np.abs((corners - [36, 0, z]) @ tangent).max(axis=1) < 0.0001
        a, b, c = corners[plane].transpose(1, 0, 2)
        area = (np.cross(b - a, c - a) @ tangent).sum() / 2
        assert area == pytest.approx(sign * math.pi * 3**2, rel=0.01)
        caps |= plane
    # Recover the nearest point on the specified centre line for each side triangle's centre.
    x, y, z = corners[~caps].mean(axis=1).T
    angle = np.arctan2(y, x)
    angle += math.tau * np.round(((z - 3) / slope - angle) / math.tau)
    for _ in range(3):
        along = 36 * (x * np.sin(angle) - y * np.cos(angle)) + slope * (3 + slope * angle - z)
        angle -= along / (36 * (x * np.cos(angle) + y * np.sin(angle)) + slope**2)
    distance = np.sqrt((x - 36 * np.cos(angle)) ** 2 + (y - 36 * np.sin(angle)) ** 2 + (z - 3 - slope * angle) ** 2)
    assert np.max(abs(distance - 3)) < 0.03


@draws
def test_overlapping_coil_is_rejected_before_drawing(engine: Native) -> None:
    with pytest.raises(MakerError) as failure:
        engine.draw(COIL, {"height": 120, "turns": 19})
    assert "pitch" in (failure.value.traceback or "").lower()


def test_coil_rejects_unresolvable_or_oversized_grids_before_allocation() -> None:
    with pytest.raises(ValueError, match="wire radius"):
        _coil_grid(12, 1, 0.01, 3)
    with pytest.raises(ValueError, match="wire radius"):
        _coil_grid(12, 1, 0.7, 3)
    with pytest.raises(ValueError, match="origin"):
        _coil_grid(20_000, 3, 1, 3)
    with pytest.raises(ValueError, match="25 MiB"):
        _coil_grid(2_000, 100, 2, 200)


@draws
def test_coil_step_is_a_solid_with_the_same_span(engine: Native) -> None:
    values = {"height": 120, "turns": 3}
    before = np.asarray(engine.draw(COIL, values).triangles).reshape(-1, 3)
    shape = reading.model(engine.step(COIL, values, "Spring"), "step")
    assert shape.triangles is not None and is_closed(shape.triangles)
    assert shape.size_mm == pytest.approx(np.ptp(before, axis=0), abs=0.1)

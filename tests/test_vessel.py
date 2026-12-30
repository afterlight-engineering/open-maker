"""A vessel is defined by its crest diameters and radial wall, independent of the export path."""

from __future__ import annotations

import math

import numpy as np
import pytest
from conftest import draws

from open_maker.engine import reading
from open_maker.engine.closed import bodies, is_closed
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native

VESSEL = """
PARAMS = {
    "twist": {"value": 95, "min": -180, "max": 180, "step": 5, "label": "Twist"},
    "ribs": {"kind": "count", "value": 10, "min": 2, "max": 32, "step": 1, "label": "Ribs"}
}
def build(p):
    return maker_vessel(height=150, base_diameter=84, body_diameter=106, rim_diameter=64,
                        flutes=p["ribs"], depth=3, twist=p["twist"], wall=2.8, base=3)
"""


def _crest(t):
    # Interpolate the three specified radii at heights 0, 1/2 and 1.
    return 42 * (1 - 2 * t) * (1 - t) + 53 * 4 * t * (1 - t) + 32 * t * (2 * t - 1)


def _check_vessel(triangles: np.ndarray, twist: float, ribs: int, *, step: bool = False) -> None:
    assert is_closed(triangles)
    _, volume = bodies(triangles)
    # The circular mean of r² is the square of the mean radius plus half the squared wave amplitude.
    # Three-point Gauss integration is exact for this degree-four polynomial.
    def capacity(start: float, inset: float) -> float:
        z, weight = np.polynomial.legendre.leggauss(3)
        t = (start + 150 + (150 - start) * z) / 300
        return math.pi * (150 - start) / 2 * np.dot(weight, (_crest(t) - inset - 1.5)**2 + 1.5**2 / 2)

    assert volume.tolist() == pytest.approx([capacity(0, 0) - capacity(3, 2.8)], rel=0.005)
    outer = triangles[np.ptp(triangles[:, :, 2], axis=1) > 1e-5]
    a, b, c = outer.transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    inside = np.einsum("ij,ij->i", normal[:, :2], outer.mean(axis=1)[:, :2]) < 0
    assert np.ptp(outer[inside, :, 2]) == pytest.approx(147)
    assert np.ptp(outer[~inside, :, 2]) == pytest.approx(150)
    angle = math.radians(twist)
    t = outer[:, :, 2] / 150
    u = np.unwrap(np.arctan2(outer[:, :, 1], outer[:, :, 0]) - angle * t, axis=1)

    def radius(level, phase):
        return _crest(level) + 1.5 * (np.cos(ribs * phase) - 1) - 2.8 * inside[:, None]

    assert np.max(np.abs(np.hypot(outer[:, :, 0], outer[:, :, 1]) - radius(t, u))) < 0.003
    if not step:  # STEP readback tessellates more coarsely for the viewer.
        level, phase = t.mean(axis=1, keepdims=True), u.mean(axis=1, keepdims=True)
        expected = radius(level, phase) * np.exp(1j * (phase + angle * level))
        actual = (outer[:, :, 0] + 1j * outer[:, :, 1]).mean(axis=1, keepdims=True)
        assert np.max(np.abs(actual - expected)) < 0.03


@draws
def test_vessel_preserves_the_base_hollow_wall_and_twisted_profile(engine: Native) -> None:
    rough = engine.rough(VESSEL, {"twist": 95, "ribs": 10})
    assert rough and is_closed(rough.triangles)
    drawing = engine.draw(VESSEL)
    assert not drawing.notes and len(drawing.triangles) > len(rough.triangles)
    _check_vessel(np.asarray(drawing.triangles), 95, 10)


@draws
def test_left_twist_and_odd_ribs_match_the_reopened_step(engine: Native) -> None:
    values = {"twist": -110, "ribs": 7}
    drawn = engine.draw(VESSEL, values)
    _check_vessel(np.asarray(drawn.triangles), -110, 7)
    step = reading.model(engine.step(VESSEL, values, "Twisted"), "step")
    assert step.triangles is not None
    _check_vessel(step.triangles.astype(float), -110, 7, step=True)


@draws
@pytest.mark.parametrize(("original", "changed", "reason"), [
    ("base=3", "base=150", "base"),
    ("wall=2.8", "wall=32", "inner radius"),
    ("depth=3", "depth=-1", "depth"),
    ("flutes=p[\"ribs\"]", "flutes=3.5", "whole"),
    # All three sampled radii leave a cavity. The quadratic dips below it between samples.
    ("base_diameter=84, body_diameter=106, rim_diameter=64", "base_diameter=32, body_diameter=28, rim_diameter=120", "inner radius"),
    ("flutes=p[\"ribs\"], depth=3", "flutes=32, depth=20", "too large"),
])
def test_bad_vessel_settings_fail_before_writing_geometry(engine: Native, original: str, changed: str, reason: str) -> None:
    with pytest.raises(MakerError) as exc:
        engine.draw(VESSEL.replace(original, changed))
    assert reason in (exc.value.traceback or "")

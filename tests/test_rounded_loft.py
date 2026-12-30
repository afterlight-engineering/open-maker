"""The optional mesh and STEP share the rounded profile."""
from __future__ import annotations

import numpy as np
import pytest
from conftest import draws

from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import size_mm
from open_maker.engine.native import Native
from open_maker.engine.program import direct_mesh

DIRECTIVE = "# Open Maker: rounded loft mesh\n"
LOFT = """from build123d import *
import math
PARAMS = {"size":{"value":70,"min":50,"max":90,"step":10,"label":"Size"}}
def build(p):
    tall = p["size"]
    def circle(z, r):
        points = [(r*math.cos(j*math.pi/32), r*math.sin(j*math.pi/32), z) for j in range(64)]
        return Wire([Edge.make_spline(points, periodic=True)])
    body = Solid.make_loft([circle(i*tall/18, 20) for i in range(19)])
    bore = Solid.make_loft([circle(2+i*tall/18, 18) for i in range(19)])
    part = body.cut(bore)
    top = [edge for edge in part.edges() if edge.bounding_box().min.Z > tall - 0.02]
    return part.fillet(0.4, top)
"""


def test_direct_loft_is_explicit() -> None:
    assert not direct_mesh(LOFT)
    assert direct_mesh(DIRECTIVE + LOFT)


@draws
def test_rounded_loft_retains_the_rim_and_reopens_as_step(engine: Native) -> None:
    code = DIRECTIVE + LOFT
    draw = engine.draw(code)
    assert size_mm(draw.triangles) == pytest.approx([40, 40, 70], abs=0.02)
    assert not any("STEP" in note for note in draw.notes)
    assert draw.stl == engine.draw(code).stl
    points = {(round(x, 3), round(z, 3)) for t in draw.triangles for x, y, z in t if abs(y) < 0.001 and x > 0}
    assert {(20, 69.6), (19.6, 70), (18.4, 70), (18, 69.6), (18, 2)} <= points
    assert engine.rough(code, {"size": 60})
    assert engine.step(code, {}, "Tube").startswith(b"ISO-10303-21;")


@draws
def test_rounded_loft_refuses_other_operations(engine: Native) -> None:
    for bad in ("body.fuse(bore)", "body.cut(bore).translate((1,0,0))"):
        with pytest.raises(MakerError):
            engine.draw(DIRECTIVE + LOFT.replace("body.cut(bore)", bad))


HALF_TURN = """from build123d import *
import math
PARAMS = {"rise":{"value":140,"min":130,"max":160,"step":10,"label":"Rise"}}
def build(p):
    h = p["rise"]
    def ring(z, r):
        pts = []
        for j in range(84):
            a = math.tau * j / 84
            radius = r + 2.4 * math.sin(7 * (a - math.pi * z / h))
            pts.append((radius * math.cos(a), radius * math.sin(a), z))
        return Wire([Edge.make_spline(pts, periodic=True)])
    shell = Solid.make_loft([ring(h*i/24, 21) for i in range(25)])
    hole = Solid.make_loft([ring(2+h*i/24, 18) for i in range(25)])
    tube = shell.cut(hole)
    top = [e for e in tube.edges() if e.bounding_box().min.Z > h - 0.01]
    return tube.fillet(0.4, top)
"""


@draws
@pytest.mark.parametrize("rough", [True, False])
def test_twisted_loft_avoids_endpoint_ripples(engine: Native, rough: bool) -> None:
    code = DIRECTIVE + HALF_TURN
    if rough:
        draw = engine.rough(code, {})
        assert draw is not None
    else:
        draw = engine.draw(code)
        assert sum("STEP" in note and "STL" in note for note in draw.notes) == 1
        assert not any("STEP" in note for note in engine.draw(LOFT).notes)
    # Check both walls between the first and last pairs of sections.
    # Exclude the cap centres and the rolling fillet at the mouth.
    x, y, z = np.asarray(draw.triangles).reshape(-1, 3).T
    radius = np.hypot(x, y)
    wall = (radius > 0) & (z < 139)
    profile = radius - 2.4 * np.sin(7 * (np.arctan2(y, x) - np.pi * z / 140))
    assert np.any(wall & (z > 136))
    assert np.max(np.minimum(abs(profile[wall] - 21), abs(profile[wall] - 18))) < 0.35


@draws
@pytest.mark.parametrize("percent", [100, 170])
def test_rounded_step_tracks_both_walls_at_the_lip(engine: Native, percent: int) -> None:
    from open_maker.edits import Edit
    from open_maker.engine import reading
    from open_maker.engine.closed import is_closed
    from open_maker.parts import rays

    code = DIRECTIVE + HALF_TURN
    edits = [Edit(1, "scale", {"percent": percent})] if percent != 100 else []
    scale = percent / 100
    mesh = np.asarray(engine.draw(code, edits=edits).triangles)
    step = reading.model(engine.step(code, {}, "Tube", edits), "step").triangles
    assert step is not None and is_closed(step)
    # Shoot through the outer and inner walls near the mouth and at mid-height.
    lines = rays.Lines(0, np.arange(-4.17, 4.83, 0.5), 140 - np.array([69.5, 2.41, 1.003, 0.103, 0.011]))
    expected = rays.through(mesh / scale, lines)
    actual = rays.through(step.astype(float) / scale, lines)
    assert len(actual.line) == 2 * len(lines.u) * len(lines.v)
    assert np.array_equal(actual.line, expected.line)
    assert actual.begin == pytest.approx(expected.begin, abs=0.15)
    assert actual.end == pytest.approx(expected.end, abs=0.15)

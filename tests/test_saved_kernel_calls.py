"""Drawing calls used before build123d added drill tips, sheet metal and new placements."""

from __future__ import annotations

import math
from importlib.metadata import version

import pytest
from conftest import TRAY, draws

from open_maker.engine.closed import bodies
from open_maker.engine.native import Native

PROGRAM = TRAY.split("    return")[0]


@draws
@pytest.mark.parametrize(("expression", "volume"), [
    ("Box(*Vector(3, 4, 5).to_tuple())", 60),
    ("Box(*Vertex(3, 4, 5).to_tuple())", 60),
    ("extrude(Face(Edge.make_circle(2).to_wire().to_wire()), 5)", 20 * math.pi),
    ("Box(3, 4, abs(Face.make_plane(plane=Plane.XZ).normal_at().Y))", 12),
    ("extrude(make_hull(edges=Rectangle(3, 4).edges()), 5)", 60),
    ("extrude(Face(Wire.make_convex_hull(edges=Rectangle(3, 4).edges())), 5)", 60),
])
def test_saved_geometry_helpers_still_build_the_same_solids(engine: Native, expression: str, volume: float) -> None:
    code = PROGRAM + f"    return {expression}\n"
    assert bodies(engine.draw(code).triangles)[1] == pytest.approx([volume], rel=0.005)


@draws
def test_location_keeps_two_tuples_with_rotations_in_degrees(engine: Native) -> None:
    code = PROGRAM + """    point, angles = Location((3, 4, 5), (10, 20, 30)).to_tuple()
    assert isinstance(point, tuple) and isinstance(angles, tuple)
    return Pos(*point) * Box(*angles)
"""
    points = [point for face in engine.draw(code).triangles for point in face]
    assert list(map(min, zip(*points, strict=True))) == pytest.approx([-2, -6, -10])
    assert list(map(max, zip(*points, strict=True))) == pytest.approx([8, 14, 20])


@draws
@pytest.mark.parametrize(("hole", "removed"), [
    ("Hole(2, 12, Mode.SUBTRACT)", 40),
    ("CounterBoreHole(2, 4, 2, 12, Mode.SUBTRACT)", 64),
    ("CounterSinkHole(2, 4, 12, 90, Mode.SUBTRACT)", 32 + 2 * (16 + 8 + 4) / 3),
])
def test_a_positional_mode_drills_the_original_hole(engine: Native, hole: str, removed: float) -> None:
    code = PROGRAM + f"""    with BuildPart() as plate:
        Box(p["width"], 20, p["high"], align=(Align.CENTER, Align.CENTER, Align.MAX))
        {hole}
    return plate.part
"""
    volumes = bodies(engine.draw(code).triangles)[1]
    assert volumes == pytest.approx([8000 - math.pi * removed], abs=0.25)


@draws
def test_a_named_workplane_still_places_the_path(engine: Native) -> None:
    code = PROGRAM + """    with BuildLine(workplane=Plane.XZ) as path:
        Line((0, 0), (0, p["high"]))
    return sweep(Circle(2), path.line)
"""
    assert bodies(engine.draw(code).triangles)[1] == pytest.approx([40 * math.pi], rel=0.005)


@draws
def test_a_private_arc_stays_out_of_the_path(engine: Native) -> None:
    code = PROGRAM + """    with BuildLine() as path:
        Line((0, 0), (p["high"], 0))
        JernArc((p["high"], 0), (1, 0), 5, 90, Mode.PRIVATE)
    return Box(sum(edge.length for edge in path.line.edges()), 1, 1)
"""
    assert bodies(engine.draw(code).triangles)[1] == pytest.approx([10])


@draws
def test_the_last_argument_to_thicken_can_still_be_the_mode(engine: Native) -> None:
    code = PROGRAM + """    return thicken(Rectangle(3, 4), p["high"], None, False, True, Mode.ADD)
"""
    assert bodies(engine.draw(code).triangles)[1] == pytest.approx([120])


@draws
@pytest.mark.skipif(version("build123d") in {"0.11.1", "0.13.0"}, reason="These arguments arrived with the new kernel.")
def test_new_rotation_placement_and_drill_angle_still_work(engine: Native) -> None:
    code = PROGRAM + """    with BuildLine(placement=Plane.XZ) as path:
        Line((0, 0), (0, p["high"]))
    return sweep(Circle(4, 360, 45), path.line) - Pos(0, 0, 10) * Hole(2, 4, 90)
"""
    # The drill cuts a 4 mm cylinder and a 2 mm cone.
    assert bodies(engine.draw(code).triangles)[1] == pytest.approx([math.pi * (160 - 16 - 8 / 3)], rel=0.005)

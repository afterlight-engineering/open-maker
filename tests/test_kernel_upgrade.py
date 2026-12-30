"""Existing programs, their saved settings and the geometry that a second CAD reader sees."""

from __future__ import annotations

import math

import pytest
from conftest import TRAY, draws
from test_size import at
from test_unsaved import ARM

from open_maker.edits import listed
from open_maker.engine import reading
from open_maker.engine.closed import bodies, is_closed
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native
from open_maker.server import Maker


@draws
@pytest.mark.parametrize(("expression", "centre"), [
    ('sweep(Circle(2), Line((0, 0, 0), (0, 0, p["high"])), False, False)', 0),
    ('Solid.sweep(Circle(2).face(), Line((0, 0, 0), (0, 0, p["high"])), None, True, False)', 0),
    ('Solid.sweep_multi([Circle(2).face(), (Pos(0, 0, p["high"]) * Circle(2)).face()], '
     'Line((0, 0, 0), (0, 0, p["high"])), True, False)', 0),
    ('extrude(Circle(2, 360, Align.MIN), p["high"])', 2),
])
def test_positional_arguments_in_older_programs_still_make_the_same_cylinder(engine: Native, expression: str, centre: int) -> None:
    """In build123d 0.11 the sweep flags could follow the path, and alignment was Circle's third argument."""

    code = TRAY.replace('Box(p["width"], 20, p["high"])', expression)
    drawn = engine.draw(code, {"high": 17})
    points = [point for face in drawn.triangles for point in face]
    assert list(map(min, zip(*points, strict=True))) == pytest.approx([centre - 2, centre - 2, 0], abs=0.02)
    assert list(map(max, zip(*points, strict=True))) == pytest.approx([centre + 2, centre + 2, 17], abs=0.02)
    assert bodies(drawn.triangles)[1] == pytest.approx([math.pi * 2**2 * 17], rel=0.005)


@draws
def test_step_round_trip_keeps_scaled_parts_in_their_drawn_positions(maker: Maker) -> None:
    """The joint pose belongs to the viewer. Both solids in the STEP should be where the program placed them."""

    design = maker.designs.new("Arm")
    drawn = maker.engine.draw(ARM, {"long": 65}, edits=listed(at(150)))
    maker.designs.add(design, drawn, "Longer arm", bent={"Arm": 60})
    version = maker.designs.version(design, 1)
    assert version.posed[1]["bends"]["at"] == 60
    assert version.posed[1]["bends"]["round"] == [[0, 45, 0], [0, 46.5, 0]]
    maker.step(design, version)
    brought = reading.model(version.folder / "part.step", "step")
    assert brought.size_mm == version.size_mm == [45, 75, 105]
    assert brought.low == pytest.approx([-22.5, -22.5, -7.5])
    assert brought.triangles is not None and is_closed(brought.triangles)
    assert sorted(bodies(brought.triangles)[1]) == pytest.approx([6500 * 1.5**3, 9000 * 1.5**3])


@draws
def test_the_preview_recovers_and_crosses_twelve_parts_without_stale_copies(engine: Native) -> None:
    pins = '''from build123d import *
PARAMS = {"pins": {"kind": "count", "value": 2, "min": 1, "max": 24, "step": 1, "label": "Pins"}}

def build(p):
    if p["pins"] == 3:
        return {}
    pin = Box(2, 2, 4)
    return {"Pin " + str(i): Pos(5 * i, 0, 0) * pin for i in range(p["pins"])}
'''
    first = engine.rough(pins, {"pins": 2})
    assert first is not None and len(first.parts) == 2
    with pytest.raises(MakerError) as refused:
        engine.rough(pins, {"pins": 3})
    assert refused.value.traceback and "at least one part" in refused.value.traceback
    for count in (12, 13, 24, 2):
        preview = engine.rough(pins, {"pins": count})
        assert preview is not None and [part["name"] for part in preview.parts] == [f"Pin {i}" for i in range(count)]
        assert len(bodies(preview.triangles)[1]) == count


@draws
def test_more_than_twelve_pieces_survive_save_and_step(maker: Maker) -> None:
    program = """from build123d import *
PARAMS = {"tiles": {"kind": "count", "value": 24, "min": 2, "max": 48, "step": 1, "label": "Tiles"}}

def build(p):
    tile = Box(4, 3, 2)
    return {"Tile " + str(i): Pos(6 * (i % 6), 5 * (i // 6), 0) * tile for i in range(p["tiles"])}
"""
    drawing = maker.engine.draw(program)
    assert [part.name for part in drawing.parts] == [f"Tile {i}" for i in range(24)]
    assert all(is_closed(part.triangles) for part in drawing.parts)
    design = maker.designs.new("Tiles")
    maker.designs.add(design, drawing, "Full set")
    version = maker.designs.version(design, 1)
    assert [part["name"] for part in version.parts] == [part.name for part in drawing.parts]
    assert version.stl == drawing.stl
    maker.step(design, version)
    brought = reading.model(version.folder / "part.step", "step")
    assert brought.size_mm == version.size_mm == [34, 18, 2]
    assert brought.triangles is not None and is_closed(brought.triangles)
    assert bodies(brought.triangles)[1] == pytest.approx([24.0] * 24)

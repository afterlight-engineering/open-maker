"""A STEP file can contain both solids and separate reference sheets."""

import re

import numpy as np
import pytest
from conftest import draws

from open_maker.box_reading import model
from open_maker.engine import reading
from open_maker.engine.closed import is_closed
from open_maker.engine.native import Native

MIXED = """from build123d import *
PARAMS = {"side":{"label":"Side","min":2,"max":20,"step":1,"value":10}}
def build(p):
    return Compound([Box(p["side"], 8, 6), Pos(20, 0, 0) * Rectangle(2, 4)])
"""


@draws
def test_reference_sheet_keeps_its_placement_outside_the_solid(engine: Native) -> None:
    data = engine.step(MIXED, {}, "Sheet")
    solid = reading.model(data, "step")
    assert solid.size_mm == [10, 8, 6] and solid.count == 12
    assert solid.triangles is not None and is_closed(solid.triangles)
    assert "sheet" in solid.says
    reference = reading.model(data, "step", include_surfaces=True)
    assert reference.size_mm == [26, 8, 6] and reference.count == 14
    assert reference.triangles is not None and not is_closed(reference.triangles)
    assert not reference.says

    # Represent the box as a shell too. A file of surfaces alone stays visible.
    sheets = data.replace(b"ADVANCED_BREP_SHAPE_REPRESENTATION", b"MANIFOLD_SURFACE_SHAPE_REPRESENTATION")
    sheets = re.sub(rb"MANIFOLD_SOLID_BREP\('',(#\d+)\)", rb"SHELL_BASED_SURFACE_MODEL('',(\1))", sheets)
    assert b"MANIFOLD_SOLID_BREP" not in sheets
    surface = reading.model(sheets, "step")
    assert not surface.says and surface.count == 14 and surface.size_mm == reference.size_mm


@pytest.mark.parametrize("reverse", [False, True])
def test_flat_face_splits_its_neighbour_without_changing_shape(reverse: bool) -> None:
    # The fourth point falls on the base edge only at the viewer's float32 precision.
    points = np.array([[0., 1., 0.], [2., 1., 0.], [0., 3., 0.], [1., 1. + 1e-10, 0.]])
    faces = np.array([[0, 1, 2], [1, 0, 3], [1, 1, 2]])
    if reverse:
        faces = faces[:, ::-1]
    result = model._step_faces(points, faces)
    assert len(result) == 2
    assert all(3 in triangle and 2 in triangle for triangle in result)
    a, b, c = points.astype(np.float32)[result].transpose(1, 0, 2)
    assert np.all(np.cross(b - a, c - a)[:, 2] == (-2 if reverse else 2))


def test_thin_triangle_with_area_is_not_changed() -> None:
    points = np.array([[0., 0., 0.], [2., 0., 0.], [0., 3., 0.], [1., 1e-10, 0.]])
    faces = np.array([[0, 1, 2], [1, 0, 3]])
    assert np.array_equal(model._step_faces(points, faces.copy()), faces)


def test_collapsed_face_is_reported_and_ambiguous_edges_never_filled() -> None:
    points = np.array([[0., 0., 0.], [2., 0., 0.], [0., 3., 0.], [1., 0., 0.], [0., 0., 3.]])
    with pytest.raises(model.Unreadable, match="collapsed"):
        model._step_faces(points, np.array([[0, 1, 3]]))
    # Two neighbours share the same oriented edge. Do not guess which one to split.
    faces = np.array([[0, 1, 2], [1, 0, 3], [0, 1, 4]])
    assert np.array_equal(model._step_faces(points, faces.copy()), faces)

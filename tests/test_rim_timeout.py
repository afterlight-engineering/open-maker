"""A returned loft can have its rim split. Intermediate edges must remain available by index."""

from __future__ import annotations

import pytest
from conftest import draws

from open_maker.box import run_design


@draws
@pytest.mark.parametrize("reject_surfaces", [False, True])
def test_closed_spline_rim_only_at_the_end_of_build(monkeypatch: pytest.MonkeyPatch, reject_surfaces: bool) -> None:
    import build123d as cad
    from nanocct.BRepAdaptor import BRepAdaptor_Surface
    from nanocct.BRepLProp import BRepLProp_SLProps

    def wall(r: float, h: float) -> cad.Solid:
        def ring(z: float) -> cad.Wire:
            points = [(r, 0, z), (0, r + 1, z), (-r, 0, z), (0, -r - 1, z)]
            return cad.Wire([cad.Edge.make_spline(points, periodic=True)])
        return cad.Solid.loft([ring(z) for z in (0, h / 2, h)])

    shell = wall(9, 10).cut(wall(6, 12))
    rim = [edge for edge in shell.edges() if edge.bounding_box().min.Z > 9.99]
    assert len(rim) == 2
    calls = []

    def fillet(shape, radius, edge_list):
        calls.append((shape, edge_list))
        return shape.fillet(radius, edge_list)

    rounded = run_design.Rounding()._as_far_as_it_fits(fillet, 1)

    def build(last: bool):
        if last:
            return rounded(shell, radius=0.35, edge_list=rim)
        result = rounded(shell, 0.35, rim)
        return result

    if reject_surfaces:
        monkeypatch.setattr(run_design, "_split_rim", lambda *_: None)
    original = build(False)
    assert calls[-1] == (shell, rim)
    result = build(True)
    assert len(calls[-1][1]) == 16
    mapped, edges = calls[-1]
    if reject_surfaces:
        assert len(mapped.faces()) == len(shell.faces())
    assert all(edge in mapped.edges() for edge in edges)
    expected = sorted(rim, key=lambda edge: edge.length) if reject_surfaces else rim
    for i, old in enumerate(expected):
        assert sum(edge.length for edge in edges[8 * i : 8 * (i + 1)]) == pytest.approx(old.length, abs=1e-7)
    assert result.is_valid
    assert result.volume == pytest.approx(original.volume, rel=0.001)
    assert len([edge for edge in shell.edges() if edge.bounding_box().min.Z > 9.99]) == 2
    # The tighter principal curvature at each fillet's midpoint measures the requested rolling radius.
    rims = [f for f in result.faces() if f.bounding_box().min.Z > 9 and f.geom_type != cad.GeomType.PLANE]
    # With intact support faces each lip is a single face after the fillet.
    assert len(rims) == (2 if reject_surfaces else 16)
    for face in rims:
        surface = BRepAdaptor_Surface(face.wrapped)
        u = (surface.FirstUParameter() + surface.LastUParameter()) / 2
        v = (surface.FirstVParameter() + surface.LastVParameter()) / 2
        local = BRepLProp_SLProps(surface, u, v, 2, 1e-8)
        assert local.IsCurvatureDefined()
        radius = 1 / max(abs(local.MinCurvature()), abs(local.MaxCurvature()))
        assert radius == pytest.approx(0.35, abs=0.001)


@draws
@pytest.mark.parametrize("duplicate", [True, False])
def test_duplicate_and_opposite_end_loops_are_not_a_rim(duplicate: bool) -> None:
    import build123d as cad

    def ring(z: float) -> cad.Wire:
        return cad.Wire([cad.Edge.make_spline([(7, 0, z), (0, 8, z), (-7, 0, z), (0, -8, z)], periodic=True)])

    solid = cad.Solid.loft([ring(z) for z in (0, 5, 10)])
    top, bottom = [edge for edge in solid.edges() if edge.is_closed]
    selected = [top, top if duplicate else bottom]

    def fillet(shape, radius, edge_list):
        return shape, edge_list

    rounded = run_design.Rounding()._as_far_as_it_fits(fillet, 1)

    def build():
        return rounded(solid, 0.35, selected)

    assert build() == (solid, selected)


def test_exact_radius_gets_one_alternate_split_before_partial_rounding(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = []

    def split(shape, loops, count):
        assert (shape, loops) == ("shell", ["outer", "inner"])
        return count, [[(label, i) for i in range(count)] for label in loops]

    def fillet(shape, radius, edge_list):
        seen.append((shape, radius, len(edge_list)))
        if shape == 8:
            raise ValueError("The fillet crosses a seam")
        return shape

    monkeypatch.setattr(run_design, "_split_rim", split)
    monkeypatch.setattr(run_design, "_within_export_tolerance", lambda *_: True)
    monkeypatch.setattr(run_design, "_rim_splits", lambda shape, loops, caller: run_design._divisions(shape, loops))
    state = run_design.Rounding()
    operation = state._as_far_as_it_fits(fillet, 1)
    assert operation("shell", 0.35, ["outer", "inner"]) == 10
    assert seen == [(8, 0.35, 16), (10, 0.35, 20)]
    assert state.left_sharp == 0 and state.split_rim
    state.begin()
    assert not state.split_rim
    state.until = 0
    assert operation("shell", 0.35, ["outer", "inner"]) == "shell"
    assert state.left_sharp == 2 and not state.split_rim
    assert len(seen) == 3


def test_reject_rounding_above_export_tolerance(monkeypatch: pytest.MonkeyPatch) -> None:
    def fillet(shape, radius, edge_list):
        return "loose"

    monkeypatch.setattr(run_design, "_rim_splits", lambda *_: iter([("valid", [["left"], ["right"]])]))
    monkeypatch.setattr(run_design, "_within_export_tolerance", lambda result, *_: result != "loose")
    state = run_design.Rounding()
    operation = state._as_far_as_it_fits(fillet, 1)
    assert operation("unsplit", 0.35, ["left", "right"]) == "unsplit"
    assert state.left_sharp == 2 and not state.split_rim


@draws
def test_small_fillet_is_bounded_by_input_before_splitting() -> None:
    import build123d as cad
    from nanocct.BRep import BRep_Builder

    before = cad.Solid.make_box(1, 1, 1)
    after = cad.Solid.make_box(1, 1, 1)
    BRep_Builder().UpdateVertex(after.vertices()[0].wrapped, 0.006)
    assert run_design._within_export_tolerance(after)
    assert not run_design._within_export_tolerance(after, before, 0.05)
    assert run_design._within_export_tolerance(after, before, 0.35)


def test_only_use_edge_points_when_all_face_divisions_are_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    visited = []

    def split(shape, loops, count):
        visited.append(count)
        return (shape, loops) if count == 12 else None

    def points(*args):
        pytest.fail("An intact face division was already available")

    monkeypatch.setattr(run_design, "_split_rim", split)
    monkeypatch.setattr(run_design, "_split_edges", points)
    assert list(run_design._divisions("shell", [])) == [("shell", [])]
    assert visited == [8, 10, 12, 6]

"""A split rim should not export the entire support curve for each trimmed edge."""

from __future__ import annotations

import pytest
from conftest import draws

from open_maker.box import run_design


@draws
def test_only_the_used_interval_is_exported_without_moving_the_edge() -> None:
    import build123d as cad
    from nanocct.BRep import BRep_Tool
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeEdge

    spline = cad.Edge.make_spline([(i, i % 3, 0) for i in range(50)])
    curve, first, last = BRep_Tool.Curve_s(spline.wrapped)
    a, b = first + (last - first) / 5, first + (last - first) * 0.4
    edge = cad.Edge(BRepBuilderAPI_MakeEdge(curve, a, b).Edge())
    before = curve.NbPoles()
    run_design._trim_step_curves(edge)
    shorter, low, high = BRep_Tool.Curve_s(edge.wrapped)
    assert shorter.NbPoles() < before == curve.NbPoles()
    assert (low, high) == pytest.approx((a, b))
    for fraction in range(21):
        u = a + (b - a) * (fraction / 20)
        assert shorter.Value(u).Distance(curve.Value(u)) < 1e-9

"""A partial STEP tessellation must never pass for a complete model."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from conftest import TRAY, draws

from open_maker.box import run_design
from open_maker.box_reading import model
from open_maker.engine import reading
from open_maker.engine.errors import MakerError
from open_maker.server import Maker


@draws
@pytest.mark.parametrize(("radius", "headroom", "expected"), [(40, True, [0.1, 0.05]), (60, True, [0.1]), (40, False, [0.1])])
def test_step_display_mesh_refines_small_shapes_with_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, radius: int, headroom: bool, expected: list[float],
) -> None:
    from nanocct import BRepMesh
    from nanocct.BRepPrimAPI import BRepPrimAPI_MakeSphere

    path = tmp_path / "sphere.step"
    sphere = BRepPrimAPI_MakeSphere(float(radius)).Shape()
    assert run_design._step([("Sphere", SimpleNamespace(wrapped=sphere))], str(path))
    mesh = BRepMesh.BRepMesh_IncrementalMesh
    calls = []

    def measure(shape, deviation, *args):
        calls.append(deviation)
        return mesh(shape, deviation, *args)

    monkeypatch.setattr(BRepMesh, "BRepMesh_IncrementalMesh", measure)
    if not headroom:
        monkeypatch.setattr(model, "MOST_TRIANGLES", 100)
    corners, _ = model.step(path)
    assert len(corners) > 100
    assert calls == expected


@draws
def test_step_uncertainty_reflects_the_least_precise_vertex(tmp_path: Path) -> None:
    from nanocct.BRepPrimAPI import BRepPrimAPI_MakeBox
    from nanocct.ShapeFix import ShapeFix_ShapeTolerance
    from nanocct.TopAbs import TopAbs_VERTEX
    from nanocct.TopExp import TopExp_Explorer

    shape = BRepPrimAPI_MakeBox(4., 5., 6.).Shape()
    tolerance = 0.00091268
    vertex = TopExp_Explorer(shape, TopAbs_VERTEX).Current()
    ShapeFix_ShapeTolerance().SetTolerance(vertex, tolerance, TopAbs_VERTEX)
    path = tmp_path / "vertex.step"
    assert run_design._step([("Box", SimpleNamespace(wrapped=shape))], str(path))
    values = re.findall(rb"UNCERTAINTY_MEASURE_WITH_UNIT\s*\(\s*LENGTH_MEASURE\s*\(([^)]+)", path.read_bytes())
    assert [float(v) for v in values] == pytest.approx([tolerance])


@draws
def test_missing_face_fails_even_with_five_other_faces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    try:
        from nanocct import BRep
        from nanocct.BRepPrimAPI import BRepPrimAPI_MakeBox
        from nanocct.STEPControl import STEPControl_AsIs, STEPControl_Writer
    except ModuleNotFoundError:
        from OCP import BRep
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    path = tmp_path / "box.step"
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(4., 5., 6.).Shape(), STEPControl_AsIs)
    writer.Write(str(path))
    assert len(model.step(path)[0]) == 12
    original = BRep.BRep_Tool.Triangulation_s
    indices = iter(range(6))

    def partial(*args: object) -> object:
        return None if next(indices) == 2 else original(*args)

    monkeypatch.setattr(BRep, "BRep_Tool", SimpleNamespace(Triangulation_s=partial))
    with pytest.raises(model.Unreadable):
        model.step(path)


@draws
def test_unreadable_export_does_not_enter_the_saved_version(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    design = maker.designs.new("Tray")
    version = maker.designs.add(design, maker.engine.draw(TRAY), "First")
    stl = version.stl
    with monkeypatch.context() as fault:
        fault.setattr(reading, "model", Mock(side_effect=reading.Unreadable("A face is missing.")))
        with pytest.raises(MakerError) as failure:
            maker.step(design, version)
    assert failure.value.code == "no_step" and "3MF" in str(failure.value)
    assert not (version.folder / "part.step").exists()
    assert maker.designs.version(design, 1).stl == stl
    data = maker.step(design, version)
    assert data.startswith(b"ISO-10303-21;") and (version.folder / "part.step").read_bytes() == data


@draws
def test_loft_step_refresh_keeps_the_original_file(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_rounded_loft import DIRECTIVE, LOFT

    design = maker.designs.new("Rounded tube")
    version = maker.designs.add(design, maker.engine.draw(DIRECTIVE + LOFT), "Tube")
    old = version.folder / "part.step"
    old.write_bytes(b"old approximation")
    write_step = Mock(return_value=b"new surface")
    monkeypatch.setattr(maker.engine, "step", write_step)
    assert maker.step(design, version) == b"new surface"
    assert maker.step(design, maker.designs.version(design, version.number)) == b"new surface"
    write_step.assert_called_once()
    assert old.read_bytes() == b"old approximation"

"""A partial STEP tessellation must never pass for a complete model."""

from __future__ import annotations

import re
from importlib import import_module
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
def test_step_uncertainty_reflects_the_least_precise_vertex(tmp_path: Path) -> None:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.ShapeFix import ShapeFix_ShapeTolerance
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer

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
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    path = tmp_path / "box.step"
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(4., 5., 6.).Shape(), STEPControl_AsIs)
    writer.Write(str(path))
    assert len(model.step(path)[0]) == 12
    # Patch the module imported by the reader. OCP can also expose a separate BRep alias.
    brep = import_module("OCP.BRep")
    original = brep.BRep_Tool.Triangulation_s
    indices = iter(range(6))

    def partial(*args: object) -> object:
        return None if next(indices) == 2 else original(*args)

    monkeypatch.setattr(brep, "BRep_Tool", SimpleNamespace(Triangulation_s=partial))
    with pytest.raises(model.Unreadable, match="STEP face"):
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

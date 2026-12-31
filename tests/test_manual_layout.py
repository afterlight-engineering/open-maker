"""Copies and plate moves must use the same positions in Prepare and the exported slice."""

import os
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pytest
from test_designs import box_of
from test_local_slicing import Local
from test_parts import Part, kept_in
from test_printers import A1, a_block
from test_slicing_plates import placed

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.printers.printer import Room
from open_maker.printing import plates
from open_maker.printing.registry import Registry
from open_maker.server import Maker
from open_maker.words import understood


def spot(name: str, plate: int, x: float, y: float) -> dict:
    return {"name": name, "plate": plate, "x": x, "y": y}


@pytest.fixture
def engine(maker: Maker) -> Local:
    local = Local()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: local})
    maker.post("/api/printer", {"name": A1})
    return local


def test_multiple_copies_and_plates_share_the_auto_pose_and_keep_request_order(maker: Maker, engine: Local) -> None:
    design = kept_in(maker, (Part("Floor", box_of((0, 0, 0), (40, 10, 3))),
                             Part("Lid", box_of((5, 0, 0), (8, 10, 25)), "left")))
    request = {"design": design.id, "number": 1, "brim": False,
               "layout": [spot("Lid", 2, 50, 80), spot("Floor", 1, 130, 140), spot("Lid", 1, 70, 40)]}
    plan = maker.post("/api/printing/plates", request)
    assert [row["parts"] for row in plan["plates"]] == [["Floor", "Lid"], ["Lid"]]
    poses = plan["arrangement"]["placements"]
    assert [(p["name"], p["plate"], p["center"][:2]) for p in poses] == [("Lid", 2, [50, 80]), ("Floor", 1, [130, 140]), ("Lid", 1, [70, 40])]
    assert poses[0]["axes"] == poses[2]["axes"]
    assert poses[0]["size"] == [25, 10, 3]
    batch = maker.post("/api/printing/slice", dict(request, all_plates=True))
    assert len(batch["files"]) == len(engine.runs) == 2
    for n, (source, *_) in enumerate(engine.runs, 1):
        for mesh, pose in zip(placed(source), [p for p in poses if p["plate"] == n], strict=True):
            np.testing.assert_allclose(np.ptp(mesh, axis=0), pose["size"])
            np.testing.assert_allclose((mesh.min(axis=0) + mesh.max(axis=0)) / 2, pose["center"])


def test_single_model_copies_change_the_sliced_file_without_changing_the_design(maker: Maker, engine: Local) -> None:
    design = a_block(maker, 20, 30, 4)
    request = {"design": design.id, "number": 1}
    auto = maker.post("/api/printing/plates", request)
    pose, = auto["arrangement"]["placements"]
    assert pose["name"] == design.title and pose["size"] == [20, 30, 4]
    pair = [spot(design.title, 1, 50, 80), spot(design.title, 1, 75, 80)]
    copies = maker.post("/api/printing/plates", dict(request, layout=pair))
    assert copies["plates"][0]["parts"] == [design.title, design.title]
    jobs = [maker.post("/api/printing/slice", dict(request, layout=layout))["job"]
            for layout in [pair, pair, [pair[0], spot(design.title, 1, 76, 80)]]]
    assert jobs[0] == jobs[1] != jobs[2] and len(engine.runs) == 2
    assert len(placed(engine.runs[0][0])) == 2
    assert maker.post("/api/printing/plates", request) == auto


def test_bad_layout_rejected_before_slicing_or_opening_an_external_plugin(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 20, 20, 5)
    request = {"design": design.id, "number": 1}
    a = spot(design.title, 1, 40, 40)
    for invalid in (None, {}, [], [a] * 65, [a, a], [dict(a, x=9)], [dict(a, plate=True)], [dict(a, plate=2)],
                    [dict(a, x=True)], [dict(a, name="Missing")], [dict(a, transform=[])], [dict(a, x=float("nan"))]):
        with pytest.raises(MakerError):
            maker.post("/api/printing/slice", dict(request, layout=invalid))
    with pytest.raises(MakerError, match="apart"):
        maker.post("/api/printing/slice", dict(request, brim=True, layout=[a, dict(a, y=72)]))
    monkeypatch.setattr(engine, "exclusions", lambda _: [(35, 30, 65, 80)])
    bounds = maker.post("/api/printing/plates", request)["arrangement"]
    assert bounds["exclusions"] == [(35, 30, 65, 80)]
    assert bounds["spacing"] == 5
    with pytest.raises(MakerError, match="excluded"):
        maker.post("/api/printing/plates", dict(request, layout=[a]))
    monkeypatch.setattr(maker.slicers, "open", lambda *_: pytest.fail("A plugin was opened"))
    with pytest.raises(MakerError, match="installed slicer"):
        maker.post("/api/printing/slice", dict(request, layout=[a], slicer="Another slicer"))
    assert not engine.runs


def test_layout_cannot_omit_a_part(maker: Maker, engine: Local) -> None:
    mesh = box_of((0, 0, 0), (20, 10, 4))
    design = kept_in(maker, (Part("Box", mesh), Part("Lid", mesh)))
    with pytest.raises(MakerError, match="every part"):
        maker.post("/api/printing/slice", {"design": design.id, "number": 1, "layout": [spot("Box", 1, 80, 56)]})
    assert not engine.runs


def test_copy_budget_limits_only_the_added_geometry(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 20, 20, 5)
    monkeypatch.setattr(plates, "MAX_COPY_TRIANGLES", 0)
    request = {"design": design.id, "number": 1}
    first = spot(design.title, 1, 40, 40)
    assert maker.post("/api/printing/plates", dict(request, layout=[first]))["plates"]
    with pytest.raises(MakerError, match="fewer copies"):
        maker.post("/api/printing/slice", dict(request, layout=[first, dict(first, plate=2)]))
    assert not engine.runs


def test_single_rotated_mesh_uses_the_actual_build_transform(maker: Maker) -> None:
    mesh = box_of((0, 0, 0), (78, 5, 8)) + box_of((80, 5, 0), (85, 12, 5))
    design = maker.designs.new("Side by side")
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    version = maker.designs.version(design, 1)
    layout = plates.plan(maker.designs, design, version, Room((70, 70, 20), "square"))
    pose, = layout.placements
    original = np.asarray(maker.designs.triangles(design, version)).reshape(-1, 3)
    rotation = np.asarray(pose["axes"]).reshape(3, 3)
    middle = (original.min(axis=0) + original.max(axis=0)) / 2
    shown = (original - middle) @ rotation.T + pose["center"] + [*pose["offset"], 0]
    actual, = placed(layout.model(None)[0])
    np.testing.assert_allclose(np.ptp(shown, axis=0), pose["size"], atol=0.0001)
    np.testing.assert_allclose(shown.min(axis=0), actual.min(axis=0), atol=0.0001)


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires both installed slicers")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_off_center_copies_keep_their_positions_in_the_actual_sliced_file(maker: Maker, slicer: str) -> None:
    maker.post("/api/printer", {"name": A1})
    design = a_block(maker, 20, 30, 4)
    try:
        request = {"design": design.id, "number": 1, "slicer": slicer, "brim": False,
                   "layout": [spot(design.title, 1, 62, 84), spot(design.title, 1, 146, 120), spot(design.title, 2, 82, 90)]}
        batch = maker.post("/api/printing/slice", dict(request, all_plates=True))
        first, second = batch["files"]
        with maker.slicing.download_batch(batch["batch"]) as (name, stream, length), ZipFile(stream) as combined:
            assert name.endswith(".gcode.3mf") and length > 0
            for number, row in enumerate(batch["files"], 1):
                with ZipFile(BytesIO(maker.slicing.read(row["job"]))) as single:
                    for suffix in ("gcode", "gcode.md5", "png", "json"):
                        assert combined.read(f"Metadata/plate_{number}.{suffix}") == single.read(f"Metadata/plate_1.{suffix}")
        for row, wanted in [(first, [[52, 69, 72, 99], [136, 105, 156, 135]]), (second, [[72, 75, 92, 105]])]:
            with ZipFile(BytesIO(maker.slicing.read(row["job"]))) as archive:
                plate = understood(archive.read("Metadata/plate_1.json"))
                np.testing.assert_allclose(sorted(part["bbox"] for part in plate["bbox_objects"]), wanted, atol=0.001)
    finally:
        maker.slicing.close()


def test_advice_checks_the_footprint_and_overhangs_of_every_plate_without_exposing_part_names(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printing import advice, slicers

    monkeypatch.setattr(maker.ais, "advice_identity", lambda: "test")
    monkeypatch.setattr(slicers, "Native", Local)
    monkeypatch.setattr(engine, "base", lambda *_: {}, raising=False)
    monkeypatch.setattr(advice, "suggest", lambda *args, **kwargs: kwargs["checks"])
    design = a_block(maker, 20, 30, 4)
    request = {"design": design.id, "number": 1, "plate": 2, "brim": False,
               "layout": [spot(design.title, 1, 62, 84), spot(design.title, 1, 146, 120), spot(design.title, 2, 82, 90)]}
    result = maker.post("/api/printing/advice", request)
    checks = result["checks"]
    assert checks["plates"] == result["plates"]
    assert design.title not in str(checks)
    assert [row["objects"] for row in checks["plates"]] == [2, 1]
    assert checks["plates"][0]["contact_mm2"] == 1200
    assert checks["plates"][1]["contact_mm2"] == 600
    assert checks["plates"][1]["steep_overhang_mm2"] == 0
    assert not engine.runs


def test_a_large_design_can_move_every_original_part_but_cannot_add_extra_copies(maker: Maker, engine: Local) -> None:
    parts = tuple(Part(f"Tile {i}", box_of((i * 6, 0, 0), (i * 6 + 4, 3, 2))) for i in range(101))
    design = kept_in(maker, parts)
    request = {"design": design.id, "number": 1, "brim": False}
    layout = [spot(part.name, 1, 20 + 15 * (i % 11), 20 + 15 * (i // 11)) for i, part in enumerate(parts)]
    plan = maker.post("/api/printing/plates", dict(request, layout=layout))
    assert plan["plates"][0]["parts"] == [p.name for p in parts]
    maker.post("/api/printing/slice", dict(request, layout=layout))
    assert len(placed(engine.runs[0][0])) == len(parts)
    with pytest.raises(MakerError, match="objects"):
        maker.post("/api/printing/plates", dict(request, layout=[*layout, spot("Tile 0", 1, 230, 230)]))

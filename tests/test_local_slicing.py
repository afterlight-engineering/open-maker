"""Exercise the slicing routes without looking for software or printers on the test machine."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np
import pytest
from conftest import Ask
from test_designs import box_of
from test_parts import Part, kept_in
from test_plugins import until
from test_printers import A1, MINI, SATURN, a_block
from test_slicers import Native
from test_slicing_plates import bridge, placed

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.stl import read_stl_bytes
from open_maker.printing import slicers
from open_maker.printing.registry import Registry
from open_maker.printing.slicers.settings import Presets
from open_maker.server import Maker


class Local:
    def __init__(self) -> None:
        self.runs = []
        self.release = threading.Event()
        self.release.set()
        self.revision_id = "abc"
        self.fail = False
        self.profile = {}

    def here(self) -> dict:
        return {"name": "Test", "version": "1", "capabilities": {"schema": 1, "options": ["wall_loops"]}}

    def configure(self, **options) -> None:
        self.profile = options

    def revision(self, model: str, material: str) -> str:
        return self.revision_id

    def nozzle(self, model: str) -> float:
        return 0.4

    def volume(self, model: str) -> list[float]:
        return [256, 256, 256]

    def exclusions(self, model: str) -> list:
        return []

    def filaments(self, model: str) -> list:
        return [{"name": "PLA Basic", "material": "PLA"}]

    def settings(self, printer: dict, material: str, use: str, *, process: dict) -> str:
        return json.dumps([printer, material, use, process])

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict:
        source, = files
        assert source.read_bytes().startswith(b"PK")
        self.runs.append((source.read_bytes(), settings, supports, brim))
        assert self.release.wait(8)
        if self.fail:
            raise MakerError(504, "slicer_timeout", "Stopped.")
        source.with_name("out.gcode").write_text("fixture")
        return {"file": "out.gcode", "layers": 6, "seconds": 240 if supports else 120, "grams": 3.6 if supports else 3.2,
                "warnings": [], "supports_seconds": 0, "version": "1", "profile": {"printer": A1, "filament": "PLA Basic", "nozzle": "0.4", "plate": "Textured PEI Plate"}}

    def close(self) -> None:
        self.release.set()


@pytest.fixture
def engine(maker: Maker) -> Local:
    local = Local()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: local})
    maker.post("/api/printer", {"name": A1})
    return local


def test_local_slice_is_tied_to_exact_inputs_and_retained_for_review(ask: Ask, maker: Maker, engine: Local) -> None:
    block = a_block(maker, 25, 15, 10)
    request = {"design": block.id, "number": 1, "material": "PLA", "colour": "#FF0000", "filament_profile": "PLA Basic", "process": {"wall_loops": 3}}
    status, result = ask("/api/printing/slice", request)
    assert status == 200, result
    first = result["data"]
    assert first["slicer"] == "OrcaSlicer" and first["layers"] == 6 and first["grams"] == 3.2
    assert first["profile"]["filament"] == "PLA Basic" and first["version"] == "1"
    assert "file" not in first and engine.profile["colour"] == "#FF0000"
    assert json.loads(engine.runs[0][1])[3] == {"wall_loops": 3}
    assert maker.slicing.file(first["job"]).read_bytes() == b"fixture"
    assert ask("/api/printing/slice", request)[1]["data"]["job"] == first["job"]
    assert len(engine.runs) == 1
    engine.revision_id = "def"
    assert ask("/api/printing/slice", request)[1]["data"]["job"] != first["job"]
    assert ask("/api/printing/slice", {**request, "process": {"wall_loops": 4}})[0] == 200
    assert len(engine.runs) == 3
    assert ask("/api/printing/start", {"job": first["job"]})[0] == 404


def test_no_request_can_override_saved_printer_or_launch_an_arbitrary_program(maker: Maker, engine: Local) -> None:
    request = {"design": a_block(maker, 10, 20, 10).id, "number": 1}
    for bad in ({"printer": MINI}, {"appimage": "/tmp/anything"}, {"plate": True}, {"slicer": "missing"},
                {"material": []}, {"colour": "bad"}, {"process": {"post_process": "run"}}, {"use": "custom"}, {"supports": 1}):
        with pytest.raises(MakerError):
            maker.post("/api/printing/slice", {**request, **bad})
    for selection in ({"name": SATURN}, {"none": True}):
        maker.post("/api/printer", selection)
        with pytest.raises(MakerError):
            maker.post("/api/printing/slice", request)
    assert not engine.runs


def test_background_slice_rejects_a_late_result_and_releases_the_worker(maker: Maker, engine: Local) -> None:
    engine.release.clear()
    request = {"design": a_block(maker, 20, 15, 10).id, "number": 1, "background": True}
    job = maker.post("/api/printing/slice", request)
    until(lambda: bool(engine.runs))
    assert maker.post("/api/printing/status", job)["state"] == "running"
    assert maker.post("/api/check", request)["rows"]
    maker.post("/api/printer", {"name": MINI})
    engine.release.set()
    until(lambda: not maker.slicing.jobs.busy)
    result = maker.post("/api/printing/status", job)
    assert result["state"] == "failed" and result["error"]["code"] == "printer_changed"


@pytest.mark.parametrize("change", ["mesh", "orientation"])
def test_background_slice_rejects_changed_geometry_at_the_same_version(maker: Maker, engine: Local, change: str) -> None:
    if change == "mesh":
        design = a_block(maker, 25, 20, 15)
    else:
        design = kept_in(maker, (Part("Block", box_of((0, 0, 0), (25, 20, 15))), Part("Lid", box_of((0, 0, 15), (25, 20, 18)))))
    engine.release.clear()
    ticket = maker.post("/api/printing/slice", {"design": design.id, "number": 1, "background": True})
    try:
        until(lambda: bool(engine.runs) or not maker.slicing.jobs.busy)
        assert engine.runs, maker.post("/api/printing/status", ticket)
        if change == "mesh":
            (design.folder / "1" / "part.stl").write_bytes(binary_stl(box_of((0, 0, 0), (300, 300, 300))))
        else:
            file = design.folder / "1" / "version.json"
            about = json.loads(file.read_text(encoding="utf-8"))
            about["parts"][0]["lies_on"] = "left"
            file.write_text(json.dumps(about), encoding="utf-8")
    finally:
        engine.release.set()
    until(lambda: not maker.slicing.jobs.busy)
    result = maker.post("/api/printing/status", ticket)
    assert result["state"] == "failed" and result["error"]["code"] == "design_changed"


def test_stl_plugin_gets_the_same_diagonal_fit_as_3mf(maker: Maker, engine: Local) -> None:
    request = {"design": a_block(maker, 300, 10, 10).id, "number": 1, "brim": False}
    maker.post("/api/printing/slice", request)
    expected, = placed(engine.runs[0][0])

    class Capture(Native):
        def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict:
            points = np.asarray(read_stl_bytes(files[0].read_bytes())[1]).reshape(-1, 3)
            assert points.min() >= 0 and points.max() <= 256
            np.testing.assert_allclose(points.min(axis=0), expected.min(axis=0), atol=0.001)
            np.testing.assert_allclose(points.max(axis=0), expected.max(axis=0), atol=0.001)
            return super().slice(files, settings, supports, brim)

    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": Capture})
    assert maker.post("/api/printing/slice", request)["layers"] == 2


@pytest.mark.parametrize("depth", [250, 20])
def test_automatic_brim_only_reserves_space_on_the_plate_that_needs_it(maker: Maker, engine: Local, depth: int) -> None:
    design = kept_in(maker, (Part("Panel", box_of((0, 0, 0), (250, depth, 4))), Part("Peg", box_of((0, 0, 4), (6, 6, 34)))))
    request = {"design": design.id, "number": 1}
    rows = maker.post("/api/printing/plates", request)["plates"]
    assert [(row["parts"], row["brim"]) for row in rows] == [(["Panel"], False), (["Peg"], True)]
    for plate in (1, 2):
        maker.post("/api/printing/slice", {**request, "plate": plate})
    assert [run[3] for run in engine.runs] == [False, True]
    with pytest.raises(MakerError, match="fit"):
        maker.post("/api/printing/plates", {**request, "brim": True})
    maker.post("/api/printing/slice", {**request, "plate": 2 if depth == 250 else 1, "brim": False})
    assert not engine.runs[-1][3]


def test_advice_measures_only_the_selected_plate(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = []

    def answer(turn, *, identity):
        prompts.append(json.loads(turn.message))
        return '{"use":"every_day","reason":"Standard layers."}'

    monkeypatch.setattr(slicers, "Native", Local)
    monkeypatch.setattr(engine, "base", lambda *args: Presets({"nozzle_diameter": ["0.4"]}, {}, ({"filament_type": ["PLA"]},)), raising=False)
    monkeypatch.setattr(maker.ais, "advice_identity", lambda: "test")
    monkeypatch.setattr(maker.ais, "advise", answer)
    single = a_block(maker, 25, 15, 10)
    group = kept_in(maker, (Part("Private top", box_of((0, 0, 0), (210, 210, 64))),
                            Part("Private side", box_of((0, 0, 64), (3, 180, 244)), "left")))
    together = kept_in(maker, (Part("Base", box_of((0, 0, 0), (35, 24, 5))),
                               Part("Side", box_of((0, 0, 5), (4, 23, 34)), "left")))
    for design, plate in ((single, 1), (group, 1), (group, 2), (together, 1)):
        maker.post("/api/printing/advice", {"design": design.id, "number": 1, "plate": plate})
    assert [(p["size_mm"], p["parts_on_this_plate"]) for p in prompts] == [
        ([25, 15, 10], 1), ([210, 210, 64], 1), ([180, 180, 3], 1), ([35, 52, 5], 2)]
    assert "Private" not in str(prompts)


def test_superseded_versions_are_never_sliced(maker: Maker, engine: Local) -> None:
    design = a_block(maker, 25, 30, 35)
    mesh = box_of((0, 0, 0), (20, 20, 20))
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "Again")
    with pytest.raises(MakerError):
        maker.post("/api/printing/slice", {"design": design.id, "number": 1})
    assert not engine.runs


def test_supports_are_measured_on_the_same_plate_and_failure_keeps_the_check(maker: Maker, engine: Local) -> None:
    design = maker.designs.new("A bridge")
    mesh = bridge(5)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    request = {"design": design.id, "number": 1}
    comparison = maker.post("/api/check/supports", request)
    assert comparison["supports"] == {"seconds": 120, "grams": 0.4, "part": "A bridge"}
    before, after = engine.runs
    assert before[:2] == after[:2] and before[2:] == (False, False) and after[2:] == (True, False)
    engine.fail = True
    engine.revision_id = "changed"
    assert maker.post("/api/check/supports", request)["supports"] is None
    assert maker.post("/api/check", request)["rows"]


def test_printer_plate_and_material_discovery_are_local(maker: Maker, engine: Local) -> None:
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1}
    assert maker.post("/api/printing/filaments", request)["filaments"] == engine.filaments(A1)
    plan = maker.post("/api/printing/plates", request)
    assert plan["plates"][0]["plate"] == 1 and plan["nozzle"] == 0.4
    assert not engine.runs


def test_support_comparison_reuses_the_exact_reviewed_setup(maker: Maker, engine: Local) -> None:
    maker.slicers = Registry(maker.plugins, {"Bambu Studio": lambda: engine})
    design = maker.designs.new("Bridge")
    mesh = bridge(5)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    request = {"design": design.id, "number": 1}
    row = maker.post("/api/printing/slice", {**request, "use": "strong", "process": {"wall_loops": 4},
                                          "material": "PETG", "colour": "#AA1100", "supports": False})
    assert row["slicer"] == "Bambu Studio"
    for query in (request, {"job": row["job"]}):
        result = maker.post("/api/check/supports", query)
        assert result["supports"]["seconds"] == 120 and result["material"] == "PETG"
        assert engine.runs[-1][0:2] == engine.runs[0][0:2] and engine.runs[-1][2]
        assert engine.profile["colour"] == "#AA1100"
    assert len(engine.runs) == 3
    with pytest.raises(MakerError):
        maker.post("/api/check/supports", {"job": row["job"], "use": "looks"})
    engine.revision_id = "changed"
    assert maker.post("/api/check/supports", request)["supports"] is None
    assert len(engine.runs) == 3
    assert maker.slicing.file(row["job"]).is_file()


def test_expired_background_slice_is_not_reported_as_ready(maker: Maker, engine: Local) -> None:
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1}
    ticket = maker.post("/api/printing/slice", {**request, "background": True})
    until(lambda: not maker.slicing.jobs.busy)
    assert maker.post("/api/printing/status", ticket)["state"] == "done"
    for walls in range(2, 6):
        maker.post("/api/printing/slice", {**request, "process": {"wall_loops": walls}})
    with pytest.raises(MakerError, match="expired"):
        maker.post("/api/printing/status", ticket)


def test_profile_must_fit_and_stay_current_while_planning(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1}
    monkeypatch.setattr(engine, "volume", lambda model: [256, 256, 8])
    with pytest.raises(MakerError):
        maker.post("/api/printing/slice", request)

    def changed(model: str) -> list:
        engine.revision_id += "x"
        return []

    monkeypatch.setattr(engine, "volume", lambda model: [256, 256, 256])
    monkeypatch.setattr(engine, "exclusions", changed)
    with pytest.raises(MakerError):
        maker.post("/api/printing/plates", request)
    assert not engine.runs


def test_floating_shell_is_not_its_own_bed() -> None:
    from open_maker.printing.slicers.placement import options

    mesh = box_of((0, 0, 0), (20, 20, 10)) + box_of((30, 0, 10), (50, 20, 20))
    assert options(mesh) == (True, False)


def test_queued_advice_stops_before_a_changed_provider_is_used(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1, "background": True}
    engine.release.clear()
    maker.post("/api/printing/slice", request)
    until(lambda: bool(engine.runs))
    monkeypatch.setattr(maker.ais, "advice_identity", lambda: "first")
    ticket = maker.post("/api/printing/advice", request)
    monkeypatch.setattr(maker.ais, "advice_identity", lambda: "second")
    engine.release.set()
    until(lambda: not maker.slicing.jobs.busy)
    assert maker.post("/api/printing/status", ticket)["error"]["code"] == "slicing_advice_changed"


def test_no_installed_slicer_leaves_support_cost_unknown(maker: Maker, engine: Local) -> None:
    maker.slicers = Registry(maker.plugins)
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1}
    assert maker.post("/api/check/supports", request)["supports"] is None


def test_compare_follows_a_queued_slice_and_a_cache_hit(maker: Maker, engine: Local) -> None:
    design = maker.designs.new("Bridge")
    mesh = bridge(6)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    request = {"design": design.id, "number": 1}
    first = maker.post("/api/printing/slice", {**request, "use": "looks"})
    engine.release.clear()
    maker.post("/api/printing/slice", {**request, "use": "strong", "background": True})
    until(lambda: len(engine.runs) == 2)
    ticket = maker.post("/api/check/supports", {**request, "background": True})
    engine.release.set()
    until(lambda: not maker.slicing.jobs.busy)
    assert maker.post("/api/printing/status", ticket)["result"]["use"] == "strong"
    assert maker.post("/api/printing/slice", {**request, "use": "looks"})["job"] == first["job"]
    assert maker.post("/api/check/supports", request)["use"] == "looks"


def test_automatic_brim_repacking_matches_review_and_batch(maker: Maker, engine: Local) -> None:
    design = kept_in(maker, (Part("Panel", box_of((0, 0, 0), (250, 100, 4))), Part("Peg", box_of((0, 0, 4), (6, 6, 34)))))
    request = {"design": design.id, "number": 1}
    plan = maker.post("/api/printing/plates", request)
    assert [(p["name"], p["plate"]) for p in plan["arrangement"]["placements"]] == [("Panel", 1), ("Peg", 2)]
    batch = maker.post("/api/printing/slice", {**request, "all_plates": True})
    assert [(f["plate"], f["parts"], f["brim"]) for f in batch["files"]] == [(1, ["Panel"], False), (2, ["Peg"], True)]
    assert [run[3] for run in engine.runs] == [False, True]


def test_download_rechecks_replaced_mesh_in_same_version(maker: Maker, engine: Local) -> None:
    design = a_block(maker, 20, 20, 10)
    row = maker.post("/api/printing/slice", {"design": design.id, "number": 1})
    (design.folder / "1" / "part.stl").write_bytes(binary_stl(box_of((0, 0, 0), (10, 20, 10))))
    with pytest.raises(MakerError) as error, maker.slicing.download(row["job"]):
        pytest.fail("The old download must be refused.")
    assert error.value.code == "slicing_changed"

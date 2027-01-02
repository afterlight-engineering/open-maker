"""Exercise the slicing routes without looking for software or printers on the test machine."""

from __future__ import annotations

import json
import threading
import time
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
    assert maker.slicing.read(first["job"]) == b"fixture"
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


def a_bridge(maker: Maker) -> dict:
    design = maker.designs.new("Bridge")
    mesh = bridge(5)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    return {"design": design.id, "number": 1}


@pytest.mark.parametrize("wanted", ["slice", "plates", "filaments"])
def test_a_comparison_of_supports_gives_way_to_whoever_wants_the_slicer(maker: Maker, engine: Local, wanted: str) -> None:
    request = a_bridge(maker)
    engine.release.clear()
    ticket = maker.post("/api/check/supports", {**request, "slicer": "OrcaSlicer", "background": True})
    until(lambda: len(engine.runs) == 1)  # without this it would hold the slicer until its two slices are done
    assert maker.post(f"/api/printing/{wanted}", {**request, "slicer": "OrcaSlicer"})
    assert maker.post("/api/printing/status", ticket)["result"] == {"supports": None, "later": True}
    assert len([run for run in engine.runs if not run[2]]) == 1
    assert maker.post("/api/check/supports", {**request, "slicer": "OrcaSlicer"})["supports"]["seconds"] == 120  # that it was ended is not kept


def test_a_comparison_comes_back_later_while_somebody_looks_at_the_slicer(maker: Maker, engine: Local) -> None:
    """Another window asks for its version, outside the queue. A slice waits for that, and this one doesn't hold up anybody."""

    request = {**a_bridge(maker), "slicer": "OrcaSlicer"}
    with maker.slicers.open("OrcaSlicer"):
        begun = time.monotonic()
        assert maker.post("/api/check/supports", request) == {"supports": None, "later": True}
        assert time.monotonic() - begun < 2 and not engine.runs
    assert maker.post("/api/check/supports", request)["supports"]["seconds"] == 120


def test_a_slice_that_was_left_makes_room_for_a_comparison(maker: Maker, engine: Local) -> None:
    request = {**a_bridge(maker), "slicer": "OrcaSlicer"}
    engine.release.clear()
    left = maker.post("/api/printing/slice", {**request, "background": True})
    until(lambda: len(engine.runs) == 1)
    measured = maker.post("/api/check/supports", {**request, "background": True})
    maker.post("/api/printing/leave", left)
    until(lambda: not maker.slicing.jobs.busy)
    assert maker.post("/api/printing/status", measured)["result"]["supports"]["seconds"] == 120


def test_comparisons_don_t_queue_and_a_failure_is_not_tried_again(maker: Maker, engine: Local) -> None:
    request = {**a_bridge(maker), "slicer": "OrcaSlicer"}
    engine.release.clear()
    older = maker.post("/api/check/supports", {**request, "background": True})
    until(lambda: len(engine.runs) == 1)
    engine.fail = True
    newer = maker.post("/api/check/supports", {**request, "use": "strong"})
    assert maker.post("/api/printing/status", older)["result"] == {"supports": None, "later": False}
    assert newer["supports"] is None and len(engine.runs) == 2
    engine.fail = False
    assert maker.post("/api/check/supports", {**request, "use": "strong"})["supports"] is None and len(engine.runs) == 2


def test_printer_plate_and_material_discovery_are_local(maker: Maker, engine: Local) -> None:
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1}
    assert maker.post("/api/printing/filaments", request)["filaments"] == engine.filaments(A1)
    plan = maker.post("/api/printing/plates", request)
    assert plan["plates"][0]["plate"] == 1 and plan["nozzle"] == 0.4
    assert not engine.runs


def test_prepare_only_fills_missing_charts_for_the_exact_product(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1, "colour": "#33965c"}
    product = {"name": "Numakers PLA+ @BBL A1", "vendor": "Numakers", "material": "PLA"}
    installed = [{"id": "own", "name": "Own green", "hexes": ["#33965C"]}, {"id": "mix", "hexes": ["#33965c", "#000000"]}]
    profiles = [product, dict(product, colours=installed), dict(product, name="Numakers PLA+ Custom"),
                dict(product, vendor="Other"), dict(product, material="PETG"), dict(product, name="Generic PLA")]
    monkeypatch.setattr(engine, "filaments", lambda model: profiles)
    maker.filaments.switch(True)
    found, native, *unknown = maker.post("/api/printing/filaments", request)["filaments"]
    assert found["colour_source"] == "SpoolmanDB" and found["material"] == "PLA"
    forest = next(one for one in found["colours"] if one["name"] == "Forest Green")
    assert forest["hexes"] == ["#008351"] and forest["material"] == "PLA" and "bed" not in forest
    assert found["match"]["id"] == forest["id"] and not found["match"]["close"]
    assert native["colours"] == installed and "colour_source" not in native
    assert native["match"] == {"id": "own", "distance": 0, "close": True}
    assert unknown == profiles[2:]
    maker.filaments.switch(False)
    disabled = maker.post("/api/printing/filaments", request)["filaments"]
    assert "colours" not in disabled[0] and disabled[1]["colours"] == installed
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
    assert len(engine.runs) == 2  # the same comparison is not sliced again
    with pytest.raises(MakerError):
        maker.post("/api/check/supports", {"job": row["job"], "use": "looks"})
    engine.revision_id = "changed"
    assert maker.post("/api/check/supports", request)["supports"] is None
    assert len(engine.runs) == 2
    assert maker.slicing.read(row["job"]) == b"fixture"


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


def test_explicit_short_bridge_comparison_measures_both_states(maker: Maker, engine: Local) -> None:
    design = maker.designs.new("Short bridge")
    mesh = bridge(2)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    request = {"design": design.id, "number": 1}
    assert not maker.post("/api/printing/plates", request)["plates"][0]["supports"]
    reviewed = maker.post("/api/printing/slice", {**request, "supports": True})
    result = maker.post("/api/check/supports", {"job": reviewed["job"]})
    assert result["supports"] == {"seconds": 120, "grams": 0.4, "part": "Short bridge"}
    assert [one[2] for one in engine.runs] == [True, False]


def test_review_keeps_only_immutable_bytes(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printing import jobs

    original = engine.slice
    paths = []

    def remember(files, *args):
        result = original(files, *args)
        paths.append(files[0].parent / result["file"])
        return result

    monkeypatch.setattr(engine, "slice", remember)
    request = {"design": a_block(maker, 25, 15, 5).id, "number": 1}
    first = maker.post("/api/printing/slice", request)
    assert not paths[0].parent.exists()
    data = maker.slicing.read(first["job"])
    assert isinstance(data, bytes) and data == b"fixture"
    assert maker.post("/api/printing/slice", request) == first
    assert len(paths) == 1
    monkeypatch.setattr(jobs, "MAX_RETAINED", len(data))
    maker.post("/api/printing/slice", {**request, "use": "strong"})
    with pytest.raises(MakerError, match="expired"):
        maker.slicing.read(first["job"])
    monkeypatch.setattr(jobs, "MAX_FILE", len(data) - 1)
    with pytest.raises(MakerError, match="128 MiB"):
        maker.post("/api/printing/slice", request)


def test_snapshot_rejects_a_new_link_or_a_file_outside_the_job(tmp_path: Path) -> None:
    from open_maker.printing.jobs import snapshot

    root = tmp_path.resolve() / "job"
    root.mkdir()
    source = tmp_path.resolve() / "other.gcode"
    source.write_bytes(b"new")
    link = root / "out.gcode"
    link.hardlink_to(source)
    for path in (link, source):
        with pytest.raises(MakerError):
            snapshot(path, root)


@pytest.mark.parametrize("cached", [True, False])
def test_failed_final_check_cannot_change_review_order(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch, cached: bool) -> None:
    request = {"design": a_block(maker, 25, 15, 5).id, "number": 1}
    reviews = [maker.post("/api/printing/slice", {**request, "process": {"wall_loops": n}}) for n in range(1, 5)]

    def change():
        maker.post("/api/printer", {"name": MINI})

    with monkeypatch.context() as patch:
        patch.setattr(engine, "close", change)
        with pytest.raises(MakerError, match="printer changed"):
            maker.post("/api/printing/slice", {**request, "process": {"wall_loops": 1 if cached else 5}})
    assert all(maker.slicing.read(row["job"]) == b"fixture" for row in reviews)
    assert maker.slicing.outputs.previous(request).result == reviews[-1]
    maker.post("/api/printer", {"name": A1})
    maker.post("/api/printing/slice", {**request, "process": {"wall_loops": 6}})
    with pytest.raises(MakerError, match="expired"):
        maker.slicing.read(reviews[0]["job"])


def test_folder_move_and_job_admission_exclude_each_other(maker: Maker, engine: Local) -> None:
    request = {"design": a_block(maker, 25, 15, 5).id, "number": 1}
    maker._stand_still()
    try:
        with pytest.raises(MakerError, match="moved"):
            maker.post("/api/printing/slice", request)
    finally:
        maker.designs.moving = False
    assert not engine.runs
    engine.release.clear()
    try:
        maker.post("/api/printing/slice", {**request, "background": True})
        until(lambda: bool(engine.runs))
        with pytest.raises(MakerError, match="slicing finishes"):
            maker._stand_still()
        assert not maker.designs.moving
    finally:
        engine.release.set()
    until(lambda: not maker.slicing.jobs.busy)


def test_failed_background_jobs_release_worker_locals(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch) -> None:
    import gc
    import weakref

    class Data:
        pass

    references = []

    def fail(*args):
        large = Data()
        references.append(weakref.ref(large))
        raise MakerError(422, "slice_failed", "Failed", traceback="private")

    monkeypatch.setattr(engine, "slice", fail)
    ticket = maker.post("/api/printing/slice", {"design": a_block(maker, 25, 15, 5).id, "number": 1, "background": True})
    until(lambda: not maker.slicing.jobs.busy)
    for _ in range(5):
        assert maker.post("/api/printing/status", ticket) == {"state": "failed", "error": {"code": "slice_failed", "message": "Failed"}}
    gc.collect()
    assert references[0]() is None


@pytest.mark.parametrize("provider", ["codex", "claude-code"])
def test_cli_advice_needs_one_fresh_confirmation(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    from open_maker.ai.models import How

    sent = []

    def answer(turn, *, identity):
        sent.append(turn.message)
        return '{"use":"every_day","reason":"Standard layers."}'

    monkeypatch.setattr(slicers, "Native", Local)
    monkeypatch.setattr(engine, "base", lambda *args: Presets({"nozzle_diameter": ["0.4"]}, {}, ({"filament_type": ["PLA"]},)), raising=False)
    monkeypatch.setattr(maker.ais, "advice_identity", lambda: (provider, How(), b"signin"))
    monkeypatch.setattr(maker.ais, "advise", answer)
    request = {"design": a_block(maker, 25, 15, 5).id, "number": 1, "intent": "A case"}
    path = "/api/printing/advice"

    def challenge(**changes):
        with pytest.raises(MakerError) as error:
            maker.post(path, {**request, **changes})
        assert error.value.code == "confirm_advice" and error.value.fields["provider"] == provider
        return error.value.fields["confirm_cli"]

    with pytest.raises(MakerError, match="background"):
        maker.post(path, {**request, "background": True})
    with pytest.raises(MakerError) as error:
        maker.post(path, {**request, "advice_provider": "codex" if provider != "codex" else "claude-code"})
    assert error.value.code == "slicing_advice_changed"
    request["advice_provider"] = provider
    token = challenge()
    challenge(intent="A lid", confirm_cli=token)
    token = challenge()
    from types import SimpleNamespace

    from open_maker.printing import slicing

    with monkeypatch.context() as patch:
        patch.setattr(slicing, "time", SimpleNamespace(monotonic=lambda: float("inf")))
        challenge(confirm_cli=token)
    token = challenge()
    with monkeypatch.context() as patch:
        patch.setattr(maker.ais, "advice_identity", lambda: ("api-key", How(), b"other"))
        with pytest.raises(MakerError) as error:
            maker.post(path, request)
        assert error.value.code == "slicing_advice_changed"
        with pytest.raises(MakerError) as error:
            maker.post(path, {**request, "confirm_cli": token})
        assert error.value.code == "slicing_advice_changed"
    assert not sent
    assert maker.post(path, {**request, "confirm_cli": token})["use"] == "every_day"
    challenge(confirm_cli=token)
    assert len(sent) == 1


def test_move_during_preparation_cancels_admission(maker: Maker, engine: Local, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from open_maker.printing import slicing

    request = {"design": a_block(maker, 25, 15, 5).id, "number": 1}
    original = slicing._state

    def redirected(*args):
        state = original(*args)
        maker._stand_still()
        monkeypatch.setattr(maker.designs, "folder", tmp_path / "moved")
        maker.designs.moving = False
        return state

    monkeypatch.setattr(slicing, "_state", redirected)
    with pytest.raises(MakerError, match="moved"):
        maker.post("/api/printing/slice", request)
    assert not engine.runs and not maker.slicing.jobs.busy


def test_bambu_infill_limit_is_only_advertised_for_bambu(maker: Maker, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from open_maker.printing.slicers import bambu

    monkeypatch.setattr(bambu.InstalledSlicer, "version", lambda *args: "1")
    for name, limit in (("Bambu Studio", 99), ("OrcaSlicer", 100)):
        adapter = slicers.Native(bambu.InstalledSlicer(name, ["slicer"], tmp_path))
        maker.slicers = Registry(maker.plugins, {name: lambda engine=adapter: engine})
        options = maker.post("/api/printing/open", {"slicer": name})["options"]
        assert next(field["max"] for field in options if field["key"] == "sparse_infill_density") == limit

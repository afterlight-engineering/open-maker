"""An agent can plan a saved design and submit only that setup for review."""

from __future__ import annotations

import json
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from test_designs import box_of
from test_parts import Part, kept_in
from test_plugins import until
from test_printers import A1, MINI, a_block
from test_slice_batch import Plates, request_for
from test_slicer_catalog import MODEL, saved, vendor

from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.printing import agent, slicers
from open_maker.printing.registry import Registry
from open_maker.printing.saved import SavedSlice
from open_maker.printing.slicers import bambu
from open_maker.server import Maker


@pytest.fixture
def engine(maker: Maker) -> Plates:
    local = Plates()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: local})
    maker.post("/api/printer", {"name": A1})
    return local


def finish(maker: Maker, ticket: dict) -> dict:
    until(lambda: not maker.slicing.jobs.busy)
    return maker.slicing.status(ticket["ticket"])


def test_only_the_requested_review_and_automatic_brims(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SavedSlice, "save", lambda *args: pytest.fail("An agent must not replace a saved slice"))
    design = kept_in(maker, (Part("Panel", box_of((0, 0, 0), (250, 250, 4))), Part("Peg", box_of((0, 0, 4), (6, 6, 34)))))
    service = maker.slicing
    plan = service.agent_plan({"design": design.id, "use": "strong", "expected_printer": A1, "supports": False})
    assert plan["state"] == "ready" and not engine.runs
    assert plan["engine_version"] == "1" and plan["number"] == 1 and plan["process"]["wall_loops"] == 4
    assert [row["brim"] for row in plan["plates"]] == [False, True]
    assert not any(row["supports"] for row in plan["plates"])
    snapshot = plan.pop("_snapshot")
    assert snapshot["setup"]["nozzle"] == 0.4 and len(snapshot["arrangement"]["placements"]) == 2
    assert str(design.folder) not in json.dumps(plan)
    batch = finish(maker, service.agent_slice(snapshot, {"all_plates": True}))["result"]
    assert [run[3] for run in engine.runs] == [False, True]
    assert service.agent_review(snapshot, batch)["result"] == batch
    single = finish(maker, service.agent_slice(snapshot, {"plate": 2}))["result"]
    review = service.agent_review(snapshot, single)
    assert review["result"]["job"] == batch["files"][1]["job"] and len(engine.runs) == 2
    assert "batch" not in review["result"] and "retained" not in review["result"]
    maker.post("/api/printer", {"name": MINI})
    with pytest.raises(MakerError, match="changed"):
        service.agent_review(snapshot, single)


def test_single_unnamed_object_and_rejected_selectors(maker: Maker, engine: Plates) -> None:
    service = maker.slicing
    block = a_block(maker, 25, 20, 5)
    plan = service.agent_plan({"design": block.id})
    assert plan["plates"][0]["objects"] == 1 and plan["plates"][0]["parts"] == []
    assert plan["nozzle"] == 0.4 and list(plan["_snapshot"]["arrangement"]["size"]) == [256, 256, 256]
    for bad in ({"plate": True}, {"all_plates": 1}, {"plate": 2}, {"plate": 1, "all_plates": True}, {}, {"slicer": "OrcaSlicer"}):
        with pytest.raises(MakerError):
            service.agent_slice(plan["_snapshot"], bad)
    result = finish(maker, service.agent_slice(plan["_snapshot"], {"all_plates": True}))["result"]
    assert "batch" not in result and result["plate"] == 1
    assert len(engine.runs) == 1


def test_no_plugin_fallback_or_substitution(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 25, 20, 5)
    request = {"design": design.id}
    plan = maker.slicing.agent_plan
    for invalid in ({"process": {}}, {"number": True}, {"slicer": "plugin"}, {"plate_type": "/tmp/a"}, {"expected_printer": None}, {"advice_provider": "codex"}, {"nozzle": float("nan")}, {"layout": []}):
        with pytest.raises(MakerError):
            plan({**request, **invalid})
    with pytest.raises(MakerError):
        plan({**request, "number": 2})
    for options in ({"expected_printer": MINI}, {"slicer": "Bambu Studio"}, {"nozzle": 0.6}, {"material": "ABS"}, {"plate_type": "Other"}):
        response = plan({**request, **options})
        assert response["state"] == "needs_input" and "_snapshot" not in response
    issues = [{"id": f"air-{i}", "status": "look"} for i in range(25)]
    monkeypatch.setattr(agent.parts, "rows", lambda *args: [*issues, {"id": "fits-2", "status": "look"}])
    blocked = plan(request)
    assert blocked["state"] == "blocked" and blocked["checks"][0]["id"] == "fits-2" and blocked["checks_omitted"] == 2
    monkeypatch.setattr(agent.parts, "rows", lambda *args: [])
    assert plan(request)["state"] == "blocked"
    monkeypatch.setattr(agent.parts, "rows", lambda *args: [{"id": "fit-1-2", "status": "look"}])
    assert plan(request)["state"] == "ready"
    assert not engine.runs


@pytest.mark.parametrize("stop", [False, True])
def test_verify_after_the_queue_wait(maker: Maker, engine: Plates, stop: bool) -> None:
    service = maker.slicing
    plan = service.agent_plan({"design": a_block(maker, 25, 20, 5).id})
    waiting = threading.Event()
    stopped = threading.Event()

    def guard() -> None:
        if stopped.is_set():
            raise MakerError(409, "stopped", "Stopped.")

    service.jobs.enqueue(lambda progress: {"released": waiting.wait(8)}, True)
    try:
        ticket = service.agent_slice(plan["_snapshot"], {"plate": 1}, guard)
        if stop:
            stopped.set()
        else:
            engine.revision_id = "new"
    finally:
        waiting.set()
    status = finish(maker, ticket)
    assert status["state"] == "failed" and status["error"]["code"] == ("stopped" if stop else "slicing_changed")
    assert not engine.runs


def test_batch_error_keeps_plate_numbers(maker: Maker, engine: Plates) -> None:
    engine.error_at = 2
    plan = maker.slicing.agent_plan({"design": request_for(maker, 2)["design"]})
    status = finish(maker, maker.slicing.agent_slice(plan["_snapshot"], {"all_plates": True}))
    assert status["state"] == "failed" and "private diagnostic" not in str(status)
    assert status["error"]["plate"] == status["error"]["plates"] == 2
    assert maker.slicing.outputs.previous(plan["_snapshot"]["setup"]) is None


def test_plan_uses_the_native_profile_and_nozzle_limits(maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = bambu.InstalledSlicer("OrcaSlicer", [sys.executable], tmp_path / "profiles")
    vendor(engine.profiles, "Example")
    machine = engine.profiles / "Example/machine/1.json"
    saved(machine, {**json.loads(machine.read_text()), "min_layer_height": ["0.16"]})
    filament = engine.profiles / "Example/filament/0.json"
    saved(filament, {**json.loads(filament.read_text()), "textured_plate_temp": ["60"]})
    monkeypatch.setattr(slicers, "installed", lambda: {"OrcaSlicer": engine})
    monkeypatch.setattr(bambu.InstalledSlicer, "version", lambda *args: "2.5.0")
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: slicers.Native(engine)})
    maker.post("/api/printer", {"name": MODEL, "slicer": "OrcaSlicer", "size": [190, 210, 220], "kind": "filament"})
    plan = maker.slicing.agent_plan({"design": a_block(maker, 25, 20, 5).id, "use": "looks", "nozzle": 0.6})
    assert plan["state"] == "ready"
    assert plan["plate_type"] == "Textured PEI Plate" and plan["filament_profile"] == "Basic"
    assert plan["process"] == {"layer_height": 0.16, "wall_loops": 2, "sparse_infill_density": 15}
    assert any("0.16 mm" in note for note in plan["assumptions"])


def test_disappearing_native_engine_never_falls_back_to_plugin(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = Plates()
    installed = {"OrcaSlicer": lambda: engine}
    maker.slicers = Registry(maker.plugins, discover=lambda: installed.copy())
    maker.post("/api/printer", {"name": A1})
    monkeypatch.setattr(maker.plugins, "printing", lambda: pytest.fail("Must not consult a plugin with the same name"))
    request = {"design": a_block(maker, 20, 20, 4).id}
    plan = maker.slicing.agent_plan(request)
    installed.clear()
    status = finish(maker, maker.slicing.agent_slice(plan["_snapshot"], {"plate": 1}))
    assert status["state"] == "failed" and status["error"]["code"] == "unknown_slicer"
    assert maker.slicing.agent_plan(request)["state"] == "needs_input" and not engine.runs


def test_mixed_materials_on_different_beds_cannot_use_one_profile(maker: Maker, engine: Plates) -> None:
    key = request_for(maker, 2)["design"]
    design = maker.designs.open(key)
    maker.designs.dress(design, {"Panel 0": {"name": "Blue", "material": "PLA", "hexes": ["#0000ff"]},
                                "Panel 1": {"name": "Red", "material": "PETG", "hexes": ["#ff0000"]}})
    plan = maker.slicing.agent_plan({"design": key})
    assert plan["state"] == "blocked" and plan["code"] == "mixed_filaments"
    assert "_snapshot" not in plan and not engine.runs


def test_changed_mesh_cannot_use_a_plan_or_a_cached_plate(maker: Maker, engine: Plates) -> None:
    design = a_block(maker, 25, 20, 5)
    service = maker.slicing
    plan = service.agent_plan({"design": design.id})["_snapshot"]
    first = finish(maker, service.agent_slice(plan, {"plate": 1}))["result"]
    later = service.agent_plan({"design": design.id})["_snapshot"]
    (design.folder / "1" / "part.stl").write_bytes(binary_stl(box_of((0, 0, 0), (25, 20, 7))))
    status = finish(maker, service.agent_slice(later, {"plate": 1}))
    assert status["state"] == "failed" and status["error"]["code"] == "slicing_changed"
    assert len(engine.runs) == 1
    with pytest.raises(MakerError, match="changed"):
        service.agent_review(plan, first)


def test_missing_design_printer_does_not_redirect_to_workshop(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(slicers, "installed", dict)
    design = a_block(maker, 25, 20, 5)
    maker.settings.set(own_printers={design.id: {"slicer": "Bambu Studio", "name": "Missing model", "size": [200] * 3, "kind": "filament"}})
    plan = maker.slicing.agent_plan({"design": design.id})
    assert plan["state"] == "needs_input" and plan["code"] == "slicer_printer" and not engine.runs


def test_lost_printer_override_blocks_old_plans_and_retained_files(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    service = maker.slicing
    key = request_for(maker, 2)["design"]
    snapshot = service.agent_plan({"design": key})["_snapshot"]
    ticket = service.agent_slice(snapshot, {"all_plates": True})
    batch = finish(maker, ticket)["result"]
    job = batch["files"][0]["job"]
    # The design was reassigned after planning. Its new profile is no longer installed.
    monkeypatch.setattr(slicers, "installed", dict)
    maker.settings.set(own_printers={key: {"slicer": "Bambu Studio", "name": MINI, "size": [180] * 3, "kind": "filament"}})
    with pytest.raises(MakerError, match="printer"):
        service.agent_slice(snapshot, {"plate": 1})
    with pytest.raises(MakerError, match="changed"):
        service.status(ticket["ticket"])
    with pytest.raises(MakerError, match="changed"):
        service.agent_review(snapshot, batch)
    with pytest.raises(MakerError, match="changed"):
        service.preview(job, None)
    with pytest.raises(MakerError, match="changed"), service.download(job):
        pytest.fail("A stale file was offered")
    with pytest.raises(MakerError, match="changed"), service.download_batch(batch["batch"]):
        pytest.fail("A stale batch was offered")
    assert len(engine.runs) == 2
    maker.settings.set(own_printers={})
    assert service.agent_plan({"design": key})["state"] == "ready"


def test_printer_override_disappears_while_waiting(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    service = maker.slicing
    key = a_block(maker, 200, 200, 2).id
    snapshot = service.agent_plan({"design": key})["_snapshot"]
    waiting = threading.Event()
    service.jobs.enqueue(lambda progress: {"released": waiting.wait(8)}, True)
    try:
        ticket = service.agent_slice(snapshot, {"plate": 1})
        monkeypatch.setattr(slicers, "installed", dict)
        maker.settings.set(own_printers={key: {"slicer": "Bambu Studio", "name": MINI, "size": [180] * 3, "kind": "filament"}})
    finally:
        waiting.set()
    status = finish(maker, ticket)
    assert status["state"] == "failed" and status["error"]["code"] == "printer_changed"
    assert not engine.runs


def test_cached_ui_defaults_do_not_leak_a_saved_print_handle(maker: Maker, engine: Plates) -> None:
    service = maker.slicing
    plan = service.agent_plan({"design": a_block(maker, 25, 20, 5).id})["_snapshot"]
    result = finish(maker, service.agent_slice(plan, {"plate": 1}))["result"]
    original = service.outputs.reviewed(result["job"])
    # Browser requests can omit the default material and use, but still produce the same fingerprint.
    defaults = {key: value for key, value in original.setup.items() if key not in ("use", "material")}
    cached = replace(original, setup=defaults, result={**original.result, "job": "from-ui", "saved": "local-reference"})
    service.outputs.publish(cached)
    selected = finish(maker, service.agent_slice(plan, {"plate": 1}))["result"]
    review = service.agent_review(plan, selected)
    assert review["result"]["job"] == "from-ui" and len(engine.runs) == 1
    assert "saved" not in review["result"]

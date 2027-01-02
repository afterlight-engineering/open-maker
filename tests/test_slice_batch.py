"""One reviewed set of files for all physical plates in a design."""

from __future__ import annotations

import json
import os
import shutil
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from conftest import Ask
from test_ai import png
from test_designs import box_of
from test_local_slicing import Local
from test_parts import Part, kept_in
from test_plugins import until
from test_printers import A1, MINI
from test_slice_review import CODE, PRINT, sliced
from test_slicing_plates import bridge

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.printing import toolpaths
from open_maker.printing.jobs import Artifacts
from open_maker.printing.registry import Registry
from open_maker.printing.saved import SavedSlice
from open_maker.server import Maker


class Plates(Local):
    stop_at = 0
    change_at = 0
    wrong_profile_at = 0
    error_at = 0
    invalid_at = 0

    def __init__(self) -> None:
        super().__init__()
        self.files: list[Path] = []
        self.produced: list[bytes] = []
        self.configurations = 0

    def configure(self, **options) -> None:
        super().configure(**options)
        self.configurations += 1

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict:
        n = len(self.runs) + 1
        row = super().slice(files, settings, supports, brim)
        if n == self.wrong_profile_at:
            row["profile"]["nozzle"] = "0.2"
        if n == self.error_at:
            raise RuntimeError("private diagnostic")
        if n == self.stop_at:
            raise MakerError(422, "slicer_failed", "Cannot slice.")
        if n == self.change_at:
            self.revision_id = "changed"
        file = files[0].with_name("plate.gcode.3mf")
        with ZipFile(file, "w", ZIP_DEFLATED) as archive:
            archive.writestr("Metadata/plate_1.gcode", CODE + f"; plate {n}".encode())
            archive.writestr("Metadata/plate_1.png", png(16, bytes([n])))
            archive.writestr("Metadata/plate_1.json", json.dumps({"id": n}))
            archive.writestr("Metadata/filament_sequence.json", json.dumps({"plate_1": {"sequence": [n]}}))
            archive.writestr("Metadata/model_settings.config", '<config><object id="1"/><plate><metadata key="plater_id" value="1"/>'
                             '<metadata key="gcode_file" value="Metadata/plate_1.gcode"/><metadata key="thumbnail_file" value="Metadata/plate_1.png"/></plate></config>')
            archive.writestr("Metadata/slice_info.config", '<config><header/><plate><metadata key="index" value="1"/>'
                             f'<metadata key="prediction" value="{n}"/><warning msg="warning_{n}"/></plate></config>')
            archive.writestr("Metadata/project_settings.config", "{}")
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("3D/3dmodel.model", '<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources/><build/></model>')
            archive.writestr("_rels/.rels", "<Relationships/>")
            if n == self.invalid_at:
                archive.writestr("Metadata/plate_2.gcode", CODE)
        self.files.append(file)
        self.produced.append(file.read_bytes())
        return {**row, "file": file.name, "layers": 2}


@pytest.fixture
def engine(maker: Maker) -> Plates:
    local = Plates()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: local})
    maker.post("/api/printer", {"name": A1})
    return local


def request_for(maker: Maker, count: int = 5) -> dict:
    parts = tuple(Part(f"Panel {i}", box_of((0, 0, i * 4), (180, 180, i * 4 + 3))) for i in range(count))
    design = kept_in(maker, parts, "Tall box")
    return {"design": design.id, "number": 1, "all_plates": True, "process": {"wall_loops": 4}, "brim": True, "supports": False}


def second_version(maker: Maker, request: dict) -> dict:
    parts = tuple(Part(f"Panel {i}", box_of((0, 0, i * 4), (190, 190, i * 4 + 3))) for i in range(2))
    triangles = [triangle for part in parts for triangle in part.triangles]
    maker.designs.add(maker.designs.open(request["design"]), Drawing("PARAMS = {}", {}, {}, triangles, binary_stl(triangles), (), parts), "Second")
    return dict(request, number=2)


@pytest.mark.parametrize(("override", "expected"), [({}, [False, True]), ({"supports": False}, [False, False]), ({"supports": True}, [True, True])])
def test_supports_follow_each_plate_unless_overridden(maker: Maker, engine: Plates, override: dict, expected: list[bool]) -> None:
    design = kept_in(maker, (Part("Panel", box_of((0, 0, 16), (250, 250, 20))), Part("Arch", bridge(7))))
    request = {"design": design.id, "number": 1}
    assert [row["supports"] for row in maker.post(f"{PRINT}/plates", request)["plates"]] == [False, True]
    batch = maker.post(f"{PRINT}/slice", {**request, "all_plates": True, **override})
    assert [run[2] for run in engine.runs] == expected
    assert [row["supports"] for row in batch["files"]] == expected


def test_automatic_brims_match_each_reviewed_plate(maker: Maker, engine: Plates) -> None:
    design = kept_in(maker, (Part("Panel", box_of((0, 0, 0), (250, 250, 4))), Part("Peg", box_of((0, 0, 4), (6, 6, 34)))))
    request = {"design": design.id, "number": 1}
    layout = maker.post(f"{PRINT}/plates", request)
    assert [row["brim"] for row in layout["plates"]] == [False, True]
    maker.post(f"{PRINT}/slice", {**request, "all_plates": True})
    assert [run[3] for run in engine.runs] == [False, True]


@pytest.mark.parametrize("limited", [False, True])
def test_individual_plate_list_tracks_retained_downloads(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch, limited: bool) -> None:
    from open_maker.printing import jobs

    request = request_for(maker)
    del request["all_plates"]
    first = maker.post(f"{PRINT}/slice", dict(request, plate=1))
    if limited:
        monkeypatch.setattr(jobs, "MAX_RETAINED", len(engine.produced[0]) * 3 // 2)
    for number in range(2, 3 if limited else 6):
        last = maker.post(f"{PRINT}/slice", dict(request, plate=number))
        assert last["retained"] == ([number] if limited else list(range(max(1, number - 3), number + 1)))
        assert maker.slicing.read(last["job"]) == engine.produced[-1]
    with pytest.raises(MakerError, match="expired"):
        maker.slicing.read(first["job"])


def test_one_ticket_slices_all_plates_and_retains_every_file(ask: Ask, maker: Maker, engine: Plates) -> None:
    request = request_for(maker)
    engine.release.clear()
    ticket = maker.post(f"{PRINT}/slice", {**request, "background": True})
    try:
        until(lambda: bool(engine.runs))
        assert maker.post(f"{PRINT}/status", ticket) == {"state": "running", "plate": 1, "plates": 5}
    finally:
        engine.release.set()
    until(lambda: not maker.slicing.jobs.busy)
    status = maker.post(f"{PRINT}/status", ticket)
    assert status["state"] == "done"
    batch = status["result"]
    assert all(not file.exists() for file in engine.files)
    assert batch["filename"] == "Tall-box-v1.gcode.3mf"
    rows = batch["files"]
    assert len(rows) == len(engine.runs) == 5 and engine.configurations == 1
    assert len({run[1:] for run in engine.runs}) == 1
    assert len({row["job"] for row in rows}) == 5
    for n, row in enumerate(rows, 1):
        assert row["plate"] == n and row["plates"] == 5 and len(row["parts"]) == 1
        assert row["filename"] == f"Tall-box-v1-plate-{n}.gcode.3mf"
        assert ask(f"{PRINT}?thumbnail={row['job']}") == (200, png(16, bytes([n])))
        assert ask(f"{PRINT}?preview={row['job']}")[0] == 200
        assert ask(f"{PRINT}/download?job={row['job']}") == (200, engine.produced[n - 1])
    path = f"{PRINT}/download?batch={batch['batch']}"
    status_code, data = ask(path)
    assert status_code == 200
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        assert not any(name.endswith(".3mf") for name in archive.namelist())
        assert "3D/3dmodel.model" in archive.namelist()
        model = ElementTree.fromstring(archive.read("Metadata/model_settings.config"))
        info = ElementTree.fromstring(archive.read("Metadata/slice_info.config"))
        links = ElementTree.fromstring(archive.read("Metadata/_rels/model_settings.config.rels"))
        sequence = json.loads(archive.read("Metadata/filament_sequence.json"))
        assert len(model.findall("plate")) == len(info.findall("plate")) == len(links) == len(rows)
        assert not model.findall("object")
        for n, (layout, stats, link) in enumerate(zip(model.findall("plate"), info.findall("plate"), links, strict=True), 1):
            fields = {item.get("key"): item.get("value") for item in layout.findall("metadata")}
            values = {item.get("key"): item.get("value") for item in stats.findall("metadata")}
            assert fields["plater_id"] == values["index"] == values["prediction"] == str(n)
            assert stats.find("warning").get("msg") == f"warning_{n}"
            assert fields["gcode_file"] == f"Metadata/plate_{n}.gcode"
            assert link.get("Target") == "/" + fields["gcode_file"]
            assert archive.read(fields["gcode_file"]) == CODE + f"; plate {n}".encode()
            assert archive.read(fields["thumbnail_file"]) == png(16, bytes([n]))
            assert json.loads(archive.read(f"Metadata/plate_{n}.json")) == {"id": n}
            assert sequence[f"plate_{n}"]["sequence"] == [n]
    code, data = ask(path + "&format=gcode")
    assert code == 200
    with ZipFile(BytesIO(data)) as archive:
        assert archive.namelist() == [row["filename"].removesuffix(".3mf") for row in rows]
        for n, name in enumerate(archive.namelist(), 1):
            assert archive.read(name) == CODE + f"; plate {n}".encode()
    assert maker.post(f"{PRINT}/slice", request) == batch
    assert len(engine.runs) == 5
    assert ask(path + "&format=other")[0] == 422
    assert ask(path + "&job=" + rows[0]["job"])[0] == 422
    assert ask(f"{PRINT}/download?batch=../missing")[0] == 404
    for _ in range(4):
        sliced(maker)
    assert ask(path)[0] == 404
    assert ask(f"{PRINT}?thumbnail={rows[0]['job']}")[0] == 404
    assert all(not file.exists() for file in engine.files[:5])
    with pytest.raises(MakerError, match="expired"):
        maker.post(f"{PRINT}/status", ticket)


@pytest.mark.parametrize("cause", ["stop_at", "change_at", "wrong_profile_at", "error_at", "invalid_at"])
def test_batch_failure_discards_earlier_plates_and_identifies_the_failure(maker: Maker, engine: Plates, cause: str) -> None:
    setattr(engine, cause, 2)
    request = request_for(maker)
    ticket = maker.post(f"{PRINT}/slice", {**request, "background": True})
    until(lambda: not maker.slicing.jobs.busy)
    status = maker.post(f"{PRINT}/status", ticket)
    assert status["state"] == "failed" and "Plate 2 of 5" in status["error"]["message"]
    assert "private diagnostic" not in status["error"]["message"]
    assert len(engine.runs) == 2 and all(not file.exists() for file in engine.files)
    assert not maker.slicing.jobs.busy
    assert maker.slicing.outputs.previous(request) is None


@pytest.mark.parametrize("cause", ["file", "printer"])
def test_no_partial_or_stale_download(ask: Ask, maker: Maker, engine: Plates, cause: str) -> None:
    batch = maker.post(f"{PRINT}/slice", request_for(maker, 2))
    if cause == "file":
        design = maker.designs.open(batch["files"][0]["design"])
        (design.folder / "1" / "part.stl").write_bytes(b"changed")
    elif cause == "printer":
        maker.post("/api/printer", {"name": MINI})
    path = f"{PRINT}/download?batch={batch['batch']}"
    for suffix in ("", "&format=gcode"):
        code, data = ask(path + suffix)
        assert code in (404, 409, 422) and "error" in data


def test_batch_is_published_only_after_the_last_check(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    request = request_for(maker, 2)
    monkeypatch.setattr(engine, "close", lambda: maker.post("/api/printer", {"name": MINI}))
    with pytest.raises(MakerError, match="printer changed"):
        maker.post(f"{PRINT}/slice", request)
    assert maker.slicing.outputs.previous(request) is None


def test_batch_requests_are_native_only_and_cannot_also_select_a_plate(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    data = request_for(maker, 2)
    for endpoint, invalid in (("slice", {"plate": 1}), ("slice", {"all_plates": 1}), ("plates", {}), ("advice", {})):
        with pytest.raises(MakerError):
            maker.post(f"{PRINT}/{endpoint}", {**data, **invalid})
    monkeypatch.setattr(maker.slicers, "open", lambda *args: pytest.fail("A plugin was opened"))
    with pytest.raises(MakerError, match="installed slicer"):
        maker.post(f"{PRINT}/slice", {**data, "slicer": "an external plugin"})
    assert not engine.runs


def test_one_final_review_for_all_plates_excludes_plate_names_and_rejects_stale_results(
        maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from open_maker.turn import Turn

    batch = maker.post(f"{PRINT}/slice", request_for(maker, 2))
    calls = []
    maker.settings.set(ai="api-key", api_key="test-only")

    def review(turn: Turn, *, identity: tuple) -> str:
        assert identity[0] == "api-key"
        assert "Panel" not in turn.message and "Tall box" not in turn.message and "G1 " not in turn.message
        plates = json.loads(turn.message)["plates"]
        assert [p["plate"] for p in plates] == [1, 2]
        assert all(p["requested"] == {"wall_loops": 4, "supports": False} and p["readback"]["layers"] == 2 for p in plates)
        calls.append(plates)
        if len(calls) == 2:
            maker.post("/api/printer", {"name": MINI})
        return '{"note":"Review the missing settings on both plates."}'

    monkeypatch.setattr(maker.ais, "advise", review)
    request = {"batch": batch["batch"], "advice_provider": "api-key"}
    assert maker.post(f"{PRINT}/advice", request)["note"] == "Review the missing settings on both plates."
    with pytest.raises(MakerError) as stale:
        maker.post(f"{PRINT}/advice", request)
    assert stale.value.code == "slicing_changed"
    assert len(calls) == len(engine.runs) == 2


def test_combined_slice_survives_restart_and_failed_replacement(maker: Maker, engine: Plates) -> None:
    request = request_for(maker, 2)
    batch = maker.post(f"{PRINT}/slice", request)
    folder = maker.designs.open(request["design"]).folder / "1"
    saved = folder / "sliced.gcode.3mf"
    data = saved.read_bytes()
    with ZipFile(saved) as parts:
        assert all(parts.read(f"Metadata/plate_{i}.gcode") for i in (1, 2))
    maker.slicing.outputs = Artifacts()
    maker.slicing._last_slice = None  # A restart also forgets the plate checks.
    restore = {"design": request["design"], "number": 1, "saved": batch["saved"]}
    again = maker.post(f"{PRINT}/status", restore)["result"]
    assert [maker.slicing.read(file["job"]) for file in again["files"]] == engine.produced
    assert len(engine.runs) == 2
    engine.stop_at = 4
    with pytest.raises(MakerError):
        maker.post(f"{PRINT}/slice", {**request, "brim": False})
    assert saved.read_bytes() == data
    assert len(maker.post(f"{PRINT}/status", restore)["result"]["files"]) == 2


@pytest.mark.parametrize("failed", ["latest.json", "sliced.gcode.3mf"])
def test_failed_save_keeps_the_previous_batch_and_allows_retry(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch, failed: str) -> None:
    from open_maker.printing import saved

    request = request_for(maker, 2)
    first = maker.post(f"{PRINT}/slice", request)
    target = maker.designs.open(request["design"]).folder / "1/sliced.gcode.3mf"
    before = target.read_bytes()
    cache = maker.settings.folder / "slices"
    originals = set(cache.rglob("*.3mf"))
    put = saved.put

    def interrupted(path: Path, content: bytes, mode: int = 0o666) -> None:
        if path.name == failed:
            raise OSError("Cannot save")
        put(path, content, mode)

    updated = {**request, "process": {"wall_loops": 2}}
    with monkeypatch.context() as patch:
        patch.setattr(saved, "put", interrupted)
        assert maker.post(f"{PRINT}/slice", updated)["saved"] is False
    assert target.read_bytes() == before
    assert set(cache.rglob("*.3mf")) == originals
    restore = {"design": request["design"], "number": 1, "saved": first["saved"]}
    assert len(maker.post(f"{PRINT}/status", restore)["result"]["files"]) == 2
    assert maker.post(f"{PRINT}/slice", updated)["saved"]
    assert target.read_bytes() != before


def test_batch_recovers_if_the_last_receipt_write_fails(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printing import saved

    request = request_for(maker, 2)
    put = saved.put

    def interrupted(path: Path, content: bytes, mode: int = 0o666) -> None:
        if path.name == "latest.json" and "pending" not in json.loads(content):
            raise OSError("Cannot compact")
        put(path, content, mode)

    with monkeypatch.context() as patch:
        patch.setattr(saved, "put", interrupted)
        result = maker.post(f"{PRINT}/slice", request)
    assert result["saved"]
    restored = maker.post(f"{PRINT}/status", {"design": request["design"], "number": 1, "saved": result["saved"]})
    assert [maker.slicing.read(row["job"]) for row in restored["result"]["files"]] == engine.produced
    assert maker.post(f"{PRINT}/slice", dict(request, brim=False))["saved"]


def test_copy_has_its_own_slice_and_removing_it_keeps_the_original(maker: Maker, engine: Plates) -> None:
    request = request_for(maker, 2)
    first = maker.post(f"{PRINT}/slice", request)
    original = maker.designs.open(request["design"])
    cache = maker.settings.folder / "slices"
    originals = set(cache.rglob("*"))
    assert len(list(cache.rglob("*.3mf"))) == 2
    copy = maker.designs.duplicate(original)
    target = copy.folder / "1/sliced.gcode.3mf"
    assert not target.exists()
    second = maker.post(f"{PRINT}/slice", dict(request, design=copy.id, brim=False))
    assert second["saved"] and target.exists()
    key = maker.designs.delete(copy)
    assert maker.designs.bring_back(key) == copy.id
    for design, batch in [(copy, second), (original, first)]:
        assert maker.post(f"{PRINT}/status", {"design": design.id, "number": 1, "saved": batch["saved"]})["state"] == "done"
    key = maker.designs.delete(maker.designs.open(copy.id))
    maker.designs.remove(key)
    assert set(cache.rglob("*")) == originals
    assert (original.folder / "1/sliced.gcode.3mf").exists()


def test_copy_keeps_an_externally_edited_file(maker: Maker, engine: Plates) -> None:
    request = request_for(maker, 2)
    maker.post(f"{PRINT}/slice", request)
    original = maker.designs.open(request["design"])
    (original.folder / "1/sliced.gcode.3mf").write_bytes(b"mine")
    copy = maker.designs.duplicate(original)
    assert (copy.folder / "1/sliced.gcode.3mf").read_bytes() == b"mine"


@pytest.mark.parametrize("batch", [True, False])
def test_only_the_last_successful_slice_keeps_private_plates(maker: Maker, engine: Plates, batch: bool) -> None:
    first = request_for(maker, 2)
    design = maker.designs.open(first["design"])
    saved = maker.post(f"{PRINT}/slice", first)["saved"]
    cache = maker.settings.folder / "slices"
    original = set(cache.rglob("*.3mf"))
    printable = design.folder / "1/sliced.gcode.3mf"
    before = printable.read_bytes()
    second = second_version(maker, first)
    if not batch:
        del second["all_plates"]
        second["plate"] = 1
    target = design.folder / "2/sliced.gcode.3mf"
    target.write_bytes(b"mine")
    assert maker.post(f"{PRINT}/slice", second)["saved"] is False
    assert set(cache.rglob("*.3mf")) == original
    target.unlink()
    assert maker.post(f"{PRINT}/slice", second)["saved"]
    assert len(list(cache.rglob("*.3mf"))) == (2 if batch else 0)
    assert not any(path.exists() for path in original)
    assert printable.read_bytes() == before
    assert not (maker.designs.duplicate(design).folder / "1/sliced.gcode.3mf").exists()

    maker.designs.show(design, 1)
    with pytest.raises(MakerError, match="latest slice") as expired:
        maker.post(f"{PRINT}/status", {"design": design.id, "number": 1, "saved": saved})
    assert expired.value.code == "saved_slice_changed"
    # The same jobs may still be in memory. Saving them again must put the plates back.
    assert maker.post(f"{PRINT}/slice", first)["saved"]
    assert set(cache.rglob("*.3mf")) == original
    assert target.exists()
    assert maker.post(f"{PRINT}/slice", dict(first, brim=False))["saved"]
    assert printable.read_bytes() != before


def test_startup_removes_orphans_and_keeps_the_last_slice_even_in_trash(maker: Maker, engine: Plates, tmp_path: Path) -> None:
    cache = maker.settings.folder / "slices"
    first = request_for(maker, 2)
    design = maker.designs.open(first["design"])
    second = second_version(maker, first)
    assert maker.post(f"{PRINT}/slice", second)["saved"]
    (older,) = cache.iterdir()
    backup = tmp_path / "old-batch"
    shutil.copytree(older, backup)
    maker.designs.show(design, 1)
    assert maker.post(f"{PRINT}/slice", first)["saved"]
    # Recreate the two full receipts left by earlier releases.
    shutil.copytree(backup, older, dirs_exist_ok=True)
    os.utime(older / "latest.json", (1, 1))
    trash = request_for(maker, 2)
    assert maker.post(f"{PRINT}/slice", trash)["saved"]
    maker.designs.delete(maker.designs.open(trash["design"]))
    wanted = set(cache.rglob("*.3mf")) - set(older.glob("*.3mf"))
    assert len(wanted) == 4
    stray = next(iter(wanted)).with_name("a" * 64 + ".3mf")
    stray.write_bytes(b"interrupted save")
    gone = request_for(maker, 2)
    assert maker.post(f"{PRINT}/slice", gone)["saved"]
    maker.designs.open(gone["design"]).folder.rename(tmp_path / "moved-away")
    restarted = Maker(maker.designs.folder, maker.settings.folder)
    try:
        assert set(cache.rglob("*.3mf")) == wanted
        assert len(list(cache.iterdir())) == 4  # the receipt of the one that was moved away stays: it may come back
        assert (design.folder / "2/sliced.gcode.3mf").is_file()
        assert (older / "latest.json").is_file()
        SavedSlice.sweep(restarted.settings.folder, restarted.designs)
        assert set(cache.rglob("*.3mf")) == wanted
    finally:
        restarted.folder.close()
        restarted.slicing.close()
        restarted.engine.close()


def test_sweep_waits_for_a_missing_drive(maker: Maker, engine: Plates, tmp_path: Path) -> None:
    drive = tmp_path / "Drive"
    drive.mkdir()
    root = maker.roots.add(str(drive))["root"]
    request = request_for(maker, 2)
    assert maker.post(f"{PRINT}/slice", request)["saved"]
    maker.post("/api/folders/put", {"designs": [request["design"]], "root": root, "path": ""})
    drive.rename(tmp_path / "offline")
    SavedSlice.sweep(maker.settings.folder, maker.designs)
    assert len(list((maker.settings.folder / "slices").rglob("*.3mf"))) == 2


def test_temporary_design_folder_does_not_clear_the_usual_one(maker: Maker, engine: Plates, tmp_path: Path) -> None:
    assert maker.post(f"{PRINT}/slice", request_for(maker, 2))["saved"]
    maker.settings.set(designs={"folder": str(maker.designs.folder)})
    other = tmp_path / "other"
    other.mkdir()
    temporary = Maker(other, maker.settings.folder)
    try:
        assert len(list((maker.settings.folder / "slices").rglob("*.3mf"))) == 2
    finally:
        temporary.folder.close()
        temporary.slicing.close()
        temporary.engine.close()


def test_a_file_that_is_too_large_to_compare_is_still_a_file(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(toolpaths, "MAX_BYTES", 300)
    made = sliced(maker)
    assert made["saved"] and made["readback"]["status"] == "incomplete" and made["readback"]["issues"] == ["too_large"]
    with maker.slicing.download(made["job"], gcode=True) as (name, file, _):
        assert name.endswith(".gcode") and CODE in file.read()
    with pytest.raises(MakerError, match="too large to preview"):
        maker.slicing.preview(made["job"], None)


@pytest.mark.parametrize("damage", ["{", "[]", '{"archive": true}'])
def test_after_a_damaged_receipt_slices_are_saved_again(maker: Maker, engine: Plates, damage: str) -> None:
    first = sliced(maker)
    folder, = maker.designs.folder.glob("*/1")
    saved, (receipt,) = (folder / "sliced.gcode.3mf").read_bytes(), maker.settings.folder.glob("slices/*/latest.json")
    receipt.write_text(damage, encoding="utf-8")
    again = maker.post(f"{PRINT}/slice", {"design": first["design"], "number": 1, "process": {"wall_loops": 5}})
    assert again["saved"] and (folder / "sliced.gcode.3mf").read_bytes() != saved
    kept, = folder.glob("sliced.before-*.gcode.3mf")  # nobody can say any more whose that was
    assert kept.read_bytes() == saved
    assert maker.post(f"{PRINT}/status", {"design": first["design"], "number": 1, "saved": again["saved"]})["state"] == "done"


def test_sweep_leaves_unrelated_files_and_damaged_receipts_alone(maker: Maker, engine: Plates) -> None:
    assert maker.post(f"{PRINT}/slice", request_for(maker, 2))["saved"]
    cache = maker.settings.folder / "slices"
    (slot,) = cache.iterdir()
    receipt = slot / "latest.json"
    broken = json.dumps({**json.loads(receipt.read_bytes()), "setup": None})
    receipt.write_text(broken)
    orphan = cache / ("a" * 64)
    orphan.mkdir()
    (orphan / "mine.3mf").write_bytes(b"mine")
    (orphan / ("b" * 64 + ".3mf")).write_bytes(b"interrupted")
    SavedSlice.sweep(maker.settings.folder, maker.designs)
    assert receipt.read_text() == broken
    assert len(list(slot.glob("*.3mf"))) == 2
    assert list(orphan.iterdir()) == [orphan / "mine.3mf"]


def test_a_single_plate_has_no_copies_so_its_review_stays(maker: Maker, engine: Plates) -> None:
    first = dict(request_for(maker, 2), plate=1)
    del first["all_plates"]
    design = maker.designs.open(first["design"])
    saved = maker.post(f"{PRINT}/slice", first)["saved"]
    assert maker.post(f"{PRINT}/slice", second_version(maker, first))["saved"]
    SavedSlice.sweep(maker.settings.folder, maker.designs)
    maker.designs.show(design, 1)
    assert maker.post(f"{PRINT}/status", {"design": design.id, "number": 1, "saved": saved})["state"] == "done"


@pytest.mark.parametrize("interrupted", [False, True])
def test_a_folder_that_comes_back_can_be_sliced_again(maker: Maker, engine: Plates, tmp_path: Path, interrupted: bool) -> None:
    drive = tmp_path / "Drive"
    drive.mkdir()
    root = maker.roots.add(str(drive))["root"]
    request = request_for(maker, 2)
    maker.post("/api/folders/put", {"designs": [request["design"]], "root": root, "path": ""})
    saved = maker.post(f"{PRINT}/slice", request)["saved"]
    (receipt,) = (maker.settings.folder / "slices").rglob("latest.json")
    if interrupted:
        receipt.write_text(json.dumps({"previous": {}, "pending": json.loads(receipt.read_bytes())}))
    maker.roots.remove(root)
    SavedSlice.sweep(maker.settings.folder, maker.designs)
    assert not list(receipt.parent.glob("*.3mf"))
    maker.roots.add(str(drive))
    with pytest.raises(MakerError, match="latest slice"):
        maker.post(f"{PRINT}/status", {"design": request["design"], "number": 1, "saved": saved})
    assert maker.post(f"{PRINT}/slice", dict(request, brim=False))["saved"]


@pytest.mark.parametrize("shut", ["Kitchen", "the design", ".deleted"])
def test_sweep_waits_for_a_folder_that_cannot_be_read(maker: Maker, engine: Plates, monkeypatch: pytest.MonkeyPatch, shut: str) -> None:
    request = request_for(maker, 2)
    assert maker.post(f"{PRINT}/slice", request)["saved"]
    design = maker.designs.open(request["design"])
    if shut == "Kitchen":
        (maker.designs.folder / shut).mkdir()
        design.folder.rename(maker.designs.folder / shut / design.folder.name)
    elif shut == ".deleted":
        maker.designs.delete(design)
    closed = design.folder if shut == "the design" else maker.designs.folder / shut
    read = Path.iterdir

    def iterdir(path: Path) -> object:
        if path == closed:
            raise PermissionError(path)
        return read(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "iterdir", iterdir)
        SavedSlice.sweep(maker.settings.folder, maker.designs)
    assert len(list((maker.settings.folder / "slices").rglob("*.3mf"))) == 2

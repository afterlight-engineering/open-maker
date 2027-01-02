"""A preview and both download formats come from the reviewed job."""

from __future__ import annotations

import threading
import time
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from conftest import Ask, lead
from test_designs import box_of
from test_local_slicing import Local
from test_plugins import until
from test_printers import A1, MINI, a_block

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.printing import plates
from open_maker.printing.jobs import Artifacts
from open_maker.printing.registry import Registry
from open_maker.server import Maker

PRINT = "/api/printing"
CODE = b"""G90
M83
G1 X10 Y20
; CHANGE_LAYER
; Z_HEIGHT: 0.2
G1 Z0.2
; FEATURE: Outer wall
G1 X20 Y20 E0.3
G1 Y25
; CHANGE_LAYER
; Z_HEIGHT: 0.4
G1 Z0.4
; FEATURE: Sparse infill
G1 X25 E0.2
; MACHINE_END_GCODE_START
G1 X200 Y200 E3
"""


def packed(count: int = 1) -> bytes:
    data = BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as archive:
        for plate in range(count):
            archive.writestr(f"Metadata/plate_{plate + 1}.gcode", CODE)
        archive.writestr("Metadata/settings.config", "Keep this unchanged.")
    return data.getvalue()


class Review(Local):
    output = CODE
    name = "out.gcode"

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict:
        row = super().slice(files, settings, supports, brim)
        files[0].with_name(self.name).write_bytes(self.output)
        return {**row, "file": self.name, "layers": 2}


@pytest.fixture
def engine(maker: Maker) -> Review:
    local = Review()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: local})
    maker.post("/api/printer", {"name": A1})
    return local


def sliced(maker: Maker) -> dict:
    return maker.post(f"{PRINT}/slice", {"design": a_block(maker, 25, 15, 10).id, "number": 1})


def test_a_slice_waits_for_whoever_only_looks_at_the_slicer(maker: Maker, engine: Review) -> None:
    """Another window that opens Prepare asks for its version, outside the queue."""

    entered, go = threading.Event(), threading.Event()
    here = engine.here

    def slowly() -> dict:
        entered.set()
        assert go.wait(8)
        return here()

    request = {"design": a_block(maker, 25, 15, 10).id, "number": 1, "background": True}
    engine.here = slowly
    looks = threading.Thread(target=maker.post, args=(f"{PRINT}/open", {"slicer": "OrcaSlicer"}), daemon=True)
    looks.start()
    assert entered.wait(5)
    ticket = maker.post(f"{PRINT}/slice", request)
    time.sleep(0.3)
    assert maker.post(f"{PRINT}/status", ticket)["state"] == "running"
    with pytest.raises(MakerError, match="busy"):  # who looks doesn't wait, and the page asks again
        maker.post(f"{PRINT}/open", {"slicer": "OrcaSlicer"})
    go.set()
    until(lambda: not maker.slicing.jobs.busy)
    assert maker.post(f"{PRINT}/status", ticket)["state"] == "done"


def test_a_slice_that_was_left_ends_and_never_replaces_the_saved_file(maker: Maker, engine: Review) -> None:
    good = sliced(maker)
    request = {"design": next(iter(maker.designs.all()))["id"], "number": 1}
    engine.release.clear()
    left = maker.post(f"{PRINT}/slice", {**request, "process": {"wall_loops": 5}, "background": True})
    until(lambda: len(engine.runs) == 2)
    waits = maker.post(f"{PRINT}/slice", {**request, "process": {"wall_loops": 6}, "background": True})
    maker.post(f"{PRINT}/leave", waits)
    begun = time.monotonic()
    maker.post(f"{PRINT}/leave", left)
    until(lambda: not maker.slicing.jobs.busy)
    assert time.monotonic() - begun < 3 and len(engine.runs) == 2  # the one that waited never began
    assert maker.post(f"{PRINT}/status", left)["state"] == "failed"
    with pytest.raises(MakerError, match="no longer"):
        maker.post(f"{PRINT}/status", waits)
    assert maker.post(f"{PRINT}/status", {**request, "saved": good["saved"]})["state"] == "done"
    for nothing in ({}, {"ticket": "unknown"}, {"ticket": ["x"]}, left):
        assert maker.post(f"{PRINT}/leave", nothing) == {}


@pytest.mark.parametrize("archive", [True, False])
def test_review_retains_the_exact_slice_and_reads_one_layer(ask: Ask, maker: Maker, engine: Review, archive: bool) -> None:
    if archive:
        engine.output, engine.name = packed(), "out.gcode.3mf"
    row = sliced(maker)
    assert row["filename"] == ("Block-v1.gcode.3mf" if archive else "Block-v1.gcode")
    download = f"{PRINT}/download?job={row['job']}"
    preview = f"{PRINT}?preview={row['job']}"
    assert ask(download) == (200, engine.output)
    assert ask(download + "&format=gcode") == (200, CODE)
    status, result = ask(preview)
    assert status == 200
    layers = [
        {"height": 0.2, "paths": {"Outer wall": [10, 20, 0.2, 20, 20, 0.2], "Travel": [20, 20, 0.2, 20, 25, 0.2]},
         "moves": [["Outer wall", 1], ["Travel", 1]]},
        {"height": 0.4, "paths": {"Sparse infill": [20, 25, 0.4, 25, 25, 0.4]}, "moves": [["Sparse infill", 1]]},
    ]
    assert result["data"] == {"layers": layers, "endings": [
        {"count": 2, "moves": [[1, 8, "G1 X20 Y20 E0.3"], [2, 9, "G1 Y25"]]},
        {"count": 1, "moves": [[1, 14, "G1 X25 E0.2"]]},
    ]}
    assert ask(preview + "&layer=2")[1]["data"] == {"layers": layers[1:], "commands": [[1, 14, "G1 X25 E0.2"]]}
    for bad in ("&layer=3", "&layer=0", "&layer=", "&preview=second", "&path=x"):
        assert ask(preview + bad)[0] == 422
    for bad in ("&format=other", "&job=second", "&format=", "&file=x"):
        assert ask(download + bad)[0] == 422
    for path in (f"{PRINT}?preview=../file.gcode", f"{PRINT}/download?job=../file.gcode"):
        assert ask(path)[0] == 404
    assert len(engine.runs) == 1


def test_refresh_reuses_layout_until_the_inputs_change(maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 25, 15, 10)
    request = {"design": design.id, "number": 1}
    layout = maker.post(f"{PRINT}/plates", request)
    first = maker.post(f"{PRINT}/slice", {**request, "background": False})
    restore = {**request, "saved": first["saved"]}
    plan = plates.plan
    calls = []

    def watch(*args, **kwargs):
        calls.append(kwargs)
        return plan(*args, **kwargs)

    monkeypatch.setattr(plates, "plan", watch)
    assert maker.post(f"{PRINT}/status", restore)["state"] == "done"
    assert maker.post(f"{PRINT}/plates", request) == layout
    assert not calls
    move = {"name": design.title, "plate": 1, "x": 50, "y": 60}
    shifted = maker.post(f"{PRINT}/plates", {**request, "layout": [move]})
    assert shifted["arrangement"] != layout["arrangement"] and len(calls) == 1
    engine.revision_id = "changed"
    with pytest.raises(MakerError, match="saved slice"):
        maker.post(f"{PRINT}/status", restore)
    assert len(calls) == 2
    engine.revision_id = "abc"
    (design.folder / "1" / "part.stl").write_bytes(binary_stl(box_of((0, 0, 0), (20, 20, 20))))
    with pytest.raises(MakerError, match="saved slice"):
        maker.post(f"{PRINT}/status", restore)
    assert len(calls) == 3 and len(engine.runs) == 1


def test_reopening_identical_bytes_reuses_only_the_overview(ask: Ask, maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    row = sliced(maker)
    preview = f"{PRINT}?preview="
    original = ask(preview + row["job"])
    assert original[0] == 200
    request = {"design": row["design"], "number": row["number"]}
    reopened = maker.post(f"{PRINT}/status", {**request, "saved": row["saved"]})["result"]
    read = maker.slicing._preview.read
    calls = []

    def watch(*args):
        calls.append(args[-1])
        return read(*args)

    monkeypatch.setattr(maker.slicing._preview, "read", watch)
    assert ask(preview + reopened["job"]) == original
    assert calls == []
    assert ask(preview + reopened["job"] + "&layer=1")[0] == 200
    engine.output = CODE.replace(b"Outer wall", b"Inner wall")
    other = maker.post(f"{PRINT}/slice", {**request, "supports": True})
    assert ask(preview + other["job"])[1]["data"] != original[1]["data"]
    assert calls == ["1", None]


def test_an_ambiguous_archive_never_becomes_a_review(maker: Maker, engine: Review) -> None:

    engine.output, engine.name = packed(2), "out.gcode.3mf"
    with pytest.raises(MakerError) as failure:
        sliced(maker)
    assert failure.value.code == "preview_format"


@pytest.mark.parametrize("change", ["file", "printer", "version"])
def test_review_rejects_an_outdated_job(ask: Ask, maker: Maker, engine: Review, change: str) -> None:
    row = sliced(maker)
    job = row["job"]
    if change == "file":
        (maker.designs.open(row["design"]).folder / "1" / "part.stl").write_bytes(binary_stl(box_of((0, 0, 0), (20, 20, 20))))
    elif change == "printer":
        maker.post("/api/printer", {"name": MINI})
    else:
        design = maker.designs.open(row["design"])
        mesh = box_of((0, 0, 0), (20, 20, 20))
        maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "Again")
    for path in (f"{PRINT}?preview={job}", f"{PRINT}/download?job={job}"):
        assert ask(path)[0] in (404, 409)


def test_a_slow_download_outlives_eviction_without_blocking_slicing(ask: Ask, maker: Maker, engine: Review) -> None:
    job = sliced(maker)["job"]
    with maker.slicing.download(job) as (name, stream, size):
        for _ in range(4):
            sliced(maker)
        assert ask(f"{PRINT}/download?job={job}")[0] == 404
        assert name == "Block-v1.gcode" and size == len(CODE) and stream.read() == CODE
    assert stream.closed


def test_hosted_cannot_read_a_retained_file(ask: Ask, maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    job = sliced(maker)["job"]
    monkeypatch.setenv("OPEN_MAKER_HOSTED", "1")
    for path in (f"{PRINT}?preview={job}", f"{PRINT}/download?job={job}"):
        status, reply = ask(path)
        assert status == 404 and reply["error"]["code"] == "not_here"


def test_only_builtins_have_the_native_flag(ask: Ask, engine: Review) -> None:
    assert ask(PRINT)[1]["data"]["slicers"] == [{"id": "OrcaSlicer", "allowed": True, "native": True}]


def test_installed_model_names_stay_out_of_advice(maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printers import printer
    from open_maker.printing import advice, slicers

    monkeypatch.setattr(printer, "chosen", lambda *args, for_slice=False: {"name": "My custom model", "kind": "filament", "size": [256, 256, 256]})
    monkeypatch.setattr(maker.ais, "advice_identity", lambda: "test")
    monkeypatch.setattr(slicers, "Native", Review)
    monkeypatch.setattr(engine, "base", lambda *_: {}, raising=False)
    monkeypatch.setattr(advice, "suggest", lambda maker, design, version, model, *args, **kwargs: {"model": model})
    result = maker.post(f"{PRINT}/advice", {"design": a_block(maker, 25, 15, 10).id, "number": 1})
    assert result["model"] == ""


def test_download_names_the_selected_plate_and_streams_only_the_gcode(server, maker: Maker, engine: Review) -> None:
    from test_let_in import knock
    from test_parts import Part, kept_in

    engine.output, engine.name = packed(), "out.3mf"
    design = kept_in(maker, (Part("Base", box_of((0, 0, 0), (180, 180, 5))), Part("Top", box_of((0, 0, 5), (180, 180, 10)))))
    row = maker.post(f"{PRINT}/slice", {"design": design.id, "number": 1, "plate": 2})
    assert row["filename"].endswith("-v1-plate-2.gcode.3mf")
    reply = knock(server, f"{PRINT}/download?job={row['job']}&format=gcode", Cookie=server.cookie)
    assert reply.status == 200 and reply.said == CODE
    assert reply.getheader("Content-Disposition") == f'attachment; filename="{row["filename"].removesuffix(".3mf")}"'
    assert reply.getheader("Cache-Control") == "no-store"


def test_a_design_changed_during_preview_is_rejected(ask: Ask, maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    job = sliced(maker)["job"]
    read = maker.slicing._preview.read

    def changed(data: bytes, name: str, key: str, layer: str | None):
        result = read(data, name, key, layer)
        maker.post("/api/printer", {"name": MINI})
        return result

    monkeypatch.setattr(maker.slicing._preview, "read", changed)
    assert ask(f"{PRINT}?preview={job}")[0] in (404, 409)


def test_repainting_another_plate_refreshes_the_review_even_with_identical_slice_input(maker: Maker, engine: Review) -> None:
    from test_parts import Part, kept_in

    design = kept_in(maker, (Part("Base", box_of((0, 0, 0), (180, 180, 5))), Part("Top", box_of((0, 0, 5), (180, 180, 10)))))
    request = {"design": design.id, "number": 1, "plate": 1}
    first = maker.post(f"{PRINT}/slice", request)
    other = "Top" if first["parts"] == ["Base"] else "Base"
    design.dressed[other] = {"maker": "", "line": "PLA", "name": "Sky", "hexes": ["#1234ef"]}
    fresh = maker.post(f"{PRINT}/slice", request)
    assert fresh["job"] != first["job"]
    assert len(engine.runs) == 2 and engine.runs[0] == engine.runs[1]
    assert maker.slicing.preview(fresh["job"], None)["layers"]
    with maker.slicing.download(fresh["job"]) as (_, stream, _):
        assert stream.read() == CODE
    assert maker.post(f"{PRINT}/slice", request)["job"] == fresh["job"]


def test_completed_ticket_stops_reporting_a_stale_review(maker: Maker, engine: Review) -> None:
    from test_plugins import until


    ticket = maker.post(f"{PRINT}/slice", {"design": a_block(maker, 25, 15, 10).id, "number": 1, "background": True})
    until(lambda: not maker.slicing.jobs.busy)
    assert maker.post(f"{PRINT}/status", ticket)["state"] == "done"
    maker.post("/api/printer", {"name": MINI})
    with pytest.raises(MakerError) as error:
        maker.post(f"{PRINT}/status", ticket)
    assert error.value.code == "slicing_changed"


def test_open_maker_checks_settings_and_reviews_the_slice(maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printing import slicers
    from open_maker.printing.slicers.settings import Presets

    maker.settings.set(ai="open-maker")
    maker.ais.ours.safe.write("omapp_" + "a" * 43)
    engine.output, engine.name = packed(), "out.gcode.3mf"
    row = sliced(maker)
    monkeypatch.setattr(slicers, "Native", Review)
    monkeypatch.setattr(engine, "base", lambda *args: Presets({"nozzle_diameter": ["0.4"]}, {}, ({"filament_type": ["PLA"]},)), raising=False)
    replies = iter(['{"use":"every_day","reason":"Standard layers."}', '{"note":"Check wall count."}'])
    session = maker.ais.ours.for_message()
    monkeypatch.setattr(session, "work", lambda turn, how: turn.text(next(replies)))
    monkeypatch.setattr(session.left, "ask", lambda headers: ("", 1))
    for request, field in (({"design": row["design"], "number": 1}, "use"), ({"job": row["job"]}, "note")):
        for wrong in ({"advice_provider": "api-key"}, {"advice_provider": "open-maker", "confirm_cli": "old"}):
            with pytest.raises(MakerError) as error:
                maker.post(f"{PRINT}/advice", {**request, **wrong})
            assert error.value.code == "slicing_advice_changed"
        assert field in maker.post(f"{PRINT}/advice", {**request, "advice_provider": "open-maker"})


def test_final_advice_uses_the_retained_file_and_one_fresh_cli_confirmation(
        maker: Maker, engine: Review, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from open_maker.turn import Turn

    engine.output, engine.name = packed(), "out.gcode.3mf"
    row = sliced(maker)
    assert row["readback"]["layers"] == 2
    assert row["readback"]["status"] == "incomplete"
    calls = []

    def advise(turn: Turn, *, identity: tuple) -> str:
        assert identity[0] == "codex" and not turn.tools and not turn.watched
        assert "G1 " not in turn.message and row["job"] not in turn.message and "Block" not in turn.message
        facts = json.loads(turn.message)["plates"][0]
        assert facts["readback"] == row["readback"] and facts["expected_layers"] == 2
        calls.append(facts)
        return '{"note":"Check the missing wall count in the slicer."}'

    monkeypatch.setattr(maker.ais, "advice_identity", lambda: ("codex", None, None))
    monkeypatch.setattr(maker.ais, "advise", advise)
    request = {"job": row["job"], "advice_provider": "codex"}
    with pytest.raises(MakerError) as first:
        maker.post(f"{PRINT}/advice", request)
    assert first.value.code == "confirm_advice" and first.value.fields and not calls
    confirmed = {**request, "confirm_cli": first.value.fields["confirm_cli"]}
    assert maker.post(f"{PRINT}/advice", confirmed) == {"note": "Check the missing wall count in the slicer."}
    for wrong in (confirmed, {**confirmed, "readback": {}}, {**confirmed, "background": True},
                  {**confirmed, "advice_provider": "claude-code"}, {**confirmed, "job": "gone"}):
        with pytest.raises(MakerError):
            maker.post(f"{PRINT}/advice", wrong)
    assert len(calls) == len(engine.runs) == 1


@pytest.mark.parametrize("archive", [True, False])
def test_latest_slice_reopens_without_running_the_engine(maker: Maker, engine: Review, archive: bool) -> None:
    if archive:
        engine.output, engine.name = packed(), "out.gcode.3mf"
    design = a_block(maker, 25, 15, 10)
    request = {"design": design.id, "number": 1}
    first = maker.post(f"{PRINT}/slice", request)
    file = design.folder / "1" / ("sliced.gcode.3mf" if archive else "sliced.gcode")
    assert file.read_bytes() == engine.output
    maker.slicing.outputs = Artifacts()
    maker.slicing._last_slice = None
    restore = {**request, "saved": first["saved"]}
    again = maker.post(f"{PRINT}/status", restore)["result"]
    assert maker.slicing.read(again["job"]) == engine.output
    assert again["job"] != first["job"]
    engine.revision_id = "changed"
    with pytest.raises(MakerError):
        maker.post(f"{PRINT}/status", restore)
    engine.revision_id = "abc"
    file.write_bytes(b"unexpected file")
    with pytest.raises(MakerError):
        maker.post(f"{PRINT}/status", restore)
    assert len(engine.runs) == 1


def test_reopen_when_the_project_root_uses_a_path_alias(maker: Maker, engine: Review, tmp_path: Path) -> None:
    design = a_block(maker, 25, 15, 10)
    alias = tmp_path / "linked-root"
    lead(alias, tmp_path)
    maker.designs.folder = alias / "designs"
    design.folder = maker.designs.folder / design.id
    request = {"design": design.id, "number": 1}
    first = maker.post(f"{PRINT}/slice", request)
    maker.slicing.outputs = Artifacts()
    again = maker.post(f"{PRINT}/status", {**request, "saved": first["saved"]})["result"]
    assert maker.slicing.read(again["job"]) == engine.output
    assert len(engine.runs) == 1


def test_slice_cannot_replace_an_unrelated_file(maker: Maker, engine: Review) -> None:
    design = a_block(maker, 25, 15, 10)
    target = design.folder / "1" / "sliced.gcode"
    target.write_bytes(b"mine")
    result = maker.post(f"{PRINT}/slice", {"design": design.id, "number": 1})
    assert target.read_bytes() == b"mine"
    assert result["saved"] is False and maker.slicing.read(result["job"]) == CODE

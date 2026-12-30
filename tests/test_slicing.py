"""Local slicer profiles, estimates and the desktop entry point."""

from __future__ import annotations

import json
import sys
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
import test_api_key
from conftest import LEADS_OUT, Ask
from test_api_key import BEGINS, KEY
from test_designs import box_of
from test_parts import Part, kept_in
from test_plugins import allow, install, until
from test_printers import A1, a_block
from test_printing_routes import REVIEW_OWNER, mock_printing_plugins

from open_maker import ai
from open_maker.ai import api_key, models
from open_maker.engine.errors import MakerError
from open_maker.printing.slicers import bambu, placement
from open_maker.printing.slicers.settings import Presets, Profiles

if TYPE_CHECKING:
    from pathlib import Path

    from open_maker.server import Maker
    from open_maker.turn import Turn


local_api = test_api_key.stand


def saved(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def profiles(tmp_path: Path) -> Profiles:
    home, bundle = tmp_path / "BambuStudio", tmp_path / "profiles"
    saved(home / "BambuStudio.conf", {"app": {"curr_bed_type": "4"}, "presets": {"machine": "Test 0.4 nozzle", "process": "Standard", "filaments": ["Chosen PLA"]}})
    saved(bundle / "Vendor" / "machine" / "Test 0.4 nozzle.json", {"printer_model": A1, "nozzle_diameter": ["0.4"], "print_host": "private", "access_code": "private"})
    saved(bundle / "Vendor" / "process" / "Base.json", {"compatible_printers": ["Test 0.4 nozzle"], "wall_loops": "99", "post_process": ["private"], "bottom_shell_layers": "3"})
    saved(bundle / "Vendor" / "process" / "Standard.json", {"inherits": "Base"})
    saved(home / "user" / "someone" / "filament" / "base" / "Chosen PLA.json", {"inherits": "PLA Base", "nozzle_temperature": ["205"]})
    saved(bundle / "Vendor" / "filament" / "PLA Base.json", {"filament_type": ["PLA"], "nozzle_temperature": ["195"]})
    return Profiles(home, bundle)


def sliced(file: Path, xml: str | None = None, head: str | None = None) -> Path:
    info = '<config><header><header_item key="X-BBL-Client-Version" value="02.09.01.70"/></header><plate><metadata key="prediction" value="347"/><metadata key="weight" value="0.76"/><warning msg="overhang_needs_support"/></plate></config>'
    with zipfile.ZipFile(file, "w") as out:
        out.writestr("Metadata/slice_info.config", info if xml is None else xml)
        out.writestr("Metadata/plate_1.gcode", "; total layer number: 50\n" if head is None else head)
    return file


def test_profiles_use_the_slicers_selected_presets_and_keep_them_read_only(profiles: Profiles) -> None:
    before = {file: file.read_bytes() for root in profiles.roots for file in root.rglob("*.json")}
    for use, height, wall in (("looks", "0.12", "2"), ("every_day", "0.2", "2"), ("strong", "0.2", "4")):
        preset = profiles.selected(A1, use, True, True)
        assert preset.process["layer_height"] == height and preset.process["wall_loops"] == wall
        assert preset.process["enable_support"] == "1" and preset.process["support_type"] == "tree(auto)"
        assert preset.process["brim_type"] == "outer_only" and preset.process["brim_width"] == "5"
        assert preset.process["bottom_shell_layers"] == "3" and preset.process["curr_bed_type"] == "Textured PEI Plate"
        assert preset.filaments[0]["nozzle_temperature"] == ["205"]
        assert "private" not in repr(preset) and "inherits" not in repr(preset)
    assert all(file.read_bytes() == data for file, data in before.items())
    with pytest.raises(MakerError, match="same printer"):
        profiles.selected("Bambu Lab A1 mini", "every_day", False, False)


@pytest.mark.parametrize("parent", [*(name for name in LEADS_OUT if name), "Standard"])
def test_preset_inheritance_stays_in_the_profile_and_has_an_end(profiles: Profiles, parent: str) -> None:
    saved(profiles.roots[-1] / "process" / "Base.json", {"inherits": parent})
    with pytest.raises(MakerError):
        profiles.selected(A1, "every_day", False, False)


def test_orca_uses_numbered_filament_presets_and_its_own_plate_numbers(profiles: Profiles, tmp_path: Path) -> None:
    home = tmp_path / "OrcaSlicer"
    saved(home / "OrcaSlicer.conf", {"presets": {"machine": "Test 0.4 nozzle", "process": "Standard", "filament": "PLA Base", "filament_01": "PLA Base", "curr_bed_type": "5"}})
    preset = Profiles(home, profiles.roots[-1].parent).selected(A1, "every_day", False, False)
    assert preset.process["curr_bed_type"] == "Textured Cool Plate"
    assert [filament["name"] for filament in preset.filaments] == ["PLA Base", "PLA Base"]


def test_packed_orca_profiles_use_the_slicers_own_resolver(tmp_path: Path) -> None:
    home, bundle = tmp_path / "OrcaSlicer", tmp_path / "profiles"
    bundle.mkdir()
    packed = bundle / "BBL.opc"
    packed.write_bytes(b"the slicer reads this")
    model = {"vendor": "BBL", "model": "N2S", "nozzle_diameter": "0.4"}
    saved(home / "OrcaSlicer.conf", {"models": [model], "presets": {"machine": "Bambu Lab A1 0.4 nozzle", "process": "Standard", "filaments": ["Generic PLA @System"]}})
    saved(home / "user" / "default" / "process" / "Standard.json", {"inherits": "Default Standard", "bottom_shell_layers": "3"})
    preset = Profiles(home, bundle).selected(A1, "strong", True, False)
    assert preset.bundles == (packed,) and preset.models == (model,)
    assert preset.machine["inherits"] == "Bambu Lab A1 0.4 nozzle"
    assert preset.process["inherits"] == "Default Standard" and preset.process["bottom_shell_layers"] == "3"
    assert preset.process["wall_loops"] == "4" and preset.process["post_process"] == []
    assert preset.filaments[0]["inherits"] == "Generic PLA @System"


def test_measurements_read_bambu_metadata_and_orca_comments(tmp_path: Path) -> None:
    file = tmp_path / "sliced.3mf"
    assert bambu.measurements(sliced(file)) == {"seconds": 347, "layers": 50, "grams": 0.76, "version": "02.09.01.70", "warnings": ["overhang needs support"]}
    result = bambu.measurements(sliced(file, "<config><plate/></config>", "; estimated printing time (normal mode) = 2m 5s\n; total layers count = 31\n; filament used [g] = 1.1, 2.2\n"))
    assert (result["seconds"], result["layers"], result["grams"]) == (125, 31, pytest.approx(3.3))
    with pytest.raises(MakerError, match="couldn't read"):
        bambu.measurements(sliced(file, '<!DOCTYPE config [<!ENTITY bad "bad">]><config><plate/></config>'))


def test_slicing_stops_a_hung_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bambu, "LIMIT", 0.1)
    with pytest.raises(MakerError, match="was stopped"):
        bambu._slice([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, b"3MF", Presets({}, {}, ({},)), bambu.Running())


def test_closing_open_maker_stops_a_slicer_that_is_working(tmp_path: Path) -> None:
    running = bambu.Running()
    with ThreadPoolExecutor(max_workers=1) as jobs:
        result = jobs.submit(running.run, [sys.executable, "-c", "from pathlib import Path; import time; Path('ready').touch(); time.sleep(30)"], tmp_path)
        try:
            until((tmp_path / "ready").is_file)
        finally:
            running.close()
        assert result.result(timeout=5) != 0


def test_short_bridges_and_small_or_tall_feet() -> None:
    assert placement.options(box_of((0, 0, 0), (22, 22, 22))) == (False, False)
    assert placement.options(box_of((0, 0, 0), (15, 15, 50))) == (False, True)
    assert placement.options(box_of((0, 0, 0), (8, 8, 4))) == (False, True)
    gap = np.array([[False, True, True, False], [False, True, True, True]])
    solid = ~gap
    assert placement._short(gap, solid, 5).tolist() == [[False, True, True, False], [False] * 4]
    assert not placement._short(gap, solid, 6).any()


def bridge(gap: int) -> list:
    """Two solid columns carrying a roof, on a 5 mm grid."""
    squares = {}
    cells = {(x, z) for x in (0, gap + 1) for z in range(2)} | {(x, 2) for x in range(gap + 2)}
    for x, z in cells:
        faces = box_of((x * 5, 0, z * 5), ((x + 1) * 5, 15, (z + 1) * 5))
        for two in zip(faces[::2], faces[1::2], strict=True):
            square = frozenset(two[0] + two[1])
            if square in squares:
                del squares[square]
            else:
                squares[square] = two
    return [face for two in squares.values() for face in two]


def test_only_the_long_bridge_needs_support() -> None:
    assert placement.options(bridge(2))[0] is False
    assert placement.options(bridge(3))[0] is True


def test_the_desktop_slices_and_caches_each_version(ask: Ask, maker: Maker, profiles: Profiles, monkeypatch: pytest.MonkeyPatch) -> None:
    assembled: list[Presets] = []

    def slice_it(command: list[str], folder: Path, model: bytes, presets: Presets, running: bambu.Running) -> Path:
        assert model.startswith(b"PK")
        assembled.append(presets)
        return sliced(folder / "sliced.3mf")

    design = a_block(maker, 30, 30, 30)
    assert ask("/api/printer", {"name": A1})[0] == 200
    estimate = {"design": design.id, "number": 1, "slicer": "Bambu Studio", "use": "every_day"}
    monkeypatch.setattr(bambu, "available", lambda *_: None)
    assert ask("/api/slicing/estimate", estimate)[1]["error"]["code"] == "slicer_missing"
    assert not any(one["installed"] for one in ask("/api/slicing/slicers", {})[1]["data"]["slicers"])
    engine = bambu.InstalledSlicer("Bambu Studio", [sys.executable], profiles.roots[-1].parent)
    monkeypatch.setattr(bambu, "available", lambda name, *_: engine if name == engine.name else None)
    monkeypatch.setattr(bambu, "where", lambda: profiles.home.parent)
    monkeypatch.setattr(bambu, "_slice", slice_it)
    version = maker.designs.version(design, 1)
    status, result = ask("/api/slicing/estimate", estimate)
    assert status == 200 and result["data"]["layers"] == 50
    assert ask("/api/slicing/estimate", estimate) == (status, result)
    assert len(assembled) == len(list(version.folder.glob("slice-*.3mf"))) == 1
    assert ask("/api/slicing/estimate", {**estimate, "use": "strong"})[0] == 200
    assert len(assembled) == len(list(version.folder.glob("slice-*.3mf"))) == 2


@pytest.fixture
def used_settings(profiles: Profiles, monkeypatch: pytest.MonkeyPatch) -> list[Presets]:
    engine = bambu.InstalledSlicer("Bambu Studio", [sys.executable], profiles.roots[-1].parent)
    monkeypatch.setattr(bambu, "available", lambda *_: engine)
    monkeypatch.setattr(bambu, "where", lambda: profiles.home.parent)
    runs: list[Presets] = []

    def slice_it(command: list[str], folder: Path, model: bytes, presets: Presets, running: bambu.Running) -> Path:
        assert model.startswith(b"PK")
        runs.append(presets)
        return sliced(folder / "sliced.3mf")

    monkeypatch.setattr(bambu, "_slice", slice_it)
    return runs


def test_the_slice_can_choose_and_apply_ai_settings_without_a_ui_preset(ask: Ask, maker: Maker, used_settings: list[Presets], monkeypatch: pytest.MonkeyPatch) -> None:
    block = a_block(maker, 30, 30, 30)
    maker.designs.say(block, {"who": "you", "text": "A bracket for a shelf."}, {"who": "ai", "versions": [1]}, {"who": "you", "text": "An unrelated later request."})
    calls: list[dict[str, Any]] = []

    def work(turn: Turn, how: models.How) -> None:
        calls.append(json.loads(turn.message))
        assert not turn.tools and not turn.programs and not turn.context(whole=True)
        assert turn.use("draw", {}).failed
        assert turn.may("Run a command?", [{"id": "yes"}]) is None
        turn.goes_on("test", "private-session")
        assert not turn.session("test")
        use, reason = ("strong", "Extra walls for the bracket.") if len(calls) == 1 else ("looks", "Smaller layers for the visible face.")
        turn.text(json.dumps({"use": use, "reason": reason}))

    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (SimpleNamespace(id="test", work=work), models.How()))
    assert ask("/api/printer", {"name": A1})[0] == 200
    request = {"design": block.id, "number": 1, "slicer": "Bambu Studio"}
    status, result = ask("/api/slicing/estimate", request)
    assert status == 200
    estimate = result["data"]
    assert (estimate["seconds"], estimate["layers"], estimate["grams"]) == (347, 50, 0.76)
    assert estimate["plan"] == {"source": "ai", "use": "strong", "reason": "Extra walls for the bracket.", "settings": {
        "layer_height": "0.2", "wall_loops": "4", "sparse_infill_density": "40%", "enable_support": "0", "support_type": "tree(auto)", "brim_type": "no_brim",
    }}
    assert used_settings[0].process["wall_loops"] == "4" and used_settings[0].process["sparse_infill_density"] == "40%"
    assert ask("/api/slicing/estimate", request) == (status, result)
    [context] = calls
    assert context["goal"] == "A bracket for a shelf." and context["size_mm"] == [30, 30, 30]
    assert context["printer"] == A1 and context["nozzle_mm"] == [0.4] and context["filaments"] == ["PLA"]
    assert any(row["id"] == "fits" for row in context["checks"])
    assert "private" not in repr(context) and "unrelated" not in repr(context)

    status, result = ask("/api/slicing/estimate", {**request, "use": "auto", "intent": "This face needs a fine finish."})
    assert status == 200 and result["data"]["plan"]["use"] == "looks"
    assert calls[-1]["goal"] == "This face needs a fine finish." and used_settings[-1].process["layer_height"] == "0.12"
    assert ask("/api/slicing/estimate", {**request, "use": "every_day"})[1]["data"]["plan"]["source"] == "manual"
    assert len(calls) == 2 and len(used_settings) == 3


@pytest.mark.parametrize("reply", [
    {"use": "strong", "reason": "It carries weight."},
    {"use": "looks", "reason": "This face is visible.", "post_process": ["do something else"]},
    {"use": "looks", "reason": ""},
])
def test_an_invalid_ai_choice_does_not_start_the_slicer(ask: Ask, maker: Maker, profiles: Profiles, used_settings: list[Presets], monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any]) -> None:
    saved(profiles.roots[-1] / "machine" / "Test 0.4 nozzle.json", {"printer_model": A1, "nozzle_diameter": ["0.2"], "min_layer_height": ["0.08"], "max_layer_height": ["0.15"]})
    block = a_block(maker, 20, 20, 20)
    assert ask("/api/printer", {"name": A1})[0] == 200

    def work(turn: Turn, how: models.How) -> None:
        assert set(json.loads(turn.message)["choices"]) == {"profile", "looks"}
        turn.text(json.dumps(reply))

    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (SimpleNamespace(id="test", work=work), models.How()))
    status, result = ask("/api/slicing/estimate", {"design": block.id, "number": 1, "slicer": "Bambu Studio"})
    assert status == 502 and result["error"]["code"] == "slicing_advice_invalid"
    assert not used_settings


def test_a_timed_out_recommendation_leaves_manual_slicing_available(ask: Ask, maker: Maker, used_settings: list[Presets], monkeypatch: pytest.MonkeyPatch) -> None:
    block = a_block(maker, 20, 20, 20)
    assert ask("/api/printer", {"name": A1})[0] == 200
    monkeypatch.setattr(ai, "ADVICE_SECONDS", 0.01)

    def work(turn: Turn, how: models.How) -> None:
        turn.sleep(5)
        assert turn.stopped

    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (SimpleNamespace(id="test", work=work), models.How()))
    request = {"design": block.id, "number": 1, "slicer": "Bambu Studio"}
    status, result = ask("/api/slicing/estimate", request)
    assert status == 504 and result["error"]["code"] == "slicing_advice_stopped"
    assert not used_settings
    assert ask("/api/slicing/estimate", {**request, "use": "every_day"})[0] == 200
    assert len(used_settings) == 1


def test_manual_settings_obey_the_same_nozzle_limits(profiles: Profiles) -> None:
    saved(profiles.roots[-1] / "machine" / "Test 0.4 nozzle.json", {"printer_model": A1, "nozzle_diameter": ["0.2"], "max_layer_height": ["0.15"]})
    with pytest.raises(MakerError, match="layer height"):
        profiles.selected(A1, "strong", False, False)
    assert profiles.selected(A1, "looks", False, False).process["layer_height"] == "0.12"


def test_both_mac_bundle_names_and_linux_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bambu.sys, "platform", "darwin")
    found = [name.replace(chr(92), "/") for name in bambu._candidates("Bambu Studio")]
    assert "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio" in found
    assert "/Applications/Bambu Studio.app/Contents/MacOS/BambuStudio" in found
    monkeypatch.setattr(bambu.sys, "platform", "linux")
    assert "orca-slicer" in bambu._candidates("OrcaSlicer")
    assert "bambu-studio" in bambu._candidates("Bambu Studio")


def test_placement_and_support_cost_follow_each_printed_part(ask: Ask, maker: Maker, used_settings: list[Presets]) -> None:
    assert ask("/api/printer", {"name": A1})[0] == 200
    block = Part("Block", box_of((60, 0, 0), (80, 20, 20)))
    for side in ("top", "bottom"):
        design = kept_in(maker, (Part("Arch", bridge(7), side), block))
        given = {"design": design.id, "number": 1}
        estimate = ask("/api/slicing/estimate", {**given, "slicer": "Bambu Studio", "use": "strong"})[1]["data"]
        assert estimate["supports"] is (side == "bottom")
        answer = ask("/api/check/supports", given)[1]["data"]
        if side == "top":
            assert not answer["parts"]
        else:
            assert answer["parts"] == [{"seconds": 0, "grams": 0.0, "part": "Arch", "row": "hangs-1",
                                        "plate": 1, "use": "strong", "slicer": "Bambu Studio"}]
            assert [preset.process["enable_support"] for preset in used_settings[-2:]] == ["0", "1"]
            assert all(preset.process["wall_loops"] == "4" for preset in used_settings[-2:])


def test_each_bed_gets_its_own_slice_and_totals(ask: Ask, maker: Maker, used_settings: list[Presets]) -> None:
    assert ask("/api/printer", {"name": A1})[0] == 200
    design = kept_in(maker, (Part("Top", box_of((0, 0, 0), (180, 180, 5))),
                             Part("Bottom", box_of((0, 0, 5), (180, 180, 10)))))
    given = {"design": design.id, "number": 1, "slicer": "Bambu Studio", "use": "every_day"}
    data = ask("/api/slicing/estimate", given)[1]["data"]
    assert [one["parts"] for one in data["plates"]] == [["Top"], ["Bottom"]]
    assert (data["seconds"], data["grams"], data["layers"]) == (694, 1.52, 100)
    assert ask("/api/slicing/estimate", {**given, "plate": 2})[1]["data"] == data["plates"][1]
    assert len(used_settings) == 2
    assert ask("/api/slicing/estimate", {**given, "plate": 3})[0] == 422


def test_a_new_mesh_during_slicing_leaves_no_prepared_job(
    ask: Ask, maker: Maker, used_settings: list[Presets], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_printing_plugins(maker, tmp_path)
    install(maker.plugins, None, f"{REVIEW_OWNER}/pretend-printer")
    allow(maker.plugins, "pretend-printer")
    panel = ask("/api/printing/open", {"printer": "pretend-printer"})[1]["data"]["panel"]["id"]
    assert ask("/api/printer", {"name": A1})[0] == 200
    design = a_block(maker, 20, 20, 20)
    replacement = maker.designs.version(a_block(maker, 25, 25, 25), 1).stl
    request = {"design": design.id, "number": 1, "slicer": "Bambu Studio", "use": "every_day", "panel": panel}

    def changed(command: list[str], folder: Path, model: bytes, presets: Presets, running: bambu.Running) -> Path:
        (design.folder / "1" / "part.stl").write_bytes(replacement)
        return sliced(folder / "sliced.3mf")

    monkeypatch.setattr(bambu, "_slice", changed)
    assert ask("/api/printing/slice", request)[0] == 409
    assert ask("/api/printing")[1]["data"]["panel"]["job"] is None
    assert ask("/api/printing/slice", request)[0] == 200


def test_a_native_job_uses_a_private_slice_and_can_finish_on_a_plugin(
    ask: Ask, maker: Maker, used_settings: list[Presets], tmp_path: Path,
) -> None:
    clock, _, calls = mock_printing_plugins(maker, tmp_path)
    install(maker.plugins, None, f"{REVIEW_OWNER}/pretend-printer")
    allow(maker.plugins, "pretend-printer")
    panel = ask("/api/printing/open", {"printer": "pretend-printer"})[1]["data"]["panel"]["id"]
    assert ask("/api/printer", {"name": A1})[0] == 200
    block = a_block(maker, 20, 20, 20)
    given = {"design": block.id, "number": 1, "slicer": "Bambu Studio", "use": "strong"}
    estimate = ask("/api/slicing/estimate", given)[1]["data"]
    status, result = ask("/api/printing/slice", {**given, "panel": panel})
    assert status == 200, result
    job = result["data"]["job"]
    assert "file" not in job and job["plan"] == estimate["plan"]
    assert len(used_settings) == 2
    assert job["number"] == 1 and job["printer"] == A1
    action = {"panel": panel, "job": job["id"]}
    assert ask("/api/printing/send", action)[0] == 200
    assert ask("/api/printing/start", action)[0] == 403
    word = ask("/api/printing/confirm", {**action, "plate_empty": True})[1]["data"]["word"]
    assert ask("/api/printing/start", {**action, "word": word})[0] == 200
    assert ask("/api/printing/start", {**action, "word": word})[0] == 403
    clock.write_text("10", encoding="utf-8")
    assert ask("/api/printing")[1]["data"]["panel"]["state"]["state"] == "done"
    assert calls.read_text(encoding="utf-8").splitlines().count("start") == 1
    assert ask("/api/printer", {"name": "Bambu Lab A1 mini"})[0] == 200
    assert ask("/api/printing/confirm", {**action, "plate_empty": True})[0] == 409


def test_supports_wait_for_the_active_estimate_without_blocking_checks(
    ask: Ask, maker: Maker, profiles: Profiles, used_settings: list[Presets], monkeypatch: pytest.MonkeyPatch,
) -> None:
    from test_support_cost import overhang

    started, release = threading.Event(), threading.Event()
    design = overhang(maker, 7)
    assert ask("/api/printer", {"name": A1})[0] == 200
    given = {"design": design.id, "number": 1}
    status = "/api/slicing/status"

    def work(turn: Turn, how: models.How) -> None:
        started.set()
        assert release.wait(10)
        turn.text('{"use":"strong","reason":"Four walls."}')

    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (SimpleNamespace(id="test", work=work), models.How()))
    try:
        first = ask("/api/slicing/estimate", {**given, "slicer": "Bambu Studio", "background": True})[1]["data"]
        assert started.wait(5)
        assert not maker.updates._idle() and maker.print_busy
        assert ask(status, first)[1]["data"]["state"] == "running"
        second = ask("/api/check/supports", {**given, "background": True})[1]["data"]
        assert ask(status, second)[1]["data"]["state"] == "waiting"
        assert ask("/api/check", given)[0] == 200
    finally:
        release.set()
    until(lambda: ask(status, second)[1]["data"]["state"] == "done")
    result = ask(status, second)[1]["data"]["result"]
    assert result["use"] == "strong" and result["supports"]["part"] == design.title
    assert len(used_settings) == 2
    assert all(preset.process["wall_loops"] == "4" for preset in used_settings)
    assert ask(status, {"ticket": "unknown"})[0] == 404


def test_advice_uses_the_selected_provider_with_only_print_information(
    ask: Ask, maker: Maker, used_settings: list[Presets], local_api: test_api_key.Stand, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Exercise the installed SDK and a loopback server, with a made-up key.
    maker.settings.set(ai="api-key", api_key=KEY)
    block = a_block(maker, 20, 20, 20)
    assert ask("/api/printer", {"name": A1})[0] == 200
    monkeypatch.setattr(test_api_key, "BEGINS", [
        *BEGINS[:2],
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": '{"use":"looks","reason":"Fine details."}'}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 30}},
    ])
    local_api.answers = (200, {"type": "message_stop"})
    original = api_key._heard
    requests = []

    def capture(request: Any, turn: Turn, web: object | None = None) -> Any:
        assert web is None  # A print recommendation must never start a web search.
        requests.append(request.keywords)
        return original(request, turn)

    monkeypatch.setattr(api_key, "_heard", capture)
    given = {"design": block.id, "number": 1, "slicer": "Bambu Studio", "intent": "A miniature"}
    status, result = ask("/api/slicing/estimate", given)
    assert status == 200, result
    assert result["data"]["plan"]["use"] == "looks" and used_settings[0].process["layer_height"] == "0.12"
    assert local_api.asked == [KEY]
    assert requests[0]["tools"] == [] and "A miniature" in repr(requests[0]["messages"])
    assert "Chosen PLA" not in repr(requests[0]["messages"]) and not maker.ais.key._talks


def test_a_changed_profile_does_not_mix_two_estimates(
    ask: Ask, maker: Maker, profiles: Profiles, used_settings: list[Presets],
) -> None:
    from test_support_cost import overhang

    design = overhang(maker, 7)
    assert ask("/api/printer", {"name": A1})[0] == 200
    given = {"design": design.id, "number": 1}
    assert ask("/api/slicing/estimate", {**given, "slicer": "Bambu Studio", "use": "strong"})[0] == 200
    saved(profiles.roots[-1] / "process" / "Standard.json", {"inherits": "Base", "bottom_shell_layers": "5"})
    assert ask("/api/check/supports", given)[1]["data"]["supports"] is None
    assert len(used_settings) == 1


def test_oversized_design_and_missing_slicer_report_background_errors(
    ask: Ask, maker: Maker, used_settings: list[Presets], monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert ask("/api/printer", {"name": A1})[0] == 200
    monkeypatch.setattr(bambu, "available", lambda *_: None)
    for size, code in ((300, "too_large"), (30, "slicer_missing")):
        block = a_block(maker, size, size, size)
        given = {"design": block.id, "number": 1, "slicer": "Bambu Studio", "background": True}
        ticket = ask("/api/slicing/estimate", given)[1]["data"]
        until(lambda ticket=ticket: ask("/api/slicing/status", ticket)[1]["data"]["state"] == "failed")
        assert ask("/api/slicing/status", ticket)[1]["data"]["error"]["code"] == code
    assert not used_settings


@pytest.mark.parametrize("angle", [15, 30, 45, 70])
def test_turning_a_bridge_on_the_bed_keeps_the_same_span(angle: int) -> None:
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    turn = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    for gap in (2, 3):
        rotated = (np.asarray(bridge(gap)) @ turn).tolist()
        assert placement.options(rotated)[0] is (gap == 3)


def test_replacing_a_cached_slice_triggers_a_fresh_measurement(ask: Ask, maker: Maker, used_settings: list[Presets]) -> None:
    design = a_block(maker, 20, 20, 20)
    assert ask("/api/printer", {"name": A1})[0] == 200
    request = {"design": design.id, "number": 1, "slicer": "Bambu Studio", "use": "every_day"}
    before = ask("/api/slicing/estimate", request)
    assert before[0] == 200
    cached = next((design.folder / "1").glob("slice-*.3mf"))
    sliced(cached, '<config><plate><metadata key="prediction" value="1000"/><metadata key="weight" value="3.7"/></plate></config>')
    assert ask("/api/slicing/estimate", request) == before
    assert len(used_settings) == 2
    large = a_block(maker, 300, 300, 300)
    (design.folder / "1" / "part.stl").write_bytes(maker.designs.version(large, 1).stl)
    assert ask("/api/slicing/estimate", request)[1]["error"]["code"] == "too_large"
    assert len(used_settings) == 2


def test_default_supports_choose_a_compatible_height(ask: Ask, maker: Maker, profiles: Profiles, used_settings: list[Presets]) -> None:
    saved(profiles.roots[-1] / "machine" / "Test 0.4 nozzle.json", {"printer_model": A1, "nozzle_diameter": ["0.2"], "max_layer_height": ["0.15"]})
    design = kept_in(maker, (Part("Arch", bridge(7)), Part("Block", box_of((0, 25, 0), (20, 45, 20)))))
    assert ask("/api/printer", {"name": A1})[0] == 200
    request = {"design": design.id, "number": 1}
    assert ask("/api/check/supports", {**request, "use": "strong"})[1]["data"]["parts"] == []
    result = ask("/api/check/supports", request)[1]["data"]
    assert result["parts"][0]["use"] == "looks"
    assert [preset.process["layer_height"] for preset in used_settings] == ["0.12", "0.12"]


def test_the_linux_picker_is_only_looked_up_in_system_folders(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def missing(program: str) -> None:
        asked.append(program.replace(chr(92), "/"))

    monkeypatch.setattr(bambu.programs, "find", missing)
    with pytest.raises(MakerError, match="Zenity or KDialog"):
        bambu._choose_image()
    assert {name.rsplit("/", 1)[1] for name in asked} == {"zenity", "kdialog"}
    assert all(name.rsplit("/", 1)[0] in bambu.ask_linux.WHERE.split(":") for name in asked)


def test_appimage_approval_is_local_and_expires_when_the_file_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file = tmp_path / "OrcaSlicer.AppImage"
    file.write_bytes(b"first")
    answers = iter((None, tmp_path, file, None, file))
    monkeypatch.setattr(bambu, "_choose_image", lambda: next(answers))
    running = bambu.Running()
    for _ in range(2):
        with pytest.raises(MakerError, match="same trusted"):
            running.approve_image(file)
    running.approve_image(file)
    running.approve_image(file)
    file.write_bytes(b"other")
    with pytest.raises(MakerError, match="same trusted"):
        running.approve_image(file)
    running.approve_image(file)

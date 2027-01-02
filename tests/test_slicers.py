"""The same contract for a native adapter and an installed slicer, without a device."""

from __future__ import annotations

import json
import sys
from functools import partial
from pathlib import Path

import pytest
from conftest import LEADS_OUT, Ask, lead
from test_plugins import GitHub, allow, install, one, over
from test_printers import A1, MINI, SATURN

from open_maker.engine.errors import MakerError
from open_maker.printers import printer
from open_maker.printing import tools
from open_maker.printing.plugs import declaration
from open_maker.printing.registry import Registry
from open_maker.printing.sockets import Slice, Use
from open_maker.printing.stdio import Client
from open_maker.server import Maker

NAME = "test-slicer"
MANIFEST = {"fills": "slicer", "server": "local", "calls": {"here": "info", "settings": "choose", "slice": "run"}}
PEER = """
import sys, json
from pathlib import Path

for line in sys.stdin:
    ask = json.loads(line)
    if ask["method"] == "initialize":
        result = {"protocolVersion": ask["params"]["protocolVersion"]}
    elif ask["method"] == "notifications/initialized":
        continue
    else:
        name, args = ask["params"]["name"], ask["params"]["arguments"]
        with Path("log").open("a") as log:
            print(name, file=log)
        if name == "info":
            result = {"content": [{"type": "text", "text": json.dumps({"name": "Test", "version": "1"})}]}
        elif name == "choose":
            assert args == {"printer": {"name": "Bambu Lab A1", "size": [256, 256, 256], "kind": "filament"}, "material": "PLA", "use": "every_day"}
            result = {"structuredContent": {"value": "A1-PLA"}}
        else:
            assert name == "run" and args["settings"] == "A1-PLA" and args["supports"] and not args["brim"]
            file = Path(args["files"][0])
            assert file.name == "design.3mf"
            file.with_name("slice.3mf").write_bytes(b"Fixture slice")
            result = {"structuredContent": {"file": "slice.3mf", "seconds": 8, "layers": 8, "grams": 1.2, "supports_seconds": 0, "warnings": []}}
    print(json.dumps({"jsonrpc": "2.0", "id": ask["id"], "result": result}), flush=True)
"""


@pytest.fixture
def installed(maker: Maker) -> Path:
    maker.plugins._get = GitHub({
        ".claude-plugin/plugin.json": json.dumps({"name": NAME}),
        ".mcp.json": json.dumps({"mcpServers": {"local": {"command": sys.executable, "args": ["peer.py"]}}}),
        "open-maker.json": json.dumps(MANIFEST),
        "peer.py": PEER,
    })
    install(maker.plugins, None, f"somebody/{NAME}")
    return maker.plugins.printing()[NAME].folder


def test_only_explicit_local_calls_start_an_approved_slicer(maker: Maker, ask: Ask, installed: Path, tmp_path: Path) -> None:
    maker.slicers = Registry(maker.plugins)
    assert ask("/api/printing")[1]["data"]["slicers"] == [{"id": NAME, "allowed": False}]
    assert ask("/api/printing/open", {"slicer": NAME})[0] == 403
    allow(maker.plugins, NAME)
    assert not maker.plugins.programs() and not (installed / "log").exists()
    assert ask("/api/printing/open", {"slicer": NAME})[1]["data"]["name"] == "Test"
    ask("/api/printer", {"name": A1})
    model = tmp_path / "design.3mf"
    model.write_bytes(b"Fixture model")
    with maker.slicers.open(NAME) as session:
        assert session.info["input"] == "3mf" and session.info["options"] == []
        result = session.slice(model, "PLA", "every_day", supports=True, brim=False)
        assert result["file"].read_bytes() == b"Fixture slice" and result["grams"] == 1.2
    assert (installed / "log").read_text().splitlines() == ["info", "info", "choose", "run"]
    assert ask("/api/printing/send", {})[0] == 404


def test_only_slicing_may_take_long(maker: Maker, installed: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "Client", partial(Client, timeout=1.5))
    peer = installed / "peer.py"
    slow = peer.read_text(encoding="utf-8").replace('result = {"structuredContent": {"file"', 'import time; time.sleep(2.5); result = {"structuredContent": {"file"')
    allow(maker.plugins, NAME)
    maker.post("/api/printer", {"name": A1})
    model = tmp_path / "design.3mf"
    model.write_bytes(b"Fixture model")
    peer.write_text(slow, encoding="utf-8")
    with maker.slicers.open(NAME) as session:
        assert session.slice(model, "PLA", "every_day", supports=True, brim=False)["grams"] == 1.2
    monkeypatch.setattr(tools, "SLICE_SECONDS", 1)
    (tmp_path / "slice.3mf").unlink()
    with maker.slicers.open(NAME) as session, pytest.raises(MakerError, match="see the slicer"):
        session.slice(model, "PLA", "every_day", supports=True, brim=False)


@pytest.mark.parametrize("change", ["command", "calls", "remove_manifest"])
def test_permission_follows_the_approved_command_and_role(maker: Maker, installed: Path, change: str) -> None:
    allow(maker.plugins, NAME)
    manifest = installed / "open-maker.json"
    if change == "command":
        (installed / ".mcp.json").write_text(json.dumps({"mcpServers": {"local": {"command": "other"}}}))
    elif change == "calls":
        manifest.write_text(json.dumps({**MANIFEST, "calls": {"here": "changed", "settings": "choose", "slice": "run"}}))
    else:
        manifest.unlink()
    assert not maker.plugins.programs()
    assert not one(maker.plugins.all(), NAME)["programs_allowed"]
    with pytest.raises(MakerError), maker.slicers.open(NAME):
        pytest.fail("Started a changed program")


@pytest.mark.parametrize("action", ["off", "remove", "revoke"])
def test_revocation_closes_open_sessions(maker: Maker, installed: Path, action: str) -> None:
    allow(maker.plugins, NAME)
    with maker.slicers.open(NAME) as session:
        if action == "off":
            maker.plugins.switch(NAME, False)
        elif action == "remove":
            maker.plugins.remove(NAME)
            over(maker.plugins)
        else:
            maker.plugins.allow(NAME, False)
        assert session.closed


def test_only_declarations_of_slicer_operations_count(tmp_path: Path) -> None:
    for row in (None, {**MANIFEST, "fills": "printer"}, {**MANIFEST, "calls": {"here": "info"}}, {**MANIFEST, "server": "../x"}):
        (tmp_path / "open-maker.json").write_text(json.dumps(row))
        assert declaration(tmp_path) is None


class Native:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.output = "slice.gcode"
        self.closed = False

    def here(self) -> dict:
        return {"name": "Native", "version": "1", "capabilities": {"schema": 1, "input": "stl", "options": ["layer_height", "wall_loops", "fuzzy_skin", "post_process"]}}

    def settings(self, printer: dict, material: str, use: Use, *, process: dict) -> str:
        self.calls.append({"printer": printer, "process": process})
        return "normal"

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict:
        files[0].with_name("slice.gcode").write_text("fixture")
        return {"file": self.output, "seconds": 1, "layers": 2, "grams": 0.1, "supports_seconds": 0, "warnings": []}

    def close(self) -> None:
        self.closed = True


def test_listing_rediscovers_native_slicers_without_interrupting_an_open_session(maker: Maker, ask: Ask, installed: Path) -> None:
    native = Native()
    present = False
    maker.slicers = Registry(maker.plugins, discover=lambda: {"OrcaSlicer": lambda: native} if present else {})
    plugin = {"id": NAME, "allowed": False}
    assert ask("/api/printing")[1]["data"]["slicers"] == [plugin]
    present = True
    assert ask("/api/printing")[1]["data"]["slicers"] == [{"id": "OrcaSlicer", "native": True, "allowed": True}, plugin]
    with maker.slicers.open("OrcaSlicer") as session:
        present = False
        assert ask("/api/printing")[1]["data"]["slicers"] == [plugin]
        assert not maker.slicers.native("OrcaSlicer") and not native.closed
        session.check()
        assert ask("/api/printing/open", {"slicer": "OrcaSlicer"})[0] == 409
    assert native.closed and not (installed / "log").exists()
    assert ask("/api/printing/open", {"slicer": "OrcaSlicer"})[0] == 404


def test_native_uses_the_design_choice_and_only_offered_controls(maker: Maker, tmp_path: Path) -> None:
    native = Native()
    registry = Registry(maker.plugins, {"example": lambda: native})
    design = maker.designs.new("Box")
    printer.choose(maker.settings, printer.wanted({"name": A1}))
    printer.choose(maker.settings, printer.wanted({"name": MINI}), design)
    model = tmp_path / "model.stl"
    model.write_bytes(b"fixture")
    with registry.open("example", design) as session:
        assert {option["key"] for option in session.info["options"]} == {"layer_height", "wall_loops", "fuzzy_skin"}
        for bad in ({"post_process": "run"}, {"wall_loops": True}, {"wall_loops": 100}, {"layer_height": 0.125}, {"fuzzy_skin": "maybe"}, {"brim_width": 1}):
            with pytest.raises(MakerError):
                session.slice(model, "PLA", "strong", supports=False, brim=True, process=bad)
        assert not native.calls
        process = {"fuzzy_skin": "external", "layer_height": 0.16}
        result: Slice = session.slice(model, "PLA", "strong", supports=False, brim=True, process=process)
        assert result["file"] == tmp_path / "slice.gcode"
        assert native.calls == [{"printer": printer.chosen(maker.settings, design), "process": process}]
        printer.choose(maker.settings, None, design)
        with pytest.raises(MakerError):
            session.slice(model, "PLA", "strong", supports=False, brim=True)
        assert len(native.calls) == 1
    assert native.closed


def test_slicing_requires_a_chosen_filament_printer_and_a_new_local_output(maker: Maker, tmp_path: Path) -> None:
    native = Native()
    registry = Registry(maker.plugins, {"example": lambda: native})
    model = tmp_path / "model.stl"
    model.write_bytes(b"fixture")
    for choice in (None, SATURN, A1):
        printer.choose(maker.settings, printer.wanted({"name": choice}) if choice else None)
        with registry.open("example") as session:
            for path in (*LEADS_OUT, model.name, str(tmp_path.parent / "outside.gcode")):
                native.output = path
                with pytest.raises(MakerError):
                    session.slice(model, "PLA", "looks", supports=False, brim=False)
            if choice != A1:
                assert not native.calls


def test_a_second_slice_must_write_output_for_its_settings(maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    native = Native()
    registry = Registry(maker.plugins, {"example": lambda: native})
    printer.choose(maker.settings, printer.wanted({"name": A1}))
    model = tmp_path / "model.stl"
    model.write_bytes(b"fixture")
    with registry.open("example") as session:
        first = session.slice(model, "PLA", "looks", supports=False, brim=False)
        with monkeypatch.context() as patch:
            patch.setattr(native, "slice", lambda *args: {**first, "file": str(first["file"])})
            with pytest.raises(MakerError, match="expected answer"):
                session.slice(model, "PLA", "strong", supports=True, brim=True)
        assert first["file"].read_text() == "fixture"
        first["file"].write_text("old")
        assert session.slice(model, "PLA", "strong", supports=True, brim=True)["file"].read_text() == "fixture"


def test_a_plugin_cannot_reuse_an_old_nested_slice(maker: Maker, installed: Path, tmp_path: Path) -> None:
    script = PEER.replace('file.with_name("slice.3mf").write_bytes(b"Fixture slice")', "pass")
    (installed / "peer.py").write_text(script.replace('"file": "slice.3mf"', '"file": "old/slice.3mf"'))
    allow(maker.plugins, NAME)
    printer.choose(maker.settings, printer.wanted({"name": A1}))
    model = tmp_path / "design.3mf"
    model.write_bytes(b"fixture")
    (tmp_path / "old").mkdir()
    (tmp_path / "old/slice.3mf").write_bytes(b"previous slice")
    with maker.slicers.open(NAME) as session, pytest.raises(MakerError, match="expected answer"):
        session.slice(model, "PLA", "every_day", supports=True, brim=False)


@pytest.mark.parametrize("invalid", [{"layers": 0}, {"seconds": 10, "supports_seconds": 120}])
def test_impossible_slice_estimates_are_refused(tmp_path: Path, invalid: dict) -> None:
    from open_maker.printing.result import checked

    model = tmp_path / "model.stl"
    model.write_bytes(b"fixture")
    row = Native().slice([model], "normal", True, False)
    assert checked({**row, "layers": 1, "supports_seconds": row["seconds"]}, model, set())["layers"] == 1
    with pytest.raises(MakerError, match="expected answer"):
        checked({**row, **invalid}, model, set())


def test_busy_and_closed_registries_never_start_another_adapter(maker: Maker) -> None:
    started = []

    def start() -> Native:
        started.append(True)
        return Native()

    registry = Registry(maker.plugins, {"local": start})
    with registry.open("local"), pytest.raises(MakerError), registry.open("local"):
        pytest.fail("Opened twice")
    registry.close()
    with pytest.raises(MakerError), registry.open("local"):
        pytest.fail("Opened after shutdown")
    assert len(started) == 1


def test_an_active_slicer_is_checked_again_before_giving_it_a_file(maker: Maker, installed: Path, tmp_path: Path) -> None:
    allow(maker.plugins, NAME)
    printer.choose(maker.settings, printer.wanted({"name": A1}))
    model = tmp_path / "design.3mf"
    model.write_bytes(b"fixture")
    with maker.slicers.open(NAME) as session:
        (installed / "open-maker.json").write_text("{}")
        with pytest.raises(MakerError):
            session.slice(model, "PLA", "every_day", supports=True, brim=False)
    assert (installed / "log").read_text().splitlines() == ["info"]


def test_a_plugin_can_request_stl_and_only_supported_edits(maker: Maker, installed: Path, tmp_path: Path) -> None:
    script = PEER.replace('"version": "1"', '"version": "1", "capabilities": {"schema": 1, "input": "stl", "options": ["wall_loops", "script"]}')
    script = script.replace('assert args ==', 'assert args.pop("process") == {"wall_loops": 4}\n            assert args ==')
    (installed / "peer.py").write_text(script.replace("design.3mf", "model.stl"))
    printer.choose(maker.settings, printer.wanted({"name": A1}))
    allow(maker.plugins, NAME)
    model = tmp_path / "model.stl"
    model.write_bytes(b"fixture")
    with maker.slicers.open(NAME) as session:
        assert [field["key"] for field in session.info["options"]] == ["wall_loops"]
        session.slice(model, "PLA", "every_day", supports=True, brim=False, process={"wall_loops": 4})
    assert (installed / "log").read_text().splitlines() == ["info", "choose", "run"]


def test_a_slicer_may_return_an_absolute_sibling_inside_a_linked_temp_directory(tmp_path: Path) -> None:
    from open_maker.printing.result import checked

    alias = tmp_path / "linked"
    real = tmp_path / "job"
    real.mkdir()
    lead(alias, real)
    model = alias / "model.stl"
    model.write_bytes(b"fixture")
    peer = Native()
    peer.output = str(alias / "slice.gcode")
    row = peer.slice([model], "normal", False, False)
    assert checked(row, model, set())["file"].samefile(real / "slice.gcode")
    for key, invalid in (("seconds", True), ("layers", -1), ("grams", float("nan")), ("grams", 10**400), ("warnings", [None])):
        with pytest.raises(MakerError):
            checked({**row, key: invalid}, model, set())


def test_turning_off_a_plugin_interrupts_even_its_first_handshake(maker: Maker, installed: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from test_plugins import until

    (installed / "peer.py").write_text("import time, pathlib\npathlib.Path('waiting').touch()\ntime.sleep(30)")
    allow(maker.plugins, NAME)
    with ThreadPoolExecutor(max_workers=1) as pool:
        started = pool.submit(maker.post, "/api/printing/open", {"slicer": NAME})
        until(lambda: (installed / "waiting").exists())
        maker.plugins.switch(NAME, False)
        with pytest.raises(MakerError):
            started.result(timeout=3)


@pytest.mark.parametrize("capabilities", [{"schema": True}, {"schema": 2}, {"schema": 1, "input": "py"}, {"schema": 1, "options": [1]}])
def test_refuse_unknown_capabilities_and_release_the_adapter(maker: Maker, capabilities: dict) -> None:
    class Wrong(Native):
        def here(self) -> dict:
            return {"name": "Changed", "version": "1", "capabilities": capabilities}

    bad = Wrong()
    registry = Registry(maker.plugins, {"example": lambda: bad})
    with pytest.raises(MakerError), registry.open("example"):
        pytest.fail("Accepted an unknown schema")
    assert bad.closed

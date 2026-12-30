"""Exercise the desktop print routes with real stdio and a pretend machine."""

from __future__ import annotations

import json
import sys
import time
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import pytest
from conftest import Ask
from test_plugins import GitHub, allow, install
from test_printers import A1, a_block

from open_maker.engine.errors import MakerError

if TYPE_CHECKING:
    from pathlib import Path

    from open_maker.server import Maker

PEER = """
import json
import sys
import time
from pathlib import Path
from open_maker.printing.pretend import PretendPrinter

role, log, timing, fault = sys.argv[1:]
log, timing, fault = Path(log), Path(timing), Path(fault)
printer = PretendPrinter(lambda: float(timing.read_text(encoding="utf-8")))

for line in sys.stdin:
    ask = json.loads(line)
    method = ask["method"]
    if method == "initialize":
        assert ask["params"]["capabilities"] == {}
        result = {"protocolVersion": ask["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "Test"}}
        initialized = False
    elif method == "notifications/initialized":
        initialized = True
        continue
    else:
        assert method == "tools/call" and initialized
        name = ask["params"]["name"].removeprefix("test_")
        arguments = ask["params"]["arguments"]
        with log.open("a", encoding="utf-8") as target:
            target.write(name + "\\n")
        mode = fault.read_text(encoding="utf-8")
        if role == "printer":
            if name == "state" and mode == "crash":
                sys.exit(0)
            if name == "state" and mode == "hang":
                time.sleep(30)
            if name == "send":
                arguments["file"] = Path(arguments["file"])
            value = getattr(printer, name)(**arguments)
            if isinstance(value, set):
                value = sorted(value)
        elif name == "here":
            value = {"name": "Test slicer", "version": "1"}
        elif name == "settings":
            assert arguments["printer"]["name"] == "Bambu Lab A1"
            assert arguments["material"] == "PLA" and arguments["use"] == "every_day"
            value = "A1-PLA"
        else:
            assert name == "slice" and arguments["settings"] == "A1-PLA"
            file = Path(arguments["files"][0])
            assert file.read_bytes().startswith(b"PK")
            result_file = file.with_name("sliced.3mf")
            result_file.write_bytes(b"Fixture slice")
            value = {"file": str(fault) if mode == "outside" else result_file.name, "seconds": 8, "layers": 8, "grams": 1.2, "supports_seconds": 0, "warnings": []}
        result = {"structuredContent": value if isinstance(value, dict) else {"value": value}}
    print(json.dumps({"jsonrpc": "2.0", "id": ask["id"], "result": result}), flush=True)
"""


REVIEW_OWNER = "open-maker-test"
OPERATIONS = {
    "printer": "state loaded can send start pause go_on stop light",
    "slicer": "here settings slice",
}


def mock_printing_plugins(maker: Maker, tmp_path: Path) -> tuple[Path, Path, Path]:
    """Make the two test repositories available through the usual plugin installer."""
    script = tmp_path / "print_peer.py"
    script.write_text(PEER, encoding="utf-8")
    clock, fault = tmp_path / "clock", tmp_path / "fault"
    clock.write_text("0", encoding="utf-8")
    fault.write_text("", encoding="utf-8")
    sources = {}
    for role, operations in OPERATIONS.items():
        name = f"pretend-{role}"
        program = {"command": sys.executable, "args": [str(script), role, str(tmp_path / role), str(clock), str(fault)]}
        manifest = {"fills": role, "server": "local", "calls": {one: f"test_{one}" for one in operations.split()}}
        sources[f"{REVIEW_OWNER}/{name}"] = GitHub({
            ".claude-plugin/plugin.json": json.dumps({"name": name, "description": f"Simulates a {role} for local testing."}),
            ".mcp.json": json.dumps({"mcpServers": {"local": program}}),
            "open-maker.json": json.dumps(manifest),
        })

    def get(url: str) -> bytes:
        path = urlsplit(url).path.removeprefix("/").removeprefix("repos/")
        repo = "/".join(path.split("/", 2)[:2])
        if repo not in sources:
            raise MakerError(404, "review_plugin_missing", "Only the two simulated printing plugins are available in this review.")
        return sources[repo](url)

    maker.plugins._get = get
    return clock, fault, tmp_path / "printer"


@pytest.fixture
def printing_sources(maker: Maker, tmp_path: Path) -> tuple[Path, Path, Path]:
    return mock_printing_plugins(maker, tmp_path)


@pytest.fixture
def local_printing(maker: Maker, printing_sources: tuple[Path, Path, Path]) -> tuple[Path, Path, Path]:
    for role in OPERATIONS:
        name = f"pretend-{role}"
        install(maker.plugins, None, f"{REVIEW_OWNER}/{name}")
        allow(maker.plugins, name)
    return printing_sources


def _open(ask: Ask) -> str:
    status, body = ask("/api/printing/open", {"printer": "pretend-printer", "slicer": "pretend-slicer"})
    assert status == 200, body
    panel = body["data"]["panel"]
    assert panel["state"]["state"] == "ready"
    assert panel["can"] == ["light", "pause", "stop"]
    assert panel["loaded"] == [{"slot": 1, "material": "PLA", "colour": "#e8e4d8"}]
    return panel["id"]


def _slice(ask: Ask, maker: Maker, panel: str) -> str:
    assert ask("/api/printer", {"name": A1})[0] == 200
    design = a_block(maker, 30, 30, 30)
    status, body = ask("/api/printing/slice", {"panel": panel, "design": design.id, "number": 1, "material": "PLA", "use": "every_day"})
    assert status == 200, body
    job = body["data"]["job"]
    assert sorted(job) == ["grams", "id", "layers", "seconds", "sent", "supports_seconds", "warnings"]
    assert job["grams"] == 1.2 and job["layers"] == 8 and not job["sent"]
    return job["id"]


def test_the_page_controls_a_simulated_print_over_stdio(ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path]) -> None:
    clock, _, calls = local_printing
    catalogue = ask("/api/printing")[1]["data"]
    assert catalogue == {"plugins": [
        {"name": "pretend-printer", "fills": "printer", "allowed": True},
        {"name": "pretend-slicer", "fills": "slicer", "allowed": True},
    ], "panel": None}
    assert not calls.exists()  # listing did not start either program
    assert maker.plugins.programs() == {}

    panel = _open(ask)
    job = _slice(ask, maker, panel)
    given = {"panel": panel, "job": job}
    assert ask("/api/printing/confirm", {**given, "plate_empty": True})[0] == 409
    assert ask("/api/printing/send", given)[1]["data"]["job"]["sent"]
    assert ask("/api/printing/send", given)[0] == 200
    assert ask("/api/printing/confirm", given)[0] == 422
    assert ask("/api/printing/start", given)[0] == 403
    word = ask("/api/printing/confirm", {**given, "plate_empty": True})[1]["data"]["word"]
    assert ask("/api/printing/start", {**given, "word": word})[0] == 200
    assert ask("/api/printing/start", {**given, "word": word})[0] == 403
    assert ask("/api/printing")[1]["data"]["panel"]["state"]["state"] == "heating"

    assert not maker.updates._idle()
    clock.write_text("5", encoding="utf-8")
    assert ask("/api/printing/pause", {"panel": panel})[0] == 200
    assert ask("/api/printing")[1]["data"]["panel"]["state"]["state"] == "paused"
    assert ask("/api/printing/light", {"panel": panel, "on": True})[0] == 200
    assert ask("/api/printing/go-on", {"panel": panel})[0] == 200
    clock.write_text("10", encoding="utf-8")
    assert ask("/api/printing")[1]["data"]["panel"]["state"]["state"] == "done"

    assert maker.updates._idle()
    driver = maker.printing._panel
    assert driver is not None and driver.printer is not None and driver.slicer is not None
    assert ask("/api/printing/close", {"panel": panel})[0] == 200
    assert driver.printer.client.process.poll() is not None and driver.slicer.client.process.poll() is not None
    assert ask("/api/printing")[1]["data"]["panel"] is None
    seen = calls.read_text(encoding="utf-8").splitlines()
    assert seen.count("send") == seen.count("start") == 1


def test_a_closed_or_new_job_cannot_use_the_previous_confirmation(ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path]) -> None:
    panel = _open(ask)
    first = {"panel": panel, "job": _slice(ask, maker, panel)}
    assert ask("/api/printing/send", first)[0] == 200
    old = ask("/api/printing/confirm", {**first, "plate_empty": True})[1]["data"]["word"]
    second = {"panel": panel, "job": _slice(ask, maker, panel)}
    assert ask("/api/printing/send", second)[0] == 200
    assert ask("/api/printing/start", {**first, "word": old})[0] == 409
    assert ask("/api/printing/start", {**second, "word": old})[0] == 403
    assert ask("/api/printing/close", {"panel": panel})[0] == 200
    assert ask("/api/printing/send", second)[0] == 409


def test_printing_needs_the_existing_plugin_permission(ask: Ask, maker: Maker, printing_sources: tuple[Path, Path, Path]) -> None:
    _, _, calls = printing_sources
    install(maker.plugins, None, f"{REVIEW_OWNER}/pretend-printer")
    assert ask("/api/printing/open", {"printer": "pretend-printer"})[0] == 403
    assert not calls.exists()
    cards = ask("/api/plugins")[1]["data"]["plugins"]
    card = next(one for one in cards if one["name"] == "pretend-printer")
    assert card["print_role"] == "printer" and card["on"] and not card["programs_allowed"]
    assert ask("/api/plugins/allow", {"name": "pretend-printer", "yes": True, "starts": [one["starts"] for one in card["programs"]]})[0] == 200
    assert ask("/api/plugins/switch", {"name": "pretend-printer", "yes": False})[0] == 200
    assert ask("/api/printing/open", {"printer": "pretend-printer"})[0] == 404
    assert ask("/api/plugins/switch", {"name": "pretend-printer", "yes": True})[0] == 200
    assert not calls.exists()
    status, result = ask("/api/printing/open", {"printer": "pretend-printer"})
    assert status == 200, result
    panel = result["data"]["panel"]["id"]
    driver = maker.printing._panel
    assert driver is not None and driver.printer is not None
    assert ask("/api/plugins/allow", {"name": "pretend-printer", "yes": False})[0] == 200
    assert driver.printer.client.process.poll() is not None
    assert ask("/api/printing/light", {"panel": panel, "on": True})[0] == 409
    assert driver.printer.client.process.poll() is not None
    assert "light" not in calls.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("failure", ["crash", "hang"])
def test_a_lost_plugin_is_unseen_and_is_not_restarted(
    failure: str, ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path],
) -> None:
    _, fault, calls = local_printing
    panel = _open(ask)
    driver = maker.printing._panel
    assert driver is not None and driver.printer is not None
    driver.printer.client._timeout = 0.2  # exercise the production timeout without waiting ten seconds
    fault.write_text(failure, encoding="utf-8")
    before = time.monotonic()
    state = ask("/api/printing")[1]["data"]["panel"]["state"]
    assert time.monotonic() - before < 5
    assert state["state"] == "unseen" and state["error"]["says"] == "I can't see the printer."
    assert ask("/api/printing")[1]["data"]["panel"]["state"]["state"] == "unseen"
    assert calls.read_text(encoding="utf-8").splitlines().count("state") == 2
    assert ask("/api/printing/close", {"panel": panel})[0] == 200
    assert driver.printer.client.process.poll() is not None


def test_a_slicer_cannot_point_the_printer_at_a_file_outside_its_slice(ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path]) -> None:
    _, fault, calls = local_printing
    panel = _open(ask)
    assert ask("/api/printer", {"name": A1})[0] == 200
    design = a_block(maker, 30, 30, 30)
    fault.write_text("outside", encoding="utf-8")
    status, reply = ask("/api/printing/slice", {"panel": panel, "design": design.id, "number": 1, "material": "PLA", "use": "every_day"})
    assert status == 502 and reply["error"]["code"] == "printing_plugin_answer"
    assert "send" not in calls.read_text(encoding="utf-8").splitlines()


def test_an_incomplete_manifest_cannot_open_a_print_program(ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path]) -> None:
    _, _, calls = local_printing
    manifest = maker.plugins.printing()["pretend-printer"].folder / "open-maker.json"
    manifest.write_text(json.dumps({"fills": "printer", "server": "local", "calls": {"start": "test_start"}}), encoding="utf-8")
    assert [one["name"] for one in ask("/api/printing")[1]["data"]["plugins"]] == ["pretend-slicer"]
    assert ask("/api/printing/open", {"printer": "pretend-printer"})[0] == 404
    assert maker.plugins.programs() == {}
    assert not calls.exists()


def test_print_drivers_get_only_runtime_and_declared_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printing.stdio import _environment

    monkeypatch.setenv("ANTHROPIC_API_KEY", "never-inherit")
    monkeypatch.setenv("GITHUB_TOKEN", "never-inherit")
    env = _environment({"FILAMENT_SLOT": "3"})
    assert env["FILAMENT_SLOT"] == "3" and "PATH" in env
    assert "never-inherit" not in env.values()


def test_switching_off_an_open_printer_closes_its_process_immediately(
    ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path],
) -> None:
    _open(ask)
    panel = maker.printing._panel
    assert panel and panel.printer
    assert ask("/api/plugins/switch", {"name": "pretend-printer", "yes": False})[0] == 200
    assert panel.printer.client.process.poll() is not None
    assert maker.printing._panel is None


def test_a_changed_print_file_invalidates_the_confirmation(ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path]) -> None:
    panel = _open(ask)
    given = {"panel": panel, "job": _slice(ask, maker, panel)}
    assert ask("/api/printing/send", given)[0] == 200
    word = ask("/api/printing/confirm", {**given, "plate_empty": True})[1]["data"]["word"]
    current = maker.printing._panel
    assert current and current.prepared
    current.prepared.slice["file"].write_bytes(b"changed")
    assert ask("/api/printing/start", {**given, "word": word})[0] == 409
    assert ask("/api/printing")[1]["data"]["panel"]["job"] is None
    assert _slice(ask, maker, panel) != given["job"]


def test_plugin_slices_only_the_checked_design(ask: Ask, maker: Maker, local_printing: tuple[Path, Path, Path]) -> None:
    panel = _open(ask)
    assert ask("/api/printer", {"name": A1})[0] == 200
    large = a_block(maker, 300, 300, 300)
    small = a_block(maker, 20, 20, 20)
    request = {"panel": panel, "number": 1, "material": "PLA", "use": "every_day"}
    assert ask("/api/printing/slice", {**request, "design": large.id})[0] == 422
    job = ask("/api/printing/slice", {**request, "design": small.id})[1]["data"]["job"]
    given = {"panel": panel, "job": job["id"]}
    assert ask("/api/printer", {"design": large.id, "name": "Bambu Lab A1 mini"})[0] == 200
    assert ask("/api/printing/send", given)[0] == 200
    word = ask("/api/printing/confirm", {**given, "plate_empty": True})[1]["data"]["word"]
    (small.folder / "1" / "part.stl").write_bytes(maker.designs.version(large, 1).stl)
    assert ask("/api/printing/start", {**given, "word": word})[0] == 409
    assert ask("/api/printing/confirm", {**given, "plate_empty": True})[0] == 409

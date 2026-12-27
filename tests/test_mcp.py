"""An agent from outside: it speaks MCP with ``open-maker mcp``, and its design is in Open Maker's window and folder."""

from __future__ import annotations

import base64
import json
import os
import shlex
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import TRAY, a_program, draws

from open_maker import mcp_server
from open_maker.ai import INSTRUCTIONS
from open_maker.mcp_server import ABOUT, TOOLS, Link, NotThere, Visitors, how_to_draw, let_in
from open_maker.server import APP_HEADER, Maker, Server

Use = Callable[..., tuple[str, bool]]


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A browser that only writes down what it was asked to open."""

    opened, program = tmp_path / "opened", tmp_path / "browser"
    program = a_program(program, f"import sys\nwith open({str(opened)!r}, 'a') as file:\n    file.write(sys.argv[1] + '\\n')\n")
    monkeypatch.setenv("BROWSER", str(program))
    return opened


@pytest.fixture
def visitors(server: Server, monkeypatch: pytest.MonkeyPatch) -> Visitors:
    """The door of a running Open Maker, and it falls shut in a second instead of a minute."""

    monkeypatch.setattr(mcp_server, "HOLD_SECONDS", 1.0)
    monkeypatch.setattr(mcp_server.atexit, "register", lambda *_, **__: None)
    let_in(server)
    return next(iter(server.maker.door._turns.values()))  # type: ignore[return-value]


@pytest.fixture
def use(visitors: Visitors) -> Use:
    def used(name: str, by: str = "Codex", **given: Any) -> tuple[str, bool]:
        said = visitors.use(name, {**given, "by": by})
        return said.text, said.failed

    return used


def design_of(said: str) -> str:
    return said.splitlines()[0].removeprefix("Design: ")


# What the agent is told


def test_what_every_agent_reads_is_short_enough_and_names_the_tools() -> None:
    assert len(ABOUT) < 2000
    names = {tool["name"] for tool in TOOLS}
    assert names == {"how_to_draw", "list_designs", "read_design", "draw", "resize", "look", "check", "read_plugin", "filaments", "in_use", "steps", "open_window"}
    assert {"how_to_draw", "draw", "read_design", "open_window"} <= {word for word in names if f"`{word}`" in ABOUT}
    page = how_to_draw()
    assert "def build(p):" in page and "You are not in Open Maker's window" in page and "# How to work" in page


def test_each_tool_says_what_it_does_to_a_design() -> None:
    """Claude's directory asks for a title and for true hints, and agents ask the person by them."""

    hints = {tool["name"]: tool["annotations"] for tool in TOOLS}
    assert all(tool["title"] and tool["title"] == hints[tool["name"]]["title"] and len(tool["name"]) <= 64 for tool in TOOLS)
    assert {name for name, hint in hints.items() if hint["readOnlyHint"]} == {"how_to_draw", "list_designs", "read_design", "look", "check", "read_plugin"}
    assert {name for name, hint in hints.items() if hint["destructiveHint"]} == {"filaments", "in_use", "steps"}  # what was there before is gone


@pytest.mark.parametrize(("client", "called"), [({"name": "claude-code", "title": "Claude Code"}, "Claude Code"), ({"name": "local-agent-mode-plugin:open-maker:open-maker"}, "Claude"), ({"name": "codex"}, "codex"), ({}, ""), ({"name": 3}, "")])
def test_beside_a_design_stands_a_name_that_one_knows(client: dict[str, Any], called: str) -> None:
    assert mcp_server._called(client) == called


def test_an_agent_from_outside_gets_no_advertisement() -> None:
    page = how_to_draw()
    assert "“Download” has the files, STL and 3MF" in page
    for offer in ("Have it printed", "prints things to order", "you know no dates"):
        assert offer in INSTRUCTIONS.read_text(encoding="utf-8") and offer not in page


# In the Open Maker that runs


@draws
def test_a_design_from_outside_is_in_the_folder_the_list_and_the_talk(use: Use, server: Server, ask: Any, browser: Path) -> None:
    said, failed = use("draw", request="A tray for my pens", title="Pen tray", program=TRAY, change="First one")
    assert not failed
    design = design_of(said)
    assert ask(f"/api/designs/{design}")[1]["data"]["busy"] is True  # the page follows it, as if its own AI worked
    said, failed = use("resize", design=design, sizes={"width": 60})
    assert not failed and "your_answer" not in said  # the first drawing may be explained, a change gets one sentence
    assert not use("check", design=design)[1]
    said, failed = use("open_window", design=design)
    assert not failed and browser.read_text().startswith(f"{server.address}open/{design}?word=")
    whole = ask(f"/api/designs/{design}")[1]["data"]
    assert whole["busy"] is False and whole["design"]["title"] == "Pen tray" and whole["version"]["sizes"]["width"] == 60
    assert whole["talk"][0]["text"] == "A tray for my pens" and "Codex" in whole["talk"][1]["text"] and whole["talk"][1]["versions"] == [1, 2]
    assert (server.maker.designs.folder / design / "2/part.py").is_file()
    assert design in use("list_designs")[0] and "def build" in use("read_design", design=design)[0]


@draws
def test_the_window_opens_with_the_design(use: Use, server: Server, ask: Any) -> None:
    design = design_of(use("draw", title="Tray", program=TRAY, change="First")[0])
    status, page = ask(f"/open/{design}")
    assert status == 200 and f'src="/open/{design}.js"'.encode() in page
    status, script = ask(f"/open/{design}.js")
    assert status == 200 and f'"open-maker.design", "{design}"'.encode() in script
    assert ask("/open/nothing-here")[0] == 404 and ask("/open/%22);alert(1)//.js")[1].startswith(b"<!doctype html>")
    assert ask(f"/open/{design}", Sec_Fetch_Site="cross-site")[0] == 403
    assets = server.maker and Path(mcp_server.__file__).with_name("page") / "assets"
    assert any(b"open-maker.design" in file.read_bytes() for file in assets.glob("index-*.js"))  # the page still keeps it under this name


def test_four_failures_and_it_has_to_stop_also_if_it_begins_anew(use: Use, server: Server) -> None:
    for attempt in range(6):
        said, failed = use("draw", title="No good", program="PARAMS = {}", change="x")
        assert failed and ("four attempts" in said) == (attempt >= 4)
    assert len(server.maker.designs.all()) == 1  # all of it is about the one design that never came
    until = time.monotonic() + 5
    while server.maker.turns and time.monotonic() < until:
        time.sleep(0.05)
    assert not server.maker.turns
    assert "failed" in json.dumps(server.maker.designs.talk(server.maker.designs.open(server.maker.designs.all()[0]["id"])))


@draws
def test_stop_in_the_window_stops_it(use: Use, ask: Any) -> None:
    design = design_of(use("draw", title="Tray", program=TRAY, change="First")[0])
    assert ask("/api/stop", {"design": design})[0] == 200
    assert "pressed Stop" in use("resize", design=design, sizes={"width": 60})[0]
    time.sleep(0.8)
    whole = ask(f"/api/designs/{design}")[1]["data"]
    assert whole["busy"] is False and whole["talk"][-1]["trouble"] == "You stopped it."
    time.sleep(1.2)
    said, failed = use("resize", design=design, sizes={"width": 60})  # later the person may want it again
    assert not failed and '"your_answer": "One sentence of at most 25 words' in said


@draws
def test_an_agent_that_thinks_for_long_goes_on_with_the_same_message(use: Use, server: Server, ask: Any) -> None:
    """It was drawn as an answer to "(Asked in Claude Code)", which nobody had said."""

    def talk() -> list[dict[str, Any]]:
        return ask(f"/api/designs/{design}")[1]["data"]["talk"]

    def falls_silent() -> None:
        until = time.monotonic() + 10
        while server.maker.turns and time.monotonic() < until:
            time.sleep(0.05)

    design = design_of(use("draw", request="A tray for my pens", title="Tray", program=TRAY, change="First")[0])
    falls_silent()
    assert not use("resize", design=design, sizes={"width": 60})[1]
    for _ in ("while it works", "and when it is kept"):
        asked, answer = talk()
        assert asked["text"] == "A tray for my pens" and answer["versions"] == [1, 2] and answer["text"].count("Made by") == 1
        falls_silent()
    assert not use("resize", design=design, sizes={"width": 50}, request="A bit less wide")[1]  # a new wish is a new message
    assert [one["text"] for one in talk() if one["who"] == "you"] == ["A tray for my pens", "A bit less wide"]
    use("open_window", design=design)  # now it has finished
    assert not use("resize", design=design, sizes={"width": 45})[1]
    assert [one["text"] for one in talk() if one["who"] == "you"][-1] == "(Asked in Codex)"
    falls_silent()
    assert [one.get("versions") for one in talk() if one["who"] == "ai"] == [[1, 2], [3], [4]]


@draws
def test_only_one_ai_at_a_time_and_the_design_comes_back_by_itself(use: Use, server: Server, ask: Any) -> None:
    design = design_of(use("draw", title="Tray", program=TRAY, change="First")[0])
    server.maker.settings.set(agent_command=shlex.join([Path(sys.executable).as_posix(), "-c", "import sys; sys.stdin.read()"]), ai="agent")
    assert ask("/api/say", {"design": design, "message": "Rounder"})[1]["error"]["code"] == "busy"
    assert use("resize", by="Cursor", design=design, sizes={"width": 60}) == ("Codex is working on this design right now. Try again when it has finished.", True)
    time.sleep(2)
    server.maker.turns[design] = object()  # now somebody in the window is faster
    said, failed = use("resize", design=design, sizes={"width": 60})
    assert failed and "Open Maker's window" in said
    server.maker.turns.clear()


def test_nothing_is_looser(use: Use, server: Server, ask: Any, tmp_path: Path) -> None:
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_designs", "arguments": {}}}
    file = next(server.maker.settings.folder.glob("running-*.json"))
    assert sys.platform == "win32" or stat.S_IMODE(file.stat().st_mode) == 0o600  # there the home folder is closed to others
    word = json.loads(file.read_text())["word"]
    assert ask("/tools", call)[0] == 403 and ask("/tools", call, X_Maker_Word="a guess")[0] == 403
    assert ask("/tools", call, X_Maker_Word=word, Origin="https://a.example")[0] == 403
    assert ask("/tools", call, X_Maker_Word=word)[0] == 200
    for design in ("../settings", "..", "/etc", None, 3, "a/b"):
        assert use("read_design", design=design)[1] and use("resize", design=design, sizes={"a": 1})[1]
    escapes = f"import os\nPARAMS = {{}}\n\ndef build(p):\n    os.system('touch {tmp_path}/out')\n"
    assert use("draw", title="Out", program=escapes, change="x")[1] and not (tmp_path / "out").exists()
    assert use("sh", command="ls") == ("Open Maker has no such tool.", True) and use(["draw"])[1]  # type: ignore[arg-type]


def test_an_app_keeps_its_secret_and_no_browser_opens(maker: Any, browser: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_server.atexit, "register", lambda *_, **__: None)
    app = Server(0, maker, "a-secret-of-this-start")
    let_in(app)
    design = maker.designs.new("Tray")
    said = Visitors(app).use("open_window", {"design": design.id})
    assert "in its list" in said.text and not browser.exists()
    assert APP_HEADER not in next(maker.settings.folder.glob("running-*.json")).read_text()
    app.server_close()


# The program that the agent starts


class Agent:
    """As an agent does it: starts the program and speaks in lines."""

    def __init__(self, *more: str) -> None:
        self.process = subprocess.Popen([sys.executable, "-I", "-m", "open_maker", "mcp", *more], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.number = 0

    def ask(self, method: str, **params: Any) -> dict[str, Any]:
        self.number += 1
        self.tell(method, id=self.number, **params)
        said = json.loads(self.process.stdout.readline())  # type: ignore[union-attr]
        assert said["jsonrpc"] == "2.0" and said["id"] == self.number
        return said["result"] if "result" in said else said["error"]

    def tell(self, method: str, id: int | None = None, **params: Any) -> None:  # noqa: A002
        message = {"jsonrpc": "2.0", "method": method, "params": params, **({"id": id} if id else {})}
        self.process.stdin.write(json.dumps(message) + "\n")  # type: ignore[union-attr]
        self.process.stdin.flush()  # type: ignore[union-attr]

    def use(self, name: str, **given: Any) -> str:
        said = self.ask("tools/call", name=name, arguments=given)
        assert not said["isError"], said
        return said["content"][0]["text"]

    def leave(self) -> int:
        self.process.stdin.close()  # type: ignore[union-attr]
        return self.process.wait(20)


@pytest.fixture
def agents(tmp_path: Path, browser: Path) -> Iterator[Callable[[], Agent]]:
    del browser
    settings, came = tmp_path / "settings", []
    (tmp_path / "home").mkdir(exist_ok=True)

    def come(*where: str) -> Agent:
        came.append(Agent(*(where or ("--designs", str(tmp_path / "designs"))), "--settings", str(settings)))
        return came[-1]

    yield come
    for agent in came:
        agent.process.kill()
    for file in settings.glob("running-*.json"):
        os.kill(int(file.stem.removeprefix("running-")), signal.SIGTERM)


def test_an_agent_that_only_starts_up_starts_no_open_maker(agents: Callable[[], Agent], tmp_path: Path) -> None:
    agent = agents()
    hello = agent.ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "codex", "version": "1"})
    assert hello["protocolVersion"] == "2025-06-18" and hello["serverInfo"]["name"] == "open-maker" and hello["instructions"] == ABOUT
    agent.tell("notifications/initialized")
    assert agent.ask("ping") == {}
    assert [tool["name"] for tool in agent.ask("tools/list")["tools"]] == [tool["name"] for tool in TOOLS]
    guide = agent.ask("resources/list")["resources"][0]["uri"]
    assert "def build(p):" in agent.ask("resources/read", uri=guide)["contents"][0]["text"]
    assert agent.ask("server/discover")["code"] == -32601  # so a newer client knows which revision to speak
    assert agent.ask("initialize", protocolVersion="2031-01-01")["protocolVersion"] == "2025-11-25"
    assert agent.leave() == 0
    assert not (tmp_path / "settings").exists()


def test_it_finds_the_folder_that_was_chosen_on_the_page(agents: Callable[..., Agent], tmp_path: Path) -> None:
    (tmp_path / "chosen").mkdir()
    before = Maker(None, tmp_path / "settings")
    before.folder.use(str(tmp_path / "chosen"), False)
    before.designs.new("Tray")
    before.folder.close()
    before.engine.close()
    codex = agents("--no-browser")  # nothing about a folder
    codex.ask("initialize", protocolVersion="2025-11-25", clientInfo={"name": "codex"})
    assert "Tray" in codex.use("list_designs")
    assert not (tmp_path / "settings" / "None").exists()


@draws
def test_it_starts_open_maker_and_the_next_agent_uses_the_same(agents: Callable[[], Agent], tmp_path: Path) -> None:
    codex, cursor = agents(), agents()
    codex.ask("initialize", protocolVersion="2025-11-25", clientInfo={"name": "codex", "title": "Codex"})
    assert "# The program" in codex.use("how_to_draw")
    said = codex.use("draw", request="A tray", title="Tray", program=TRAY, change="First")
    design = design_of(said)
    picture = codex.ask("tools/call", name="look", arguments={"design": design})["content"][1]
    assert picture["mimeType"] == "image/png" and base64.b64decode(picture["data"]).startswith(b"\x89PNG")
    assert design in cursor.use("list_designs")
    assert len(list((tmp_path / "settings").glob("running-*.json"))) == 1
    codex.use("open_window", design=design)
    assert f"/open/{design}?word=" in (tmp_path / "opened").read_text()
    assert codex.leave() == 0  # and the window stays
    assert (tmp_path / "designs" / design / "1/part.stl").is_file()
    assert "Codex" in (tmp_path / "designs" / design / "talk.json").read_text()
    assert design in cursor.use("list_designs")


def test_what_one_that_ended_badly_left_behind_is_passed_over(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    stale = tmp_path / f"running-{ended.pid}.json"
    stale.write_text('{"tools": "http://127.0.0.1:9/tools", "word": "x"}')
    elsewhere = tmp_path / f"running-{os.getpid()}.json"
    elsewhere.write_text('{"tools": "http://evil.example/tools", "word": "x"}')
    hung = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])  # its number belongs to something else by now
    silent = tmp_path / f"running-{hung.pid}.json"
    silent.write_text('{"tools": "http://127.0.0.1:9/tools", "word": "x"}')
    monkeypatch.setattr(mcp_server, "AGAIN_SECONDS", 0.6)
    link, started = Link(tmp_path, tmp_path), []
    monkeypatch.setattr(link, "_start", lambda: started.append(1) or {"tools": "http://127.0.0.1:9/tools", "word": "x"})
    with pytest.raises(NotThere):
        link.call("list_designs", {})
    hung.kill()
    assert started and not stale.exists() and not silent.exists()


def test_keys_of_the_agent_are_not_passed_on(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CLAUDECODE", "PYTHONPATH"):
        monkeypatch.setenv(name, "x")
    passed = mcp_server._environment()
    assert passed["HOME"] and passed["PATH"] and not {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CLAUDECODE", "PYTHONPATH"} & set(passed)


def test_an_agent_that_open_maker_itself_started_gets_no_second_set_of_tools(tmp_path: Path) -> None:
    (tmp_path / f"running-{os.getpid()}.json").write_text('{"tools": "http://127.0.0.1:9/tools", "word": "x"}')  # as if this test were Open Maker
    agent = Agent("--settings", str(tmp_path))
    assert "maker" in agent.ask("initialize", protocolVersion="2025-06-18")["instructions"]
    assert agent.ask("tools/list") == {"tools": []} and agent.ask("tools/call", name="draw", arguments={})["code"] == -32601
    assert agent.leave() == 0


def test_one_that_nobody_uses_any_more_ends(visitors: Visitors, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    ended = []
    monkeypatch.setattr(mcp_server.time, "sleep", lambda _: None)
    monkeypatch.setattr(server, "shutdown", lambda: ended.append(1))
    monkeypatch.setattr(mcp_server, "ALONE_SECONDS", -1.0)
    visitors.end_when_alone()
    assert ended
    monkeypatch.undo()

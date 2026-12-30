"""An agent from outside: it speaks MCP with ``open-maker mcp``, and its design is in Open Maker's window and folder."""

from __future__ import annotations

import base64
import contextlib
import json
import os
import plistlib
import shlex
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from conftest import TRAY, a_program, draws

from open_maker import mcp_server, outside
from open_maker.ai import INSTRUCTIONS
from open_maker.engine.errors import MakerError
from open_maker.mcp_server import ABOUT, TOOLS, Link, NotThere, Visitors, how_to_draw, let_in
from open_maker.outside import Outside, to_front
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
    assert names == {"how_to_draw", "list_designs", "read_design", "draw", "resize", "look", "check", "read_plugin", "filaments", "in_use", "steps", "open_window", "plan_slice", "slice", "slice_status"}
    assert {"how_to_draw", "draw", "read_design", "open_window"} <= {word for word in names if f"`{word}`" in ABOUT}
    page = how_to_draw()
    assert "def build(p):" in page and "You are not in Open Maker's window" in page and "# How to work" in page


def test_each_tool_says_what_it_does_to_a_design() -> None:
    """Claude's directory asks for a title and for true hints, and agents ask the person by them."""

    hints = {tool["name"]: tool["annotations"] for tool in TOOLS}
    assert all(tool["title"] and tool["title"] == hints[tool["name"]]["title"] and len(tool["name"]) <= 64 for tool in TOOLS)
    assert {name for name, hint in hints.items() if hint["readOnlyHint"]} == {"how_to_draw", "list_designs", "read_design", "look", "check", "read_plugin", "plan_slice", "slice_status"}
    assert {name for name, hint in hints.items() if hint["destructiveHint"]} == {"filaments", "in_use", "steps"}  # what was there before is gone


@pytest.mark.parametrize(("client", "called"), [({"name": "claude-code", "title": "Claude Code"}, "Claude Code"), ({"name": "local-agent-mode-plugin:open-maker:open-maker"}, "Claude"), ({"name": "codex"}, "codex"), ({}, ""), ({"name": 3}, "")])
def test_beside_a_design_stands_a_name_that_one_knows(client: dict[str, Any], called: str) -> None:
    assert mcp_server._called(client) == called


def test_an_agent_from_outside_gets_no_advertisement() -> None:
    page = how_to_draw()
    assert "“Download” has the files, STL and 3MF" in page
    for offer in ("Order a print", "prints things to order", "you know no dates"):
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
def test_an_agent_from_outside_may_have_read_files(use: Use, server: Server) -> None:
    """So in this design the person is asked before a search on the web (ai/looking_up.py)."""

    design = design_of(use("draw", title="Tray", program=TRAY, change="First")[0])
    assert not server.maker.designs.alone(server.maker.designs.open(design))


@draws
def test_a_disk_that_is_full_for_a_moment_leaves_no_design_busy(use: Use, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    design = server.maker.designs.new("Tray").id

    def full(_: Any) -> None:
        raise MakerError(507, "disk_full", "The disk is full.")

    with monkeypatch.context() as now:
        now.setattr(server.maker.designs, "brings", full)
        assert use("draw", design=design, title="Tray", program=TRAY, change="First") == ("The disk is full.", True)
    assert not server.maker.turns
    assert not use("draw", design=design, title="Tray", program=TRAY, change="First")[1]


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


# Into the window of the app


class Window:
    """The page in the app's window, as far as it is needed here: it asks what is new, and says whether it went to a design."""

    def __init__(self, server: Server, goes: bool = True) -> None:
        self.server, self.goes, self.wishes, self.changed, self.at = server, goes, [], [], None
        threading.Thread(target=self.listen, daemon=True).start()

    def ask(self, **given: Any) -> dict[str, Any]:
        request = urllib.request.Request(f"{self.server.address}api/outside", json.dumps(given).encode(), {"Content-Type": "application/json", APP_HEADER: self.server.secret})
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.loads(answer.read())["data"]

    def listen(self) -> None:
        with contextlib.suppress(OSError, ValueError):  # the server is gone
            while True:
                news = self.ask(after=self.at)
                self.at = news["at"]
                self.changed += news["changed"]
                if news["wish"]:
                    self.wishes.append(news["wish"])
                    self.ask(number=news["wish"]["number"], went=self.goes)


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """The app: it isn't there until `comes`, and each start of it is only written down. Its folders are the usual ones of a home of its own."""

    monkeypatch.setattr(mcp_server.atexit, "register", lambda *_, **__: None)
    monkeypatch.setattr(mcp_server, "AT_ONCE_SECONDS", 0.5)
    monkeypatch.setattr(mcp_server, "SHOW_SECONDS", 1.0)
    monkeypatch.setattr(mcp_server, "APP_SECONDS", 3.0)
    settings, servers, me = tmp_path / "home" / "settings", [], os.getpid()
    monkeypatch.setattr(mcp_server, "usual_folder", lambda: settings)

    class App:
        path, starts, on_start = tmp_path / "Open Maker.app", 0, staticmethod(lambda: None)
        browser: list[str] = []  # what the browser was asked to open

        def an_open_maker(self, secret: str = "") -> Server:
            made = Maker(None, settings)
            made.ours.soon = lambda: None
            servers.append(Server(0, made, secret))
            threading.Thread(target=servers[-1].serve_forever, daemon=True).start()
            monkeypatch.setattr(mcp_server.os, "getpid", lambda: me if secret else os.getppid())  # two of them in one program: each needs a number that runs
            let_in(servers[-1])
            return servers[-1]

        def comes(self) -> None:
            monkeypatch.setattr(mcp_server.outside, "the_app", lambda: self.path)

        def to_front(self, at: Path) -> bool:
            assert at == self.path
            self.starts += 1
            self.on_start()
            return True

    one = App()
    monkeypatch.setattr(mcp_server.webbrowser, "open", lambda address: one.browser.append(address) or True)
    monkeypatch.setattr(mcp_server.outside, "the_app", lambda: None)
    monkeypatch.setattr(mcp_server.outside, "to_front", one.to_front)
    yield one
    for server in servers:
        server.shutdown()
        server.server_close()
        server.maker.engine.close()


def test_the_window_of_the_app_goes_to_the_design_and_comes_to_the_front(app: Any) -> None:
    app.comes()
    server = app.an_open_maker("a-secret-of-this-start")
    window, design = Window(server), server.maker.designs.new("Tray")
    said = Visitors(server).use("open_window", {"design": design.id, "by": "Claude"})
    assert said.text == "“Tray” is open in the window of the Open Maker app." and app.starts == 1 and not app.browser
    assert [(wish["design"], wish["title"], wish["by"]) for wish in window.wishes] == [(design.id, "Tray", "Claude")]
    assert APP_HEADER not in next(server.maker.settings.folder.glob("running-*.json")).read_text()


def test_nobody_is_taken_out_of_what_they_do(app: Any) -> None:
    app.comes()
    server = app.an_open_maker("a-secret-of-this-start")
    Window(server, goes=False)
    said = Visitors(server).use("open_window", {"design": server.maker.designs.new("Tray").id})
    assert "in the middle of something else" in said.text and "with a button to open it" in said.text and app.starts == 0


def test_a_closed_window_opens_and_one_that_never_answers_is_not_said_to_be_open(app: Any) -> None:
    app.comes()
    server = app.an_open_maker("a-secret-of-this-start")
    design = server.maker.designs.new("Tray").id
    app.on_start = lambda: Window(server)
    assert "is open in the window" in Visitors(server).use("open_window", {"design": design}).text and app.starts == 1
    other = app.an_open_maker("another-secret-of-this-start")
    app.on_start = lambda: None
    assert "did not go there by itself" in Visitors(other).use("open_window", {"design": design}).text
    assert other.maker.outside.hear({"after": 0, "number": 0})["wish"] is None  # nobody is taken there later


def ended(server: Server) -> bool:
    with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", server.server_port), timeout=0.5) as line:
        line.settimeout(0.5)
        line.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        return not line.recv(1)
    return True


def test_an_app_that_is_closed_is_started_and_the_one_in_the_background_ends(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(mcp_server.BACKGROUND, "yes")
    monkeypatch.setattr(mcp_server, "ALONE_LOOKS_SECONDS", 0.1)
    monkeypatch.setattr(mcp_server, "SHOW_SECONDS", 5.0)
    app.comes()
    behind = app.an_open_maker()
    design = behind.maker.designs.new("Tray").id
    servers: list[Server] = []
    windows: list[Window] = []

    def starts() -> None:
        if not servers:
            servers.append(app.an_open_maker("a-secret-of-this-start"))
            threading.Timer(1.5, lambda: windows.append(Window(servers[0]))).start()  # its page takes a while, and nobody may end meanwhile

    app.on_start = starts
    said = next(iter(behind.maker.door._turns.values())).use("open_window", {"design": design, "by": "Claude"})
    assert said.text == "“Tray” is open in the window of the Open Maker app." and not app.browser and not ended(behind)
    assert [wish["design"] for wish in windows[0].wishes] == [design]
    until = time.monotonic() + 8
    while not ended(behind) and time.monotonic() < until:
        time.sleep(0.1)
    assert ended(behind) and not ended(servers[0])
    app.an_open_maker()  # somebody types `open-maker` in the Terminal, too
    time.sleep(0.5)
    assert not ended(servers[0])  # the one of the app never goes by itself


def test_an_app_that_takes_long_gets_no_browser_page_that_would_die(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(mcp_server.BACKGROUND, "yes")
    monkeypatch.setattr(mcp_server, "APP_SECONDS", 0.5)
    monkeypatch.setattr(Visitors, "end_when_alone", lambda _: None)
    app.comes()
    behind = app.an_open_maker()
    design = behind.maker.designs.new("Tray").id
    said = Visitors(behind).use("open_window", {"design": design})
    assert "isn't ready yet" in said.text and f"open/{design}?word=" in said.text and app.starts == 1 and not app.browser


def test_two_designs_at_once_are_shown_one_after_the_other(app: Any) -> None:
    app.comes()
    server = app.an_open_maker("a-secret-of-this-start")
    window, visitors = Window(server), Visitors(server)
    designs = [server.maker.designs.new(title) for title in ("Hook", "Tray", "Cup")]
    with ThreadPoolExecutor() as calls:
        said = list(calls.map(lambda one: visitors.use("open_window", {"design": one.id}).text, designs))
    assert said == [f"“{one.title}” is open in the window of the Open Maker app." for one in designs]
    assert sorted(wish["title"] for wish in window.wishes) == ["Cup", "Hook", "Tray"]


def test_an_app_with_an_older_open_maker_is_not_waited_for(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Until 0.1.6 an Open Maker didn't write down whether an app started it, and its window can't go to a design."""

    monkeypatch.setenv(mcp_server.BACKGROUND, "yes")
    monkeypatch.setattr(Visitors, "end_when_alone", lambda _: None)
    app.comes()
    behind = app.an_open_maker()
    design = behind.maker.designs.new("Tray").id

    def older() -> None:
        old = app.an_open_maker("a-secret-of-this-start")
        monkeypatch.setattr(Visitors, "_in_our_window", lambda *_: "“Tray” is in its list, at the top.")
        file = max(old.maker.settings.folder.glob("running-*.json"), key=lambda one: one.stat().st_mtime)
        file.write_text(json.dumps({key: said for key, said in json.loads(file.read_text()).items() if key != "app"}))

    app.on_start = older
    begun = time.monotonic()
    said = Visitors(behind).use("open_window", {"design": design})
    assert said.text == "“Tray” is in its list, at the top." and time.monotonic() - begun < 2 and not app.browser


@pytest.mark.parametrize("why", ["no app", "it does not start", "own folders", "somebody started it", "somebody works there"])
def test_otherwise_it_is_the_browser_as_ever(why: str, app: Any, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    if why != "somebody started it":
        monkeypatch.setenv(mcp_server.BACKGROUND, "yes")
        monkeypatch.setattr(Visitors, "end_when_alone", lambda _: None)
    if why != "no app":
        app.comes()
    server = Server(0, maker) if why == "own folders" else app.an_open_maker()  # the maker of the test has some
    if why == "it does not start":
        monkeypatch.setattr(mcp_server.outside, "to_front", lambda _: False)
    if why == "somebody works there":  # their page is open in a browser. The app would end it
        threading.Thread(target=server.maker.outside.hear, args=({},), daemon=True).start()
        time.sleep(0.2)
    design = server.maker.designs.new("Tray").id
    said = Visitors(server).use("open_window", {"design": design})
    assert "in their browser" in said.text and f"open/{design}?word=" in app.browser[0]
    assert app.starts == 0
    if why == "own folders":  # The app fixture stops its own servers before closing their sockets.
        server.server_close()


@draws
def test_the_window_hears_of_each_change_at_once(use: Use, visitors: Visitors, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    hears = server.maker.outside.hear
    design = design_of(use("draw", title="Tray", program=TRAY, change="First")[0])
    use("open_window", design=design)
    at = server.maker.outside._at
    monkeypatch.setattr(mcp_server, "HOLD_SECONDS", 60.0)
    monkeypatch.setattr(mcp_server, "RESIZED_SECONDS", 0.5)
    news: list[dict[str, Any]] = []
    asking = threading.Thread(target=lambda: news.append(hears({"after": at})))
    asking.start()
    use("resize", design=design, sizes={"width": 60}, request="Make it wider.")
    assert server.maker.outside._at >= at + 2  # when it begins, and again when the version is there
    asking.join(10)
    assert news[0]["changed"] == [design] and news[0]["at"] > at
    whole = server.maker.whole(server.maker.designs.open(design))
    assert whole["version"]["sizes"]["width"] == 60 and whole["talk"][-2]["text"] == "Make it wider." and whole["talk"][-1]["versions"] == [2]
    until = time.monotonic() + 5
    while server.maker.turns and time.monotonic() < until:
        time.sleep(0.05)
    assert not server.maker.turns  # after a size alone nobody waits a minute for their sliders


def test_nothing_but_the_app_itself_is_started(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started, around = [], {}
    monkeypatch.setattr(outside.subprocess, "run", lambda command, env, **_: started.append(command) or around.update(env) or subprocess.CompletedProcess(command, 0))
    monkeypatch.setenv(mcp_server.BACKGROUND, "yes")
    app = tmp_path / "home" / "Applications" / "Open Maker.app"
    assert to_front(app)
    assert started[0][-1] == str(app) and len(started[0]) == (2 if sys.platform == "win32" else 3)  # no design, no file and no address goes with it
    assert "PATH" in around and not any(name.startswith("OPEN_MAKER_") for name in around)  # a Mac hands it on, and the app's Open Maker is none in the background
    if sys.platform != "darwin":
        return
    monkeypatch.setattr(outside, "Path", lambda at="", *more: tmp_path / "everybody" if at == "/Applications" else Path(at, *more))
    monkeypatch.setattr(outside.Path, "home", lambda: tmp_path / "home", raising=False)
    assert outside.the_app() is None
    (app / "Contents").mkdir(parents=True)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "somebody.else"}))
    assert outside.the_app() is None
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": outside.APP_ID}))
    assert outside.the_app() == app
    assert f"appId: {outside.APP_ID}\n" in (Path(__file__).parents[1] / "desktop" / "electron-builder.yml").read_text(encoding="utf-8")


def test_a_page_that_has_just_come_hears_only_of_what_comes() -> None:
    there = Outside()
    there.changed("tray")
    monkey = threading.Timer(0.1, there.changed, ["hook"])
    monkey.start()
    assert there.hear({}) == {"at": 2, "changed": ["hook"], "wish": None}
    assert there.hear({"after": 0})["changed"] == ["tray", "hook"]
    threading.Timer(0.1, there.changed, ["hook"]).start()
    assert there.hear({"after": 99})["at"] == 3  # Open Maker has started anew, and counts from the beginning
    assert there.hear({"number": 7, "went": True}) == {}  # nobody asked for that one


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

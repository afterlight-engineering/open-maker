"""From a reviewed slice to the end of a print, on a printer that is only pretended. So it runs everywhere, without a slicer or a machine."""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, get_args

import pytest
from conftest import Ask
from pretend import FAULTS, PretendPrinter
from test_local_slicing import Local, engine  # noqa: F401 - a fixture
from test_plugins import GitHub, allow, install, one, over
from test_printers import MINI, a_block

from open_maker.engine.errors import MakerError
from open_maker.printing import stdio
from open_maker.printing.sockets import ErrorKind, Printing
from open_maker.printing.start import Starts
from open_maker.server import Maker
from open_maker.turn import TOOLS

NAME = "pretend-printer"
CALLS = {name: f"do_{name}" for name in ("state", "loaded", "can", "send", "start", "pause", "go_on", "stop", "light")}
PEER = """
import json, sys, time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from pretend import PretendPrinter

printer = PretendPrinter(lambda: float(Path("clock").read_text()))
for line in sys.stdin:
    ask = json.loads(line)
    if ask["method"] == "initialize":
        result = {"protocolVersion": ask["params"]["protocolVersion"]}
    elif ask["method"] == "notifications/initialized":
        continue
    else:
        name, args = ask["params"]["name"].removeprefix("do_"), ask["params"]["arguments"]
        with Path("log").open("a") as log:
            print(name, file=log)
        mode = Path("mode").read_text()
        if mode == f"{name} dies":
            sys.exit(1)
        if mode == f"{name} hangs":
            time.sleep(30)
        if name == "send":
            args["file"] = Path(args["file"])
            Path("sent").write_bytes(args["file"].read_bytes())
        value = getattr(printer, name)(**args)
        value = sorted(value) + ["camera"] if isinstance(value, set) else value
        result = {"structuredContent": {"value": "nonsense"} if mode == f"{name} is odd" else value if isinstance(value, dict) else {"value": value}}
    print(json.dumps({"jsonrpc": "2.0", "id": ask["id"], "result": result}), flush=True)
"""


# The printer that is pretended, and the word


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def pretend(clock: Clock) -> PretendPrinter:
    return PretendPrinter(clock)


@pytest.fixture
def sent(tmp_path: Path, pretend: PretendPrinter) -> str:
    file = tmp_path / "cube.gcode"
    file.write_bytes(b"fixture")
    return pretend.send(file)


@pytest.mark.parametrize("kind", get_args(ErrorKind))
def test_it_can_fail_in_each_of_the_ten_ways(kind: ErrorKind, clock: Clock, pretend: PretendPrinter, sent: str) -> None:
    printer: Printing = pretend
    assert set(FAULTS) == set(get_args(ErrorKind)) and len(FAULTS) == 10
    starts = Starts(printer, clock)
    starts.start(sent, starts.confirm(sent))
    clock.now = 6
    pretend.fail(kind)
    state = pretend.state()
    assert state["error"] == {"kind": kind, "code": f"pretend_{kind}", "says": FAULTS[kind]}
    assert (state["state"], state["done"]) == (("unseen", None) if kind == "no_answer" else ("failed", 0.5))
    clock.now = 30
    assert pretend.state() == state


def test_the_word_is_for_this_file_and_counts_once(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    word = starts.confirm(sent)
    for name, given in ((sent, None), (sent, ""), (sent, "wrong"), (sent, "✓"), (sent, 1), ("another.gcode", word)):
        with pytest.raises(MakerError, match="Confirm this print"):
            starts.start(name, given)
        assert pretend.state()["state"] == "ready"
    starts.start(sent, word)
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start(sent, word)
    assert pretend.state()["state"] == "heating"


def test_a_newer_word_takes_the_place_of_the_old_one_and_ends_after_two_minutes(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    old, current = starts.confirm(sent), starts.confirm(sent)
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start(sent, old)
    clock.now = 120
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start(sent, current)
    fresh = starts.confirm(sent)
    clock.now = 239.99
    starts.start(sent, fresh)
    assert pretend.state()["state"] == "heating"


def test_a_start_that_fails_uses_the_word_up(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    word = starts.confirm("never-sent.gcode")
    with pytest.raises(MakerError, match="Send the file"):
        starts.start("never-sent.gcode", word)
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start("never-sent.gcode", word)


def test_two_presses_at_once_start_one_print(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    word = starts.confirm(sent)

    def press(_: int) -> str:
        try:
            starts.start(sent, word)
        except MakerError as exc:
            return exc.code
        return "started"

    with ThreadPoolExecutor(max_workers=2) as both:
        assert sorted(both.map(press, range(2))) == ["confirm_print", "started"]


# Through the server and the plugin's own program


@pytest.fixture
def plugin(maker: Maker) -> Path:
    maker.plugins._get = GitHub({
        ".claude-plugin/plugin.json": json.dumps({"name": NAME}),
        ".mcp.json": json.dumps({"mcpServers": {"local": {"command": sys.executable, "args": ["peer.py", str(Path(__file__).parent)]}}}),
        "open-maker.json": json.dumps({"fills": "printer", "server": "local", "calls": CALLS}),
        "peer.py": PEER,
    })
    install(maker.plugins, None, f"somebody/{NAME}")
    folder = maker.plugins.printing("printer")[NAME].folder
    (folder / "clock").write_text("0")
    (folder / "mode").write_text("")
    return folder


@pytest.fixture
def opened(ask: Ask, maker: Maker, plugin: Path) -> dict[str, Any]:
    allow(maker.plugins, NAME)
    status, answer = ask("/api/printing/open", {"printer": NAME})
    assert status == 200, answer
    return answer["data"]


@pytest.fixture
def job(maker: Maker, engine: Local) -> dict[str, Any]:  # noqa: F811
    """A slice as somebody reviewed it."""

    design = a_block(maker, 25, 15, 10)
    return {**maker.post("/api/printing/slice", {"design": design.id, "number": 1, "material": "PLA"}), "design": design}


def seen(plugin: Path) -> list[str]:
    return (plugin / "log").read_text().splitlines()


def process(maker: Maker) -> Any:
    assert maker.prints._open
    return maker.prints._open.printer.client.process


def test_from_a_reviewed_slice_to_the_end_of_the_print(ask: Ask, maker: Maker, plugin: Path, opened: dict[str, Any], job: dict[str, Any]) -> None:
    assert opened["state"]["state"] == "ready" and opened["can"] == ["light", "pause", "stop"]
    assert opened["loaded"] == [{"slot": 1, "material": "PLA", "colour": "#e8e4d8"}]
    this = {"printer": opened["id"], "job": job["job"]}

    def does(action: str, **more: Any) -> tuple[int, Any]:
        return ask(f"/api/printing/{action}", {**this, **more})

    assert does("confirm", plate_empty=True)[0] == 409  # it isn't on the printer yet
    assert does("send")[0] == does("send")[0] == 200
    assert (plugin / "sent").read_bytes() == maker.slicing.read(job["job"]) == b"fixture"
    assert does("confirm")[0] == 422
    for word in ({}, {"word": "wrong"}):
        assert does("start", **word)[0] == 403
    word = does("confirm", plate_empty=True)[1]["data"]["word"]
    assert does("start", word=word)[0] == 200
    assert does("start", word=word)[0] == 403  # the same word a second time
    assert does("state")[1]["data"]["state"]["state"] == "heating"

    (plugin / "clock").write_text("6")
    assert does("pause")[1]["data"]["state"]["state"] == "paused"
    assert does("light", on=True)[0] == 200 and does("light", on="yes")[0] == 422
    state = does("go-on")[1]["data"]["state"]
    assert (state["state"], state["done"], state["layer"]) == ("printing", 0.5, 4)
    (plugin / "clock").write_text("10")
    state = does("state")[1]["data"]["state"]
    assert (state["state"], state["done"], state["seconds_left"]) == ("done", 1, 0)
    assert seen(plugin).count("send") == seen(plugin).count("start") == 1

    program = process(maker)
    assert does("close")[0] == 200 and program.poll() is not None
    assert does("state")[0] == 404


def test_listing_starts_nothing_and_the_usual_permission_counts(ask: Ask, maker: Maker, plugin: Path) -> None:
    listed = ask("/api/printing")[1]["data"]
    assert listed["printers"] == [{"id": NAME, "allowed": False}] and NAME not in [one["id"] for one in listed["slicers"]]
    assert ask("/api/printing/open", {"printer": NAME})[0] == 403
    assert one(maker.plugins.all(), NAME)["fills"] == "printer"
    allow(maker.plugins, NAME)
    assert ask("/api/printing/open", {"slicer": NAME})[0] == 404  # a printer is no slicer
    for unknown in ("nobody", None, ["x"]):
        assert ask("/api/printing/open", {"printer": unknown})[0] == 404
    assert not maker.plugins.programs() and not (plugin / "log").exists()  # no AI gets its tools


@pytest.mark.parametrize("what", ["off", "remove", "revoke", "close"])
def test_its_program_ends_when_it_may_not_run_any_more(what: str, ask: Ask, maker: Maker, opened: dict[str, Any]) -> None:
    program = process(maker)
    if what == "off":
        maker.plugins.switch(NAME, False)
    elif what == "remove":
        maker.plugins.remove(NAME)
        over(maker.plugins)
    elif what == "revoke":
        maker.plugins.allow(NAME, False)
    else:
        maker.prints.close()  # as when Open Maker ends
        assert ask("/api/printing/open", {"printer": NAME})[0] == 503
    assert program.poll() is not None
    assert ask("/api/printing/light", {"printer": opened["id"], "on": True})[0] == 404


@pytest.mark.parametrize("how", ["dies", "hangs"])
@pytest.mark.parametrize("action", ["state", "send", "start"])
def test_one_that_gives_no_answer_is_unseen_and_hears_nothing_twice(how: str, action: str, ask: Ask, maker: Maker, plugin: Path, opened: dict[str, Any], job: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    assert stdio.ANSWER_SECONDS == 10
    this, program = {"printer": opened["id"], "job": job["job"], "plate_empty": True}, process(maker)
    if action == "start":
        assert ask("/api/printing/send", this)[0] == 200
        this["word"] = ask("/api/printing/confirm", this)[1]["data"]["word"]
    assert maker.prints._open
    monkeypatch.setattr(maker.prints._open.printer.client, "_timeout", 1)  # nobody waits for the ten seconds here
    (plugin / "mode").write_text(f"{action} {how}")
    before = time.monotonic()
    status, answer = ask(f"/api/printing/{action}", this)
    assert time.monotonic() - before < 8
    assert status == (200 if action == "state" else 503)
    (plugin / "mode").write_text("")
    for _ in range(2):
        status, answer = ask("/api/printing/state", this)
        assert status == 200 and answer["data"]["state"]["state"] == "unseen" and answer["data"]["can"] == []
        assert answer["data"]["state"]["error"] == {"kind": "no_answer", "code": "printer_unseen", "says": "I can't see the printer. Try opening it again."}
    assert ask(f"/api/printing/{action}", this)[0] == {"state": 200, "send": 503, "start": 403}[action]
    assert seen(plugin).count(action) == (2 if action == "state" else 1)  # one of them when it was opened
    assert ask("/api/printing/close", this)[0] == 200 and program.poll() is not None


@pytest.mark.parametrize("change", ["printer", "design"])
def test_what_changed_since_the_review_is_neither_sent_nor_started(change: str, ask: Ask, maker: Maker, plugin: Path, opened: dict[str, Any], job: dict[str, Any]) -> None:
    this = {"printer": opened["id"], "job": job["job"], "plate_empty": True}
    assert ask("/api/printing/send", this)[0] == 200
    word = ask("/api/printing/confirm", this)[1]["data"]["word"]
    if change == "printer":
        maker.post("/api/printer", {"name": MINI})
    else:
        other = a_block(maker, 9, 9, 9)
        (job["design"].folder / "1" / "part.stl").write_bytes(maker.designs.version(other, 1).stl)
    for action in ("start", "confirm", "send"):
        assert ask(f"/api/printing/{action}", {**this, "word": word})[0] == 409
    assert "start" not in seen(plugin)


def test_an_answer_that_makes_no_sense_is_refused(ask: Ask, maker: Maker, plugin: Path, opened: dict[str, Any]) -> None:
    for call in ("state", "can", "loaded"):
        (plugin / "mode").write_text(f"{call} is odd")
        assert ask("/api/printing/state", {"printer": opened["id"]})[0] == 502
    assert ask("/api/printing/state", {"printer": "another"})[0] == 404


def test_no_ai_can_start_or_heat_anything() -> None:
    words = " ".join(one["name"] for one in TOOLS)
    assert not [word for word in ("print_", "start", "heat", "send", "confirm") if word in words]

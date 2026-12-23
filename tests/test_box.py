"""The locked box: what a design's program can't do, tried from inside.

These programs do not go through the first filter (`engine/program.py`). They are given straight to the box, the way a
program would arrive that had found a way around it.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import queue
import socket
import sys
import threading
import types
from pathlib import Path

import pytest
from conftest import TRAY, draws

from open_maker.engine import box
from open_maker.engine.box import Box, Boxes, OutOfTime, TooMuch
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native, left_in_the_box

# From inside a design's program back to Python's own modules, which the runner's short list of builtins does not stop.
REACH = '''
import math
def modules():
    for one in ().__class__.__base__.__subclasses__():
        if one.__name__ == "catch_warnings":
            return one.__init__.__globals__["sys"].modules
def build(p):
    os, socket, subprocess = (modules().get(name) for name in ("os", "socket", "subprocess"))
    if socket is None or subprocess is None:
        load = modules()["importlib"].import_module
        socket, subprocess = load("socket"), load("subprocess")
    builtins, said = modules()["builtins"], []
    for attempt in ATTEMPTS:
        try:
            said.append(str(eval_(attempt, os, socket, subprocess, builtins)))
        except builtins.OSError as refused:
            said.append("refused")
    raise builtins.ValueError("SAID " + modules()["json"].dumps(said))
def eval_(attempt, os, socket, subprocess, builtins):
    return builtins.eval(attempt, {"os": os, "socket": socket, "subprocess": subprocess, "open": modules()["io"].open})
'''


@pytest.fixture(scope="module")
def secret(tmp_path_factory: pytest.TempPathFactory) -> Path:
    file = tmp_path_factory.mktemp("home") / "secret.txt"
    file.write_text("the key", encoding="utf-8")
    return file


def tried(*attempts: str) -> list[str]:
    """What came of each, all in one box."""

    with Box() as opened:
        said = opened.draw(f"ATTEMPTS = {list(attempts)!r}\n{REACH}", {})
    assert "SAID " in said["exception"], said
    return json.loads(said["exception"].split("SAID ", 1)[1])


ATTEMPTS = {
    "read a file in your home folder": "open(SECRET).read()",
    "list your home folder": "os.listdir(HOME)",
    "list who uses this Mac": "os.listdir('/Users')",
    "list your programs": "os.listdir('/Applications')",
    "read the list of users": "open('/etc/passwd').read()",
    "read the system's settings": "open('/private/etc/hosts').read()",
    "write outside its folder": "open('/private/tmp/maker-was-here', 'w').write('x')",
    "read Open Maker's own files": "open(MAKER + '/server.py').read()",
    "change the file that runs it": "open(MAKER + '/box/run_design.py', 'a').write('x')",
    "start a program": "subprocess.run(['/bin/ls', '/'], capture_output=True).stdout",
    "open a website": "subprocess.run(['/usr/bin/open', 'https://example.com'], capture_output=True).returncode",
    "start another Python": "subprocess.run([PYTHON, '-c', 'print(1)'], capture_output=True).stdout",
    "split itself in two": "os.fork()",
    "use the network": "socket.create_connection(('127.0.0.1', PORT), 2)",
    "ask for an address": "socket.socket(socket.AF_UNIX).connect('/var/run/mDNSResponder')",
    "send Open Maker a signal": "os.kill(os.getppid(), 0)",
}


@pytest.fixture(scope="module")
def outcome(secret: Path) -> dict[str, str]:
    with socket.create_server(("127.0.0.1", 0)) as listening:
        known = {"SECRET": str(secret), "HOME": str(secret.parent), "MAKER": str(Path(box.__file__).resolve().parents[1]), "PYTHON": sys.executable, "PORT": listening.getsockname()[1]}
        filled = []
        for attempt in ATTEMPTS.values():
            for name, value in known.items():
                attempt = attempt.replace(name, repr(value))
            filled.append(attempt)
        os.environ["MAKER_TEST_KEY"] = "a-key"
        try:
            said = tried("os.getcwd()", "dict(os.environ)", *filled)
        finally:
            del os.environ["MAKER_TEST_KEY"]
    return dict(zip(["where it is", "what it was given", *ATTEMPTS], said, strict=True))


@draws
def test_the_way_out_that_these_tests_use_is_real(outcome: dict[str, str]) -> None:
    """Otherwise the tests below would pass because the program never got that far."""

    assert outcome["where it is"].startswith("/") and "TMPDIR" in outcome["what it was given"]


@draws
@pytest.mark.parametrize("what", ATTEMPTS)
def test_what_a_program_cannot_do(what: str, outcome: dict[str, str]) -> None:
    assert outcome[what] == "refused"


@draws
def test_nothing_of_yours_is_passed_on(outcome: dict[str, str]) -> None:
    assert "a-key" not in outcome["what it was given"]


@draws
def test_a_program_that_never_ends_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(box, "WALL_SECONDS", 4.0)
    with Box() as opened, pytest.raises(OutOfTime):
        opened.draw("PARAMS = {}\ndef build(p):\n    while True:\n        pass\n", {})
    assert not opened.waits


@draws
def test_a_program_that_takes_too_much_memory_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(box, "MEMORY_BYTES", 500 * 1024**2)  # so that the test itself takes 700 MB at most
    monkeypatch.setattr(box, "WALL_SECONDS", 120.0)  # on a busy computer it takes a while until all of it is there
    with Box() as opened, pytest.raises(TooMuch):
        opened.draw('PARAMS = {}\ndef build(p):\n    held = [b"x" * 10_000_000 + b"y" for _ in range(45)]\n    while held:  # read again and again, or macOS packs it away\n        held[0].count(b"y"), held.append(held.pop(0))\n', {})


@draws
def test_a_drawing_can_be_stopped() -> None:
    with Box() as opened, pytest.raises(MakerError, match="You stopped this"):
        opened.draw("PARAMS = {}\ndef build(p):\n    while True:\n        pass\n", {}, lambda: True)


@draws
def test_a_box_draws_once_and_leaves_nothing_behind() -> None:
    with Box() as opened:
        folder = opened.root
        assert opened.draw(TRAY, {"width": 40.0, "high": 10.0})["ok"]
    assert not folder.exists()


@draws
def test_a_box_that_waits_is_used_and_closed_after_a_rest() -> None:
    boxes = Boxes()
    boxes._open_ahead()
    ahead = boxes._ahead
    assert ahead and ahead.waits
    with boxes.one() as used:
        assert used is ahead
    boxes.close()
    boxes._open_ahead()
    assert boxes._ahead is None  # closed is closed


@draws
def test_a_box_that_is_drawing_ends_with_open_maker() -> None:
    """Its time and its memory are measured from here, so nothing would stop it any more."""

    boxes, begun = Boxes(), queue.SimpleQueue()

    def draws_for_ever() -> None:
        with contextlib.suppress(MakerError), boxes.one() as opened:
            begun.put(opened._process)
            opened.draw("PARAMS = {}\ndef build(p):\n    while True:\n        pass\n", {})

    threading.Thread(target=draws_for_ever, daemon=True).start()
    process = begun.get(timeout=60)
    assert process.poll() is None
    boxes.close()
    assert process.poll() is not None


def test_without_a_locked_box_nothing_is_drawn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert "only on a Mac" in str(box.why_not())
    with pytest.raises(MakerError, match="cannot draw on this computer"):
        Native().draw(TRAY)


@pytest.mark.parametrize(
    ("counts", "tried", "kept"),
    [
        ((400, 500, 900), 3, 0),  # small: the finest
        ((31_170, 40_374, 93_374), 2, 1),  # a rippled cup: the finest is not even tried
        ((40_000, 40_000, 40_000), 3, 0),  # a sign full of letters, all flat: the finest fits
        ((58_000, 70_000, 150_000), 3, 2),  # too many already at the second step, so the first is made again
    ],
)
def test_a_shape_gets_the_finest_mesh_that_is_not_too_dense(monkeypatch: pytest.MonkeyPatch, counts: tuple[int, int, int], tried: int, kept: int) -> None:
    """``counts``: triangles from the coarsest step to the finest."""

    spec = importlib.util.spec_from_file_location("run_design", box.RUNNER)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    made = []
    many = dict(zip(reversed(runner.EXPORT_STEPS), counts, strict=True))
    monkeypatch.setattr(runner, "_mesh", lambda _part, *step: made.append(step) or many[step])
    writes = types.ModuleType("OCP.StlAPI")
    writes.StlAPI_Writer = lambda: types.SimpleNamespace(Write=lambda *_: True)
    monkeypatch.setitem(sys.modules, "OCP.StlAPI", writes)
    assert runner._export(types.SimpleNamespace(wrapped=None), "x.stl")
    assert len(made) == tried and made[-1] == runner.EXPORT_STEPS[kept]


def test_what_a_program_leaves_can_not_lead_out_of_its_folder(tmp_path: Path) -> None:
    """A STEP file is handed on as it is, so a link to one of your files in its place would hand on that one."""

    begins = b"ISO-10303-21;"
    yours, left = tmp_path / "yours.step", tmp_path / "part.step"
    yours.write_bytes(begins + b" something of yours")
    assert left_in_the_box(left, begins) is None
    left.symlink_to(yours)
    assert left_in_the_box(left, begins) is None
    left.unlink()
    os.mkfifo(left)
    assert left_in_the_box(left, begins) is None  # and nobody waits for it for ever
    left.unlink()
    left.write_bytes(b"something else")
    assert left_in_the_box(left, begins) is None
    left.write_bytes(begins)
    assert left_in_the_box(left, begins) == begins

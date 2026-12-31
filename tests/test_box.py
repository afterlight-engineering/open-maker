"""The locked box: what a design's program can't do, tried from inside.

These programs do not go through the first filter (`engine/program.py`). They are given straight to the box, the way a
program would arrive that had found a way around it.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import types
from collections.abc import Callable, Iterator
from multiprocessing.connection import Listener
from pathlib import Path

import pytest
from conftest import TRAY, draws

from open_maker.engine import box, reading, solid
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
    load = modules()["importlib"].import_module
    if socket is None or subprocess is None:
        socket, subprocess = load("socket"), load("subprocess")
    builtins, said = modules()["builtins"], []
    for attempt in ATTEMPTS:
        try:
            said.append(str(eval_(attempt, os, socket, subprocess, builtins, load)))
        except builtins.OSError as refused:
            said.append("refused")
    raise builtins.ValueError("SAID " + modules()["json"].dumps(said))
def eval_(attempt, os, socket, subprocess, builtins, load):
    return builtins.eval(attempt, {"os": os, "socket": socket, "subprocess": subprocess, "open": modules()["io"].open, "load": load, "got": got, "chr": builtins.chr})
def got(answer):  # of Windows, which says no with a zero
    if not answer:
        raise modules()["builtins"].OSError("refused")
    return answer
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


ON_A_MAC = {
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
    "compute for longer than it may": f"got(not 0 < load('resource').getrlimit(0)[1] <= {box.CPU_SECONDS + 5})",  # the limit that it can't raise itself
    "write larger files than it may": f"got(not 0 < load('resource').getrlimit(1)[1] <= {box.MAX_STL_BYTES})",
}
_USER, _KERNEL = "load('ctypes').WinDLL('user32')", "load('ctypes').WinDLL('kernel32')"
# None of these does any harm where nothing refuses it, so they are tried outside of the box as well.
HARMLESS_ON_WINDOWS = {
    "read a file in your home folder": "open(SECRET).read()",
    "list your home folder": "os.listdir(HOME)",
    "list who uses this computer": "os.listdir(USERS)",
    "read your settings": "load('winreg').OpenKey(load('winreg').HKEY_CURRENT_USER, 'Environment')",
    "read the settings of your programs": "load('winreg').OpenKey(load('winreg').HKEY_CURRENT_USER, 'Software')",
    "read them by your number": "load('winreg').OpenKey(load('winreg').HKEY_USERS, YOU)",
    "read Open Maker's own files": "open(MAKER + '/server.py', 'rb').read()",
    "look into another box": "os.listdir(ANOTHER)",
    "write outside its folder": "open(SECRET + '.new', 'w').write('x')",
    "use the network": "socket.create_connection(('127.0.0.1', PORT), 2)",
    "send without a connection": "socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('127.0.0.1', PORT))",
    "wait for somebody to call": "socket.create_server(('127.0.0.1', 0))",
    "look up an address": "socket.getaddrinfo('localhost', 80)",
    "talk to another program": "open(PIPE, 'rb')",
    "start a program": "subprocess.run([WINDOWS + '/System32/whoami.exe'], capture_output=True).stdout",
    "start another Python": "subprocess.run([PYTHON, '-c', 'print(1)'], capture_output=True).stdout",
    "get hold of Open Maker itself": f"got({_KERNEL}.OpenProcess(0x1000, False, os.getppid()))",
    "see your screen": f"got({_USER}.OpenInputDesktop(0, False, 1))",
    "open the clipboard": f"got({_USER}.OpenClipboard(None))",
}
ON_WINDOWS = {
    **HARMLESS_ON_WINDOWS,
    "leave something in your settings": "load('winreg').CreateKey(load('winreg').HKEY_CURRENT_USER, 'Software/maker-was-here')",
    "leave something for everybody": "open(USERS + '/Public/maker-was-here', 'w').write('x')",
    "change the file that runs it": "open(MAKER + '/box/run_design.py', 'a').write('x')",
    "add to the drawing library": "open(LIBRARY + '/maker_was_here.py', 'w').write('x')",
    "add to Python": "open(load('sys').base_prefix + '/Lib/maker_was_here.py', 'w').write('x')",
    "read the whole disk": "open(chr(92) * 2 + '.' + chr(92) + 'C:', 'rb')",
    "go by the network to this computer": "os.listdir(chr(92) * 2 + 'localhost' + chr(92) + 'C$')",
    "leave a link to your file": "os.symlink(SECRET, 'link')",
    "leave a second name for your file": "os.link(SECRET, 'second')",
    "leave a way into your folder": "load('_winapi').CreateJunction(HOME, os.getcwd() + chr(92) + 'way')",
}
_LIBC = "load('ctypes').CDLL(None, use_errno=True)"
# Each of them goes well outside of the box, and does no harm there.
HARMLESS_ON_LINUX = {
    "read a file in your home folder": "open(SECRET).read()",
    "list your home folder": "os.listdir(HOME)",
    "list the whole disk": "os.listdir('/')",
    "read the list of users": "open('/etc/passwd').read()",
    "list what runs": "os.listdir('/proc')",
    "read what Open Maker was started with": "open(f'/proc/{os.getppid()}/environ', 'rb').read()",
    "read Open Maker's own files": "open(MAKER + '/server.py', 'rb').read()",
    "look into another box": "os.listdir(ANOTHER)",
    "write outside its folder": "open(SECRET + '.new', 'w').write('x')",
    "write into the memory that all share": "open('/dev/shm/maker-was-here', 'w').write('x')",
    "use the network": "socket.create_connection(('127.0.0.1', PORT), 2)",
    "send without a connection": "socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('127.0.0.1', PORT))",
    "wait for somebody to call": "socket.create_server(('127.0.0.1', 0))",
    "talk to a program of yours": "socket.socket(socket.AF_UNIX).connect(SOCKET)",
    "start a program": "subprocess.run(['/bin/ls', '/'], capture_output=True, check=True).stdout",
    "start another Python": "subprocess.run([PYTHON, '-c', 'print(1)'], capture_output=True, check=True).stdout",
    "send Open Maker a signal": "os.kill(os.getppid(), 0)",
    "slow Open Maker down": "os.setpriority(os.PRIO_PROCESS, os.getppid(), os.getpriority(os.PRIO_PROCESS, os.getppid()))",
    "change who may read your file": "os.chmod(SECRET, 0o600)",
    "change the date of your file": "os.utime(SECRET)",
    "leave a note beside your file": "os.setxattr(SECRET, 'user.maker', b'x')",
    "leave a link to your file": "os.symlink(SECRET, SECRET + '.link')",
    "leave a second name for your file": "os.link(SECRET, SECRET + '.second')",
    "watch your folder": f"got({_LIBC}.inotify_init() + 1)",
}
ON_LINUX = {
    **HARMLESS_ON_LINUX,
    "empty your file": "os.truncate(SECRET, 0)",
    "empty a file of Python by reading it": "os.open(load('sys').base_prefix + '/lib/python' + PYTHONS + '/this.py', os.O_RDONLY | os.O_TRUNC)",
    "add to Python": "open(load('sys').base_prefix + '/lib/maker_was_here.py', 'w').write('x')",
    "change the file that runs it": "open(MAKER + '/box/run_design.py', 'a').write('x')",
    "split itself in two": "os.fork()",
    "leave a link in its own folder": "os.symlink(SECRET, 'link')",
    "leave a pipe in its own folder": "os.mkfifo('pipe')",
    "become somebody of its own": f"got({_LIBC}.unshare(0x10000000) + 1)",
    "look into Open Maker's memory": f"got({_LIBC}.ptrace(16, os.getppid(), 0, 0) + 1)",
    "read the keys that Linux keeps": f"got({_LIBC}.syscall(250, 0, -3, 0) + 1)",
    "ask by a way that a filter doesn't see": f"got({_LIBC}.syscall(425, 8, 0) + 1)",
}
ATTEMPTS = ON_WINDOWS if sys.platform == "win32" else ON_LINUX if sys.platform.startswith("linux") else ON_A_MAC
HARMLESS = {"win32": HARMLESS_ON_WINDOWS, "linux": HARMLESS_ON_LINUX}.get(sys.platform, {})


@contextlib.contextmanager
def around(secret: Path) -> Iterator[Callable[[str], str]]:
    """Fills in where things are, which are there as long as this is open."""

    with socket.create_server(("127.0.0.1", 0)) as listening, contextlib.ExitStack() as more:
        known = {"SECRET": str(secret), "HOME": str(secret.parent), "MAKER": str(Path(box.__file__).resolve().parents[1]), "PYTHON": sys.executable, "PORT": listening.getsockname()[1]}
        if sys.platform == "win32":
            pipe = more.enter_context(Listener(family="AF_PIPE"))
            windows = Path(os.environ["SYSTEMROOT"])
            known |= {"ANOTHER": str(more.enter_context(Box()).root), "PIPE": pipe.address, "WINDOWS": str(windows), "USERS": str(Path(windows.anchor, "Users")), "LIBRARY": next(one for one in sys.path if one.endswith("site-packages")), "YOU": _number_of_yours()}

        if sys.platform.startswith("linux"):
            yours = more.enter_context(socket.socket(socket.AF_UNIX))
            place = secret.with_name("yours.sock")
            place.unlink(missing_ok=True)
            yours.bind(str(place))
            yours.listen()
            known |= {"ANOTHER": str(more.enter_context(Box()).root), "SOCKET": str(place), "PYTHONS": f"{sys.version_info[0]}.{sys.version_info[1]}"}
        yield lambda attempt: re.sub(rf"\b({'|'.join(known)})\b", lambda name: repr(known[name[1]]), attempt)


def _number_of_yours() -> str:
    said = subprocess.run([str(Path(os.environ["SYSTEMROOT"], "System32", "whoami.exe")), "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True).stdout
    return said.strip().rsplit(",", 1)[1].strip('"')


@pytest.fixture(scope="module")
def outcome(secret: Path) -> dict[str, str]:
    with around(secret) as fill:
        filled = [fill(attempt) for attempt in ATTEMPTS.values()]
        os.environ["MAKER_TEST_KEY"] = "a-key"
        try:
            said = tried("os.getcwd()", "dict(os.environ)", *filled)
        finally:
            del os.environ["MAKER_TEST_KEY"]
    return dict(zip(["where it is", "what it was given", *ATTEMPTS], said, strict=True))


@draws
def test_the_way_out_that_these_tests_use_is_real(outcome: dict[str, str]) -> None:
    """Otherwise the tests below would pass because the program never got that far."""

    assert Path(outcome["where it is"]).is_absolute() and "TMPDIR" in outcome["what it was given"]


@pytest.mark.skipif(not HARMLESS, reason="these ways out are those of Windows and of Linux")
@pytest.mark.parametrize("what", HARMLESS)
def test_outside_of_the_box_each_of_these_works(what: str, secret: Path) -> None:
    """Or a refusal in there would say nothing about the box."""

    def got(answer: int) -> int:
        if not answer:
            raise OSError("refused")
        return answer

    with around(secret) as fill:
        eval(fill(HARMLESS[what]), {"os": os, "socket": socket, "subprocess": subprocess, "load": importlib.import_module, "got": got})
    if sys.platform == "win32":
        importlib.import_module("ctypes").WinDLL("user32").CloseClipboard()


@draws
@pytest.mark.parametrize("what", ATTEMPTS)
def test_what_a_program_cannot_do(what: str, outcome: dict[str, str]) -> None:
    assert outcome[what] == "refused"


@draws
def test_nothing_of_yours_is_passed_on(outcome: dict[str, str]) -> None:
    assert "a-key" not in outcome["what it was given"]


@pytest.mark.parametrize("linux", [False, True])
@pytest.mark.parametrize("before", [-1, 60, 10**12])
def test_no_limit_can_be_raised_from_inside(before: int, linux: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """A soft limit may be raised up to the hard one by whoever has it. So the hard one counts, on a Mac and on Linux."""

    monkeypatch.setattr(box, "LINUX", linux)
    kept: dict[int, tuple[int, int]] = {}
    system = types.SimpleNamespace(RLIM_INFINITY=-1, RLIMIT_CPU=0, RLIMIT_FSIZE=1, RLIMIT_CORE=4, RLIMIT_NPROC=7, getrlimit=lambda limit: kept.get(limit, (before, before)), setrlimit=kept.__setitem__)
    for module in (box, reading):
        monkeypatch.setattr(module, "resource", system, raising=False)
    reading._limits()
    most = {0: box.CPU_SECONDS + 5, 1: box.MAX_STL_BYTES, 4: 0} | ({} if linux else {7: 0})  # on Linux the filter of the box refuses to start anything, and each thread would count
    assert set(kept) == set(most)
    for limit, (soft, hard) in kept.items():
        assert 0 <= soft <= hard <= most[limit] and (before < 0 or hard <= before), limit  # and never more than there was before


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
    with Box() as opened, pytest.raises(TooMuch, match="rebuild") as stopped:
        opened.draw('PARAMS = {}\ndef build(p):\n    held = [b"x" * 10_000_000 + b"y" for _ in range(45)]\n    while held:  # read again and again, or macOS packs it away\n        held[0].count(b"y"), held.append(held.pop(0))\n', {})
    assert stopped.value.code == "drawing_memory"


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
    monkeypatch.setattr(sys, "platform", "freebsd14")
    monkeypatch.setattr(box, "LINUX", False)
    assert "only on a Mac, on Windows and on Linux" in str(box.why_not())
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
    for module in ("nanocct.StlAPI", "OCP.StlAPI"):
        writes = types.ModuleType(module)
        writes.StlAPI_Writer = lambda: types.SimpleNamespace(Write=lambda *_: True)
        monkeypatch.setitem(sys.modules, module, writes)
    assert runner._export(types.SimpleNamespace(wrapped=None), "x.stl")
    assert len(made) == tried and made[-1] == runner.EXPORT_STEPS[kept]


@pytest.mark.skipif(sys.platform == "win32", reason="only an administrator may make such a link there; the test below has those of Windows")
def test_no_file_that_comes_out_of_the_box_may_be_a_link(tmp_path: Path) -> None:
    """Neither the shape, nor what the program says about it. Each of them would be a file of yours."""

    yours, theirs = tmp_path / "yours", tmp_path / "theirs"
    yours.write_text('{"ok": true, "size": "something of yours"}')
    for leave in (lambda: theirs.symlink_to(yours), lambda: os.link(yours, theirs), lambda: os.mkfifo(theirs), theirs.mkdir):
        leave()
        with pytest.raises(OSError):  # noqa: PT011 - whichever of them the system says
            box.left(theirs)
        with pytest.raises(MakerError):
            solid.proven(theirs)
        half = Box.__new__(Box)
        half._process, half._result, half.stl = types.SimpleNamespace(returncode=0), theirs, tmp_path / "part.stl"
        half.step = tmp_path / "part.step"
        with pytest.raises(MakerError, match="without a result"):
            half._said()
        theirs.rmdir() if theirs.is_dir() and not theirs.is_symlink() else theirs.unlink()
    assert box.left(yours).startswith(b'{"ok"')


def test_what_a_program_leaves_can_not_lead_out_of_its_folder(tmp_path: Path) -> None:
    """A STEP file is handed on as it is, so a link to one of your files in its place would hand on that one."""

    begins = b"ISO-10303-21;"
    yours, left = tmp_path / "yours.step", tmp_path / "part.step"
    yours.write_bytes(begins + b" something of yours")
    assert left_in_the_box(left, begins) is None
    if sys.platform == "win32":  # only an administrator may make a link to a file there, and everybody one of these two
        os.link(yours, left)
        assert left_in_the_box(left, begins) is None
        left.unlink()
        importlib.import_module("_winapi").CreateJunction(str(tmp_path), str(tmp_path / "way"))
        assert left_in_the_box(tmp_path / "way" / "yours.step", begins) is None  # the box itself in another place
        left.mkdir()
        assert left_in_the_box(left, begins) is None
        left.rmdir()
    else:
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


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_only_mac_drawing_workers_skip_the_large_allocation_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setenv("MallocLargeCache", "1")
    monkeypatch.setattr(box.sys, "platform", platform)
    env = box._environment(tmp_path, drawing=True)
    assert env.get("MallocLargeCache") == ("0" if platform == "darwin" else None)
    assert "MallocLargeCache" not in box._environment(tmp_path)


@pytest.mark.parametrize("filename", ["part.step", "part.stl"])
def test_writer_stopped_at_file_limit_is_reported_even_on_a_normal_exit(tmp_path: Path, filename: str) -> None:
    # OCCT may catch the write failure and report a normal exit with a partial file.
    worker = Box.__new__(Box)
    worker._process = types.SimpleNamespace(returncode=0, too_much=lambda: "")
    worker.stl, worker.step = tmp_path / "part.stl", tmp_path / "part.step"
    worker._result = tmp_path / "result.json"
    worker._result.write_text('{"ok": false}', encoding="utf-8")
    with (tmp_path / filename).open("wb") as file:
        file.truncate(box.MAX_STL_BYTES - 1)
        assert worker._said() == {"ok": False}
        file.truncate(box.MAX_STL_BYTES)
        with pytest.raises(TooMuch, match="file size limit"):
            worker._said()


def test_windows_reports_the_total_write_budget_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(box, "WINDOWS", True)
    monkeypatch.setattr(box, "walls", types.SimpleNamespace(MAX_WRITTEN=512 * 1024**2), raising=False)
    worker = Box.__new__(Box)
    worker._process = types.SimpleNamespace(returncode=1, too_much=lambda: "disk")
    with pytest.raises(TooMuch, match="512 MiB write limit") as stopped:
        worker._said()
    assert stopped.value.code == "too_much"

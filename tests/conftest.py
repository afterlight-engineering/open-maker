from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest

from open_maker.engine.box import why_not
from open_maker.engine.native import Native
from open_maker.parts import trace
from open_maker.server import Maker, Server

TRAY = '''\
from build123d import *

PARAMS = {
    "width": {"value": 40, "min": 20, "max": 80, "step": 1, "label": "Width"},
    "high": {"value": 10, "min": 4, "max": 30, "step": 1, "label": "Height"},
}


def build(p):
    return Box(p["width"], 20, p["high"])
'''

cannot = "this run leaves that to another one" if os.environ.get("DRAWS_NOTHING") else why_not()
if cannot and os.environ.get("HAS_TO_DRAW"):  # on GitHub: there a test that is left out would look like one that passed
    raise pytest.UsageError(f"Nothing can be drawn here: {cannot}")
if os.environ.get("HAS_TO_SCAN") and (trace._scan is None or trace._merge is None):
    raise pytest.UsageError("The native ray library did not load both trace and neighbours. Check the build for this platform.")
_git = shutil.which("git")
PLAIN_PATH = os.pathsep.join([str(Path(os.environ["SYSTEMROOT"], "System32")), *([str(Path(_git).parent)] if _git else [])]) if sys.platform == "win32" else "/usr/bin:/bin"
needs_a_shell = pytest.mark.skipif(sys.platform == "win32", reason="its stand-in for another program is a script for /bin/sh")
needs_links = pytest.mark.skipif(sys.platform == "win32", reason="on Windows only an administrator may make a link")


def lead(at: Path, to: Path) -> None:
    """``at`` is a folder that is really another one: a link, or on Windows a junction, which anybody may make there."""

    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(to), str(at))
    else:
        at.symlink_to(to, target_is_directory=True)


draws = pytest.mark.skipif(cannot is not None, reason=f"nothing is drawn here: {cannot}")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """`PART=2/4 pytest` runs every fourth test, beginning with the second. GitHub's Macs share the tests like that."""

    if not (wanted := os.environ.get("PART")):
        return
    part, parts = map(int, wanted.split("/"))
    if not 1 <= part <= parts:
        raise pytest.UsageError(f"There is no part {wanted}")
    config.hook.pytest_deselected(items=[item for at, item in enumerate(items) if at % parts != part - 1])
    items[:] = items[part - 1 :: parts]


def a_program(at: Path, does: str) -> Path:
    """Something that can be started under this name. ``does`` is Python. Windows starts no script by its first line, so there
    it gets a small program in front of it, made by the compiler that Windows brings along. It speaks UTF-8, as an AI does."""

    if sys.platform != "win32":
        at.write_text(f"#!{sys.executable}\n{does}", encoding="utf-8")
        at.chmod(0o755)
        return at
    at.with_suffix(".py").write_text(does, encoding="utf-8")
    return Path(shutil.copy(_starter(), at.with_suffix(".exe")))


@lru_cache(maxsize=1)
def _starter() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="open-maker-tests-"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    says = """using System; using System.Diagnostics; using System.Reflection;
class Starter { static int Main() {
  string all = Environment.CommandLine; int at = all[0] == '"' ? all.IndexOf('"', 1) + 1 : (all + " ").IndexOf(' ');
  var how = new ProcessStartInfo(@"PYTHON", "-X utf8 \\"" + System.IO.Path.ChangeExtension(Assembly.GetExecutingAssembly().Location, ".py") + "\\"" + all.Substring(at));
  how.UseShellExecute = false; using (var one = Process.Start(how)) { one.WaitForExit(); return one.ExitCode; } } }"""
    (folder / "starter.cs").write_text(says.replace("PYTHON", sys.executable), encoding="utf-8")
    compiler = Path(os.environ["SYSTEMROOT"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe")
    subprocess.run([str(compiler), "/nologo", f"/out:{folder / 'starter.exe'}", str(folder / "starter.cs")], check=True, capture_output=True)
    return folder / "starter.exe"


class Drawer:
    """In the place of the keychain of whoever runs the tests."""

    def __init__(self) -> None:
        self._held = ""

    def read(self) -> str:
        return self._held

    def write(self, secret: str) -> bool:
        self._held = secret
        return True

    def forget(self) -> None:
        self._held = ""


@pytest.fixture(autouse=True)
def _nobodys_ai(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No test reaches a real AI, a real key or a real home folder, and none opens a window on somebody's screen."""

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    if sys.platform == "win32":
        monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "home" / "AppData" / "Local"))
        monkeypatch.setenv("APPDATA", str(tmp_path / "home" / "AppData" / "Roaming"))
    for elsewhere in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):  # where a Linux may keep settings and the Trash instead
        monkeypatch.delenv(elsewhere, raising=False)
    monkeypatch.setenv("PATH", PLAIN_PATH)
    for theirs in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        monkeypatch.delenv(theirs, raising=False)
    monkeypatch.setattr("open_maker.ai.programs.USUAL", ())
    monkeypatch.setattr("open_maker.ai.programs.path_now", list)
    monkeypatch.setattr("open_maker.folder.OSASCRIPT", "/usr/bin/false")
    monkeypatch.setattr("open_maker.folder.TRASH", ("/nowhere/trash",))
    monkeypatch.setattr("open_maker.folder_for_ai.OSASCRIPT", "/usr/bin/false")
    monkeypatch.setattr("open_maker.outside.to_front", lambda app: pytest.fail(f"{app} would have been started"))
    monkeypatch.setattr("open_maker.safe.place", lambda _folder: Drawer())
    monkeypatch.setattr("open_maker.server.opens", lambda _address: False)
    for one in ("folder", "folder_for_ai"):  # no test opens a real window
        monkeypatch.setattr(f"open_maker.{one}.OWN_WINDOW", (sys.executable, "-c", "raise SystemExit(2)"))


@pytest.fixture
def maker(tmp_path: Path) -> Iterator[Maker]:
    made = Maker(tmp_path / "designs", tmp_path / "settings")
    made.ours.soon = lambda: None  # no test asks our real server
    yield made
    made.engine.close()


@pytest.fixture(scope="session")
def engine() -> Iterator[Native]:
    drawing = Native()
    yield drawing
    drawing.close()


@pytest.fixture
def server(maker: Maker) -> Iterator[Server]:
    listening = Server(0, maker)
    threading.Thread(target=listening.serve_forever, daemon=True).start()
    yield listening
    listening.shutdown()
    listening.server_close()


# What leads out of a folder on one system or another. Every place that takes a path from elsewhere has to refuse all of it, on each of them.
LEADS_OUT = (
    "", ".", "..", "../out", "a/../../out", "a/./b", "a//b", "/etc/passwd", "a/", "//evil/share/x", "\\\\evil\\share\\x", "a\\..\\..\\out", "..\\out",
    "C:/out", "C:out", "c:\\out", "a/C:/out", "file.txt:stream", "a:b/c", "NUL", "nul.txt", "a/con", "COM1.md", "lpt\u00b9", "conin$", "name.", "name ", "a./b", "a\0b", "a\nb",
)  # fmt: skip

Ask = Callable[..., tuple[int, Any]]


@pytest.fixture
def ask(server: Server) -> Ask:
    """``ask(path)`` or ``ask(path, body)``: the status and what came back."""

    def asked(path: str, body: Any = None, **headers: str) -> tuple[int, Any]:
        sent = None if body is None else json.dumps(body).encode()
        names = {name.replace("_", "-"): value for name, value in headers.items()}
        request = urllib.request.Request(server.address.rstrip("/") + path, data=sent, headers={"Cookie": server.cookie, **({"Content-Type": "application/json"} if sent else {}), **names})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                status, content, kind = answer.status, answer.read(), answer.headers["Content-Type"]
        except urllib.error.HTTPError as exc:
            status, content, kind = exc.code, exc.read(), exc.headers["Content-Type"]
        return status, json.loads(content) if "json" in kind and content else content

    return asked


def events(stream: bytes) -> list[tuple[str, dict[str, Any]]]:
    """What a message brought back, one after the other."""

    heard = []
    for event in stream.decode().strip().split("\n\n"):
        kind, data = event.split("\n", 1)
        heard.append((kind.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return heard

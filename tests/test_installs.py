"""Installing a slicer or an AI: all of it or nothing, only when a person asks, and never over something of theirs. A small server of our
own stands in for the makers'. The programs are small, too, but each is packed, unpacked and started in the way of this system."""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import io
import json
import os
import plistlib
import ssl
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from conftest import LEADS_OUT, Ask, a_program

from open_maker import installs
from open_maker.ai import programs
from open_maker.engine.errors import MakerError
from open_maker.installs import fetch, unpack
from open_maker.plugins import runtime_of
from open_maker.printing.slicers import bambu, mac
from open_maker.server import Maker
from open_maker.system import end
from open_maker.turn import TOOLS

NAME, ID = "OrcaSlicer", "orcaslicer"
WINDOWS = sys.platform == "win32"


class Makers(ThreadingHTTPServer):
    """Sends one file. ``breaks``: so many times it stops in the middle. ``ranges``: it can begin later than at the start."""

    daemon_threads = True
    content, status, breaks, ranges, slow = b"", 200, 0, True, 0.0
    asked: list[str | None]


class Answer(BaseHTTPRequestHandler):
    server: Makers

    def log_message(self, *_: Any) -> None: ...

    def do_GET(self) -> None:  # noqa: N802
        its, begins = self.server, 0
        its.asked.append(self.headers.get("Range"))
        if (wanted := self.headers.get("Range")) and its.ranges:
            begins = int(wanted.removeprefix("bytes=").removesuffix("-"))
        left = its.content[begins:]
        self.send_response(206 if begins else its.status)
        self.send_header("Content-Length", str(len(left)))
        self.end_headers()
        if its.breaks:
            its.breaks -= 1
            self.wfile.write(left[: len(left) // 2])
            self.close_connection = True
            return
        if its.slow:
            self.wfile.write(left[:10])
            self.wfile.flush()
            time.sleep(its.slow)
        self.wfile.write(left[10 if its.slow else 0 :])


@pytest.fixture
def makers(monkeypatch: pytest.MonkeyPatch) -> Iterator[Makers]:
    monkeypatch.setattr(fetch, "WAIT", 0.05)
    with Makers(("127.0.0.1", 0), Answer) as server:
        server.asked = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


@pytest.fixture(autouse=True)
def _nowhere_else(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No test sees a slicer of whoever runs it, and their name has a space in it."""

    home = tmp_path / "A Person"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    for name in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
        monkeypatch.setenv(name, str(tmp_path / "Program Files"))
    if sys.platform == "darwin":
        may = os.access  # all of Python asks it, so only the one answer is another one
        monkeypatch.setattr(installs.os, "access", lambda path, *how, **more: str(path) != "/Applications" and may(path, *how, **more))  # so it goes into their own Applications
        monkeypatch.setattr(mac, "verify", lambda *_: None)  # only the makers can sign it
        monkeypatch.setattr(mac, "sandbox", lambda *_: [])  # the stand-in is a script, and its Python lies where a slicer may not read
        found = bambu._candidates
        monkeypatch.setattr(bambu, "_candidates", lambda name: [one for one in found(name) if not one.startswith("/Applications/")])


def packed(tmp_path: Path, version: str, *, starts: bool = True) -> bytes:
    """A slicer that only knows its version, packed as its makers pack it for this system."""

    app, executable = bambu.SLICERS[NAME]
    folder = tmp_path / f"made-{version}"
    # One that doesn't start says something else and ends with an error, as a program does.
    says = f"import sys, time\nprint({f'{NAME} {version}:' if starts else 'no'!r}, flush=True)\nif sys.argv[1:] == ['stays']: time.sleep(60)\nsys.exit({0 if starts else 3})"
    if WINDOWS:
        folder.mkdir()
        a_program(folder / executable, says)
        (folder / "resources" / "profiles").mkdir(parents=True)
        (folder / "resources" / "profiles" / "one.json").write_text("{}", encoding="utf-8")
        (folder / "orca.pdb").write_bytes(b"for its makers")
        held = io.BytesIO()
        with zipfile.ZipFile(held, "w") as files:
            for file in folder.rglob("*"):
                files.write(file, file.relative_to(folder).as_posix())
        return held.getvalue()
    if sys.platform == "darwin":
        inside = folder / f"{NAME}.app" / "Contents"
        (inside / "MacOS").mkdir(parents=True)
        a_program(inside / "MacOS" / app, says)
        (inside / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": version if starts else "?"}))
        disk = tmp_path / f"{version}.dmg"
        subprocess.run(["/usr/bin/hdiutil", "create", "-quiet", "-srcfolder", str(folder), str(disk)], check=True, timeout=60)
        return disk.read_bytes()
    does = f"""import pathlib, sys
assert sys.argv[1:] == ["--appimage-extract"]
its = pathlib.Path("squashfs-root")
(its / "resources" / "profiles").mkdir(parents=True)
(its / "AppRun").write_text({f"#!{sys.executable}{chr(10)}{says}"!r})
(its / "AppRun").chmod(0o755)
"""
    return a_program(tmp_path / f"{version}.AppImage", does).read_bytes()


Offers = Callable[..., None]


@pytest.fixture
def offers(maker: Maker, makers: Makers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Offers:
    """Puts one version on the makers' server and into our list."""

    def put(version: str, content: bytes | None = None, *, sha256: str = "", starts: bool = True) -> None:
        makers.content = packed(tmp_path, version, starts=starts) if content is None else content
        how = {"win32": "zip", "darwin": "dmg"}.get(sys.platform, "appimage")
        file = {"how": how, "url": f"http://127.0.0.1:{makers.server_port}/a.{how}", "size": len(makers.content), "sha256": sha256 or hashlib.sha256(makers.content).hexdigest()}
        listed = tmp_path / "catalog.json"
        listed.write_text(json.dumps([{"id": ID, "name": NAME, "kind": "slicer", "page": "https://example.com", "version": version, "files": {installs.system(): file}}]), encoding="utf-8")
        monkeypatch.setattr(installs, "LIST", listed)
        maker.installs = installs.Installs(maker.settings, maker.ais)

    return put


def about(maker: Maker) -> dict[str, Any]:
    return maker.installs.all()[0]


def until(true: Callable[[], Any], seconds: float = 30) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "It took too long."
        time.sleep(0.02)


def after(maker: Maker) -> dict[str, Any]:
    until(lambda: not maker.installs.at_work)
    return about(maker)


def install(maker: Maker) -> dict[str, Any]:
    maker.installs.start(ID)
    return after(maker)


def place() -> Path:
    return installs._place({"id": ID, "name": NAME, "kind": "slicer"})


def nothing_lies_there(maker: Maker) -> bool:
    """Neither a program nor anything half done, and nothing that says so."""

    parent = place().parent
    until(lambda: not parent.exists() or not list(parent.iterdir()), 5)  # one that was stopped is still on its way out
    return not maker.settings.get("installs")


def test_a_slicer_is_installed_found_and_removed(maker: Maker, offers: Offers, ask: Ask) -> None:
    offers("2.5.4")
    assert about(maker) == {"id": ID, "name": NAME, "kind": "slicer", "page": "https://example.com", "version": "2.5.4", "size": about(maker)["size"], "here": False, "ours": None, "job": None}
    assert ask("/api/installs/start", {"id": ID})[1]["data"]["installs"][0]["job"]["kind"] == "install"
    now = after(maker)
    assert (now["here"], now["ours"], now["job"]) == (True, "2.5.4", None)
    assert [one.name for one in place().parent.iterdir()] == [place().name]  # nothing else is left
    assert not list(place().rglob("*.pdb"))
    assert NAME in [one["id"] for one in ask("/api/printing")[1]["data"]["slicers"]]  # Print finds it at once
    slicer = bambu.available(NAME)
    assert slicer and slicer.version(bambu.Running()) == "2.5.4"
    with pytest.raises(MakerError, match="already"):
        maker.installs.start(ID)
    ask("/api/installs/remove", {"id": ID})
    assert not after(maker)["here"] and nothing_lies_there(maker)


def test_a_line_that_breaks_off_is_taken_up_where_it_ended(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4")
    makers.breaks = 2
    assert install(maker)["ours"] == "2.5.4"
    half = len(makers.content) // 2
    assert makers.asked[:2] == [None, f"bytes={half}-"] and len(makers.asked) == 3


def test_a_server_that_only_begins_at_the_start_works_too(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4")
    makers.breaks, makers.ranges = 1, False
    assert install(maker)["ours"] == "2.5.4"


def test_one_that_always_begins_anew_and_breaks_off_is_given_up(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4")
    makers.breaks, makers.ranges = 1000, False
    assert "Check your internet" in install(maker)["job"]["says"] and nothing_lies_there(maker)
    assert len(makers.asked) < 20


def test_what_is_not_the_file_is_not_installed(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4", sha256="0" * 64)
    assert "isn't the file" in install(maker)["job"]["says"] and nothing_lies_there(maker)
    offers("2.5.4", b"no program at all")  # our list would have to be wrong for that
    assert "could not be unpacked" in install(maker)["job"]["says"] and nothing_lies_there(maker)
    makers.status = 404
    assert "404" in install(maker)["job"]["says"] and nothing_lies_there(maker)


def test_without_the_internet_it_says_so(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4")
    makers.breaks, makers.content = 100, b""
    job = install(maker)["job"]
    assert job["state"] == "failed" and "Check your internet" in job["says"] and nothing_lies_there(maker)
    maker.installs.stop(ID)  # also takes the failure off the page
    assert about(maker)["job"] is None


def test_stop_ends_it_in_the_middle(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4")
    makers.slow = 1
    maker.installs.start(ID)
    until(lambda: about(maker)["job"]["done"] > 0)
    maker.installs.stop(ID)
    assert about(maker)["job"] is None and nothing_lies_there(maker)


def test_stop_ends_one_that_does_not_come_up(maker: Maker, offers: Offers, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bambu.InstalledSlicer, "version", lambda _self, running, **_: _waits(running))
    offers("2.5.4")
    maker.installs.start(ID)
    until(lambda: about(maker)["job"]["state"] == installs.STARTING)
    maker.installs.stop(ID)
    assert nothing_lies_there(maker)


def _waits(running: bambu.Running) -> str:
    until(running.cancelled)
    raise MakerError(504, "slicer_timeout", "It was stopped.")


def test_one_that_does_not_start_is_not_installed(maker: Maker, offers: Offers) -> None:
    offers("2.5.4", starts=False)
    assert "doesn't start" in install(maker)["job"]["says"] and nothing_lies_there(maker)


def test_it_needs_enough_space_and_the_right_to_write(maker: Maker, offers: Offers, monkeypatch: pytest.MonkeyPatch) -> None:
    offers("2.5.4")
    with monkeypatch.context() as full:
        full.setattr(installs.shutil, "disk_usage", lambda _: type("", (), {"free": 1000}))
        assert "enough space" in install(maker)["job"]["says"] and nothing_lies_there(maker)

    def refused(**_: Any) -> str:
        raise PermissionError(13, "no")

    monkeypatch.setattr(installs.tempfile, "mkdtemp", refused)
    assert "may not write" in install(maker)["job"]["says"]


def test_nothing_of_the_person_is_touched(maker: Maker, offers: Offers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    offers("2.5.4")
    place().mkdir(parents=True)
    (place() / "theirs").write_text("mine", encoding="utf-8")
    assert "didn't put it there" in install(maker)["job"]["says"]
    monkeypatch.setattr(bambu, "available", lambda _: "one that they installed")
    assert about(maker)["here"] and about(maker)["ours"] is None
    with pytest.raises(MakerError, match="already"):
        maker.installs.start(ID)
    with pytest.raises(MakerError, match="didn't install"):
        maker.installs.remove(ID)
    assert [one.name for one in place().iterdir()] == ["theirs"]


def test_their_settings_inside_it_are_kept(maker: Maker, offers: Offers) -> None:
    """OrcaSlicer keeps them there when somebody makes this folder."""

    offers("2.5.4")
    install(maker)
    (place() / "data_dir").mkdir()
    (place() / "data_dir" / "mine.json").write_text("mine", encoding="utf-8")
    offers("2.5.5")
    assert install(maker)["ours"] == "2.5.5"
    maker.installs.remove(ID)
    assert "Your own settings" in after(maker)["job"]["says"]
    assert (place() / "data_dir" / "mine.json").read_text(encoding="utf-8") == "mine"


def test_one_that_runs_is_left_alone(maker: Maker, offers: Offers) -> None:
    offers("2.5.4")
    install(maker)
    slicer = bambu.available(NAME)
    assert slicer
    with subprocess.Popen([*slicer.command, "stays"], stdout=subprocess.PIPE, start_new_session=True) as runs:
        try:
            assert runs.stdout and runs.stdout.readline()
            maker.installs.remove(ID)
            assert "Close it" in after(maker)["job"]["says"]
            offers("2.5.5")
            assert "Close it" in install(maker)["job"]["says"]
        finally:
            end(runs)
    assert about(maker)["ours"] == "2.5.4" and (place().exists())


def test_closing_open_maker_ends_what_is_being_installed(maker: Maker, offers: Offers, makers: Makers) -> None:
    offers("2.5.4")
    makers.slow = 2
    maker.installs.start(ID)
    until(lambda: about(maker)["job"]["done"] > 0)
    maker.installs.jobs.close()
    assert not list(place().parent.iterdir())
    maker.installs.start(ID)  # too late for another one
    time.sleep(0.3)
    assert about(maker)["job"]["state"] == "waiting" and not list(place().parent.iterdir())


@pytest.mark.parametrize("trouble", [ssl.SSLError("bad record"), OSError(113, "no route to host"), http.client.IncompleteRead(b"")])
def test_any_trouble_on_the_line_is_worth_another_try(trouble: Exception, makers: Makers, tmp_path: Path) -> None:
    makers.content = b"a whole file"
    tries = []

    class Line(io.BytesIO):
        def read1(self, size: int | None = -1, /) -> bytes:
            tries.append(size)
            if len(tries) == 1:
                raise trouble
            return super().read1(size)

    file = {"url": "https://example.com/a", "size": 12, "sha256": hashlib.sha256(makers.content).hexdigest()}
    fetch.take(file, tmp_path / "a", installs.Job("install", {}), lambda _url, begins: Line(makers.content[begins:]))
    assert (tmp_path / "a").read_bytes() == makers.content


def test_what_they_put_in_the_place_of_ours_is_theirs(maker: Maker, offers: Offers) -> None:
    offers("2.5.4")
    install(maker)
    place().rename(place().with_name("away"))
    place().mkdir()
    (place() / "theirs").write_text("mine", encoding="utf-8")
    assert about(maker)["ours"] is None
    with pytest.raises(MakerError, match="didn't install"):
        maker.installs.remove(ID)
    offers("2.5.5")
    assert "didn't put it there" in install(maker)["job"]["says"]
    assert (place() / "theirs").read_text(encoding="utf-8") == "mine"


def test_on_linux_the_makers_own_way_in_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It is asked here on every system, because only GitHub tries it on Linux."""

    monkeypatch.setattr(bambu.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    for name in bambu.SLICERS:
        folder = bambu.our_folder(name)
        (folder / "resources" / "profiles").mkdir(parents=True)
        monkeypatch.setattr(bambu.programs, "find", lambda wanted, its=folder / "AppRun": [wanted] if wanted == str(its) else None)
        slicer = bambu.available(name)
        assert slicer == bambu.in_folder(name, folder)
        assert slicer and slicer.command == [str(folder / "AppRun")] and slicer.profiles == folder / "resources" / "profiles"


def test_an_update_takes_the_place_of_the_old_one_or_leaves_it(maker: Maker, offers: Offers) -> None:
    offers("2.5.4")
    install(maker)
    offers("2.5.5", starts=False)
    now = install(maker)
    assert now["job"]["kind"] == "update" and now["ours"] == "2.5.4"
    slicer = bambu.available(NAME)
    assert slicer and slicer.version(bambu.Running()) == "2.5.4"
    offers("2.5.6")
    assert install(maker)["ours"] == "2.5.6"
    slicer = bambu.available(NAME)
    assert slicer and slicer.version(bambu.Running()) == "2.5.6"
    assert [one.name for one in place().parent.iterdir()] == [place().name]


@pytest.mark.skipif(not WINDOWS, reason="only Windows refuses it")
def test_one_that_is_open_stays_as_it_is(maker: Maker, offers: Offers) -> None:
    offers("2.5.4")
    install(maker)
    with open(place() / "orca-slicer.exe", "rb"):
        maker.installs.remove(ID)
        assert "Close it" in after(maker)["job"]["says"]
        offers("2.5.5")
        assert "Close it" in install(maker)["job"]["says"]
    assert about(maker)["ours"] == "2.5.4" and (place() / "resources" / "profiles" / "one.json").is_file()


@pytest.mark.parametrize("path", LEADS_OUT)
def test_nothing_in_a_zip_leads_out(path: str, tmp_path: Path) -> None:
    file = tmp_path / "a.zip"
    with zipfile.ZipFile(file, "w") as files:
        one = zipfile.ZipInfo("a")
        one.filename = path
        files.writestr(one, b"x")
    outside = {one for one in tmp_path.rglob("*")}
    with contextlib.suppress(MakerError, ValueError):  # a few are harmless once Python has read them
        unpack.WAYS["zip"](file, tmp_path / "new", installs.Job("install", {}))
    assert {one for one in tmp_path.rglob("*")} - outside <= {tmp_path / "new", tmp_path / "new" / "a"}


# An AI


@pytest.fixture
def an_ai(maker: Maker, makers: Makers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[bool], None]:
    """An installer that puts ``codex`` where its makers put it. It knows its version, and after ``login`` it is signed in."""

    home = Path(os.environ["HOME"])
    monkeypatch.setattr("open_maker.ai.programs.USUAL", ("~/.local/bin",))

    def put(works: bool) -> None:
        made = a_program(tmp_path / "codex", """import pathlib, sys
signed = pathlib.Path.home() / "signed"
if sys.argv[1:] == ["login"]: signed.touch()
print("Logged in" if sys.argv[1:] == ["login", "status"] and signed.exists() else "Not signed" if "login" in sys.argv else "codex 1.2.3")""")  # fmt: skip
        to = home / ".local" / "bin"
        if WINDOWS:
            script = f"New-Item -ItemType Directory -Force '{to}' | Out-Null\nCopy-Item '{made}', '{made.with_suffix('.py')}' '{to}'\nif ($env:CODEX_NON_INTERACTIVE -ne '1') {{ exit 3 }}\n'“ü”'"
        else:
            script = f"mkdir -p '{to}' && cp '{made}' '{to}' && [ \"$CODEX_NON_INTERACTIVE\" = 1 ]"
        makers.content = script.encode() if works else b"exit 7"
        listed = tmp_path / "ais.json"
        file = {"url": f"http://127.0.0.1:{makers.server_port}/install", "env": {"CODEX_NON_INTERACTIVE": "1"}}
        listed.write_text(json.dumps([{"id": "codex", "name": "Codex", "kind": "ai", "page": "https://example.com", "files": {installs.system(): file}}]), encoding="utf-8")
        monkeypatch.setattr(installs, "LIST", listed)
        maker.installs = installs.Installs(maker.settings, maker.ais)

    return put


def test_an_ai_comes_with_its_own_installer_and_signs_in(maker: Maker, an_ai: Callable[[bool], None], ask: Ask) -> None:
    def state() -> str:
        return next(one["state"] for one in maker.ais.describe() if one["id"] == "codex")

    an_ai(False)
    maker.installs.start("codex")
    assert "didn't finish" in after(maker)["job"]["says"] and state() == "missing"
    an_ai(True)
    maker.installs.start("codex")
    now = after(maker)
    assert (now["here"], now["ours"], now["job"], state()) == (True, None, None, "signed_out")
    with pytest.raises(MakerError, match="didn't install"):  # it belongs to the person from now on
        maker.installs.remove("codex")
    ask("/api/installs/sign-in", {"id": "codex"})
    assert after(maker)["job"] is None and state() == "untested"


def test_half_an_installer_is_not_run(maker: Maker, makers: Makers, an_ai: Callable[[bool], None]) -> None:
    ran = Path(os.environ["HOME"]) / "ran"
    an_ai(True)
    makers.content = (f"New-Item '{ran}' | Out-Null\n" if WINDOWS else f"touch '{ran}'\n").encode() + b"#" * 400
    makers.breaks = 1
    maker.installs.start("codex")
    assert "could not be fetched" in after(maker)["job"]["says"] and not ran.exists()
    maker.installs.stop("codex")
    maker.installs.start("codex")
    assert "didn't finish" in after(maker)["job"]["says"] and ran.exists()  # whole, it does run


def test_a_failure_goes_when_the_program_is_there(maker: Maker, makers: Makers, an_ai: Callable[[bool], None]) -> None:
    an_ai(True)
    makers.content += b"\nexit 5"
    maker.installs.start("codex")
    now = after(maker)
    assert now["here"] and now["job"] is None


@pytest.mark.skipif(not WINDOWS, reason="only Windows has two kinds of PowerShell")
def test_a_newer_powershell_does_not_hide_the_commands_of_the_old_one(maker: Maker, an_ai: Callable[[bool], None], makers: Makers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    newer = tmp_path / "newer" / "Microsoft.PowerShell.Utility"
    newer.mkdir(parents=True)
    (newer / "Microsoft.PowerShell.Utility.psd1").write_text("@{ ModuleVersion = '7.0.0.0'; PowerShellVersion = '7.0'; CmdletsToExport = @('Get-FileHash') }", encoding="utf-8")
    monkeypatch.setenv("PSModulePath", str(newer.parent))
    an_ai(True)
    makers.content = b"$ErrorActionPreference = 'Stop'\nGet-FileHash $PSCommandPath | Out-Null\n" + makers.content
    maker.installs.start("codex")
    assert after(maker)["here"]


# What plugins run on


def a_runtime(tmp_path: Path, name: str, version: str) -> bytes:
    """Packed as its makers do it: all of it in one folder, and in that of Node.js for a Mac and Linux ``npx`` is a link."""

    whole = tmp_path / f"{name}-{version}"
    its = whole if WINDOWS or name == "uv" else whole / "bin"
    its.mkdir(parents=True)
    first = a_program(its / ("node" if name == "node" else "uvx"), f"import sys; print('v{version}' if '--version' in sys.argv[-1:] and len(sys.argv) == 2 else sys.argv[1:])")
    if name == "node":
        script = whole / ("node_modules" if WINDOWS else "lib/node_modules") / "npm" / "bin" / "npx-cli.js"
        script.parent.mkdir(parents=True)
        script.write_text(f"#!{sys.executable}\nprint('npx')", encoding="utf-8")
        script.chmod(0o755)
        if WINDOWS:
            (whole / "npx.cmd").write_text("rem as its makers write it", encoding="utf-8")
        else:
            (first.parent / "npx").symlink_to("../lib/node_modules/npm/bin/npx-cli.js")
    held = io.BytesIO()
    if WINDOWS:
        with zipfile.ZipFile(held, "w") as files:
            for file in whole.rglob("*"):
                files.write(file, file.relative_to(tmp_path).as_posix())
    else:
        with tarfile.open(fileobj=held, mode="w:gz") as files:
            files.add(whole, whole.name)
    return held.getvalue()


@pytest.mark.parametrize(("name", "command"), [("node", "npx"), ("uv", "uvx")])
def test_what_plugins_run_on_is_only_for_open_maker(name: str, command: str, maker: Maker, makers: Makers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    makers.content = a_runtime(tmp_path, name, "26.1.0")
    how = "zip" if WINDOWS else "tar"
    file = {"how": how, "url": f"http://127.0.0.1:{makers.server_port}/a", "size": len(makers.content), "sha256": hashlib.sha256(makers.content).hexdigest()}
    listed = tmp_path / "runtimes.json"
    listed.write_text(json.dumps([{"id": name, "name": name, "kind": "runtime", "page": "https://example.com", "version": "26.1.0", "files": {installs.system(): file}}]), encoding="utf-8")
    monkeypatch.setattr(installs, "LIST", listed)
    maker.installs = installs.Installs(maker.settings, maker.ais)
    assert programs.find(command) is None and not about(maker)["here"]

    before = os.environ["PATH"]
    maker.installs.start(name)
    assert after(maker)["ours"] == "26.1.0", about(maker)
    ours = programs.our_runtime(name)
    found = programs.for_a_plugin({"command": command, "args": ["x@1.0.0"], "env": {}}, tmp_path / "plugin")
    assert Path(found["command"]).is_relative_to(ours) and found["args"][-1] == "x@1.0.0"
    if name == "node":
        assert "npx-cli.js" in ([Path(one).name for one in found["args"]] if WINDOWS else [Path(found["command"]).resolve().name])
        assert (programs.find("node") or [""])[0].startswith(str(ours))  # npx starts packages with the first one on its PATH
    assert os.environ["PATH"] == before  # only what Open Maker starts itself finds it
    assert str(ours) in programs.environment()["PATH"].split(os.pathsep)[-1 if name == "uv" else -2]

    own = tmp_path / "own"  # of their own, they come first
    own.mkdir()
    theirs = a_program(own / command, "print('mine')")
    monkeypatch.setenv("PATH", os.pathsep.join([str(own), before]))
    found_now = programs.find(command)
    assert found_now and len(found_now) == 1 and Path(found_now[0]).samefile(theirs)
    maker.installs.remove(name)
    now = after(maker)
    assert now["here"] and now["ours"] is None and not ours.exists()


def test_a_plugin_says_what_it_runs_on(maker: Maker) -> None:
    runs_on = {one["name"]: one["runs_on"] for one in maker.plugins.all() if "runs_on" in one}
    assert (runs_on["sculta"], runs_on["mesh-repair-mcp"], runs_on["bob"]) == (["node"], ["uv"], [])
    assert [runtime_of(*one) for one in (("cmd", ["/c", "npx", "-y", "a"]), ("C:/x/uvx.EXE", []), ("npx.cmd", []), ("python3", []), ("cmd", []))] == ["node", "uv", "node", None, None]


@pytest.mark.parametrize("bad", ["../out", "/out", "link"])
def test_nothing_in_a_tar_leads_out(bad: str, tmp_path: Path) -> None:
    file = tmp_path / "a.tar.gz"
    with tarfile.open(file, "w:gz") as files:
        one = tarfile.TarInfo("a/link" if bad == "link" else bad)
        if bad == "link":
            one.type, one.linkname = tarfile.SYMTYPE, "../../out"
        files.addfile(one)
    with contextlib.suppress(MakerError):  # Python takes the "/" away at the beginning, and that is fine
        unpack.WAYS["tar"](file, tmp_path / "new", installs.Job("install", {}))
    assert {one.name for one in tmp_path.iterdir()} == {"A Person", "a.tar.gz", "new"} and not (tmp_path / "new" / "a" / "link").is_symlink()
    file.write_bytes(file.read_bytes()[:20])
    with pytest.raises(MakerError, match="could not be unpacked"):
        unpack.WAYS["tar"](file, tmp_path / "half", installs.Job("install", {}))


@pytest.mark.parametrize(("version", "orca", "studio"), [("2.35", None, "22.04"), ("2.38", "2404", "24.04"), ("2.39", "2404", "24.04")])
def test_an_older_linux_gets_only_what_starts_there(version: str, orca: str | None, studio: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installs, "LINUX", True)
    monkeypatch.setattr(installs.platform, "libc_ver", lambda: ("glibc", version))
    listed = {one["id"]: installs._file(one, "linux-x64") for one in json.loads(installs.LIST.read_bytes())}
    assert orca in listed[ID]["url"] if orca and listed[ID] else listed[ID] is None
    assert listed["bambu-studio"] and studio in listed["bambu-studio"]["url"]
    assert all(listed[name] for name in listed if name != ID)


def test_a_slicer_lies_in_a_folder_without_a_space_on_linux(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bambu Studio's own way in stops at one."""

    monkeypatch.setattr(bambu.sys, "platform", "linux")
    assert all(" " not in bambu.our_folder(name).name for name in bambu.SLICERS)


def test_only_a_person_starts_it(ask: Ask) -> None:
    assert not [name for name in TOOLS if "install" in name]
    for path, given in (("start", {"id": "../x"}), ("start", {}), ("start", {"id": ["x"]}), ("stop", {"id": ID}), ("remove", {"id": "nothing"}), ("sign-in", {"id": "opencode"}), ("other", {})):
        assert ask(f"/api/installs/{path}", given)[0] == 404, path


def test_our_list_names_exact_files_of_the_makers() -> None:
    listed = json.loads(installs.LIST.read_bytes())
    assert [one["id"] for one in listed if one["kind"] == "slicer"] == [ID, "bambu-studio"]
    for one in listed:
        assert one["page"].startswith("https://") and (one["kind"] != "slicer" or one["name"] in bambu.SLICERS)
        for file in [*one["files"].values(), *(its["older"] for its in one["files"].values() if "older" in its)]:
            assert file["url"].startswith("https://")
            if one["kind"] != "ai":
                assert one["version"] in file["url"] and len(bytes.fromhex(file["sha256"])) == 32 and file["size"] > 10**7 and file["how"] in unpack.WAYS

"""What only Windows needs: the walls of its box, one by one, and what it does in a way of its own."""

from __future__ import annotations

import contextlib
import ctypes
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import types
from collections.abc import Iterator
from pathlib import Path

import pytest

if sys.platform != "win32":
    pytest.skip("this is about Windows", allow_module_level=True)

import _winapi
import msvcrt
import winreg
from ctypes import wintypes

from conftest import a_program, draws, lead
from PIL import Image
from test_brought import pdf

from open_maker import folder_for_ai, system
from open_maker.ai import programs
from open_maker.ai.known import agents
from open_maker.designs import Designs, write
from open_maker.engine import box, reading
from open_maker.engine import box_windows as walls
from open_maker.engine.box import Box, TooMuch
from open_maker.engine.errors import MakerError
from open_maker.settings import Settings

USUAL = programs.USUAL  # as it is: no test sees it by itself

ENDLESS = "PARAMS = {}\ndef build(p):\n    while True:\n        pass\n"


def packages() -> set[str]:
    return {one.name for one in Path(REAL_LOCAL, "Packages").glob(f"{walls.NAME}*")}


REAL_LOCAL = os.environ["LOCALAPPDATA"]


# The first try, before anything is drawn


@contextlib.contextmanager
def _as_you():  # noqa: ANN202
    mine = walls.wintypes.HANDLE()
    walls._security.OpenProcessToken(walls._kernel.GetCurrentProcess(), 0x8B, walls.ctypes.byref(mine))
    yield mine
    walls._kernel.CloseHandle(mine)


@draws
@pytest.mark.parametrize(
    ("without", "finds"),
    [
        ({"_without_you": _as_you}, "read your settings"),
        ({"_ONE_PROCESS": 0, "_CHILDREN": walls._ALL_APPS}, "start a program"),  # either of the two is enough to hold it back
    ],
    ids=["as you", "with children"],
)
def test_a_box_with_a_wall_missing_is_not_used(monkeypatch: pytest.MonkeyPatch, without: dict, finds: str) -> None:
    for name, instead in without.items():
        monkeypatch.setattr(walls, name, instead)
    said = box._refused_on_windows.__wrapped__()
    assert said and "has a hole" in said and finds in said


@draws
def test_on_your_own_screen_the_box_does_not_even_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(walls._Screen, "__init__", lambda self, _: setattr(self, "name", "WinSta0\\Default"))
    monkeypatch.setattr(walls._Screen, "close", lambda _: None)
    assert "did not start" in str(box._refused_on_windows.__wrapped__())


@draws
def test_the_first_try_finds_no_hole() -> None:
    assert box._refused_on_windows.__wrapped__() is None


# Its limits


@draws
def test_too_much_computing_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(box, "CPU_SECONDS", 12)
    monkeypatch.setattr(box, "WALL_SECONDS", 60.0)
    with Box() as opened, pytest.raises(TooMuch, match="too much computing"):
        opened.draw(ENDLESS, {})


@draws
def test_a_full_disk_is_not_what_comes_of_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(walls, "MAX_WRITTEN", 20 * 1024**2)
    reach = 'def build(p):\n    for one in ().__class__.__base__.__subclasses__():\n        if one.__name__ == "catch_warnings":\n            io = one.__init__.__globals__["sys"].modules["io"]\n    with io.open("large", "wb") as file:\n        while True:\n            file.write(b"x" * 1_000_000)\n'
    with Box() as opened, pytest.raises(TooMuch, match="more detailed"):
        opened.draw(f"PARAMS = {{}}\n{reach}", {})


@draws
def test_the_library_itself_leaves_room_for_the_drawing() -> None:
    with Box() as opened:
        opened.load()
        assert opened._process._counted()[0].most_by_process < box.MEMORY_BYTES / 4


@draws
def test_nothing_of_a_box_is_left_in_windows() -> None:
    with Box() as opened:
        opened.load()
        its = opened._process._name.lower()  # another Open Maker may have boxes of its own just now
        assert its not in packages()  # not even while it runs
        folder, process = opened.root, opened._process.pid
    assert its not in packages() and not folder.exists()
    with pytest.raises(ProcessLookupError):
        system.runs(process)


@draws
def test_a_box_ends_with_the_program_that_opened_it(tmp_path: Path) -> None:
    says = "import sys, time\nfrom open_maker.engine.box import Box\nopened = Box()\nprint(opened._process.pid, flush=True)\ntime.sleep(60)\n"
    (tmp_path / "opens.py").write_text(says, encoding="utf-8")
    opener = subprocess.Popen([sys.executable, str(tmp_path / "opens.py")], stdout=subprocess.PIPE, text=True)
    inside = int(opener.stdout.readline())
    system.runs(inside)
    system.end(opener)  # by force: it has no time to tidy up
    until = time.monotonic() + 10
    with pytest.raises(ProcessLookupError):
        while time.monotonic() < until:
            system.runs(inside)
            time.sleep(0.05)


# Who may read the library


def said(path: Path) -> str:
    return subprocess.run([system.of_windows("icacls.exe"), str(path)], capture_output=True, text=True, check=True).stdout


def marked(*paths: Path) -> None:
    """Some Windows, that of GitHub for one, marks the lines from the folder above with an ``(I)`` only when the permissions are
    changed for the first time. So that happens here, before anybody compares: nobody loses or gets a right by it."""

    for path in paths:
        walls._change(path, walls.READS_THE_LIBRARY, walls._READ, walls._REVOKE)


def test_the_line_goes_in_and_out_again_and_the_others_stay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    library = tmp_path / "library"
    library.mkdir()
    (library / "one.py").touch()
    monkeypatch.setattr(walls, "library", lambda: {library})
    monkeypatch.setattr(walls, "_settings_of_python", lambda: None)
    monkeypatch.setattr(walls, "_looked_at", set())

    marked(library)
    before = said(library), said(library / "one.py")
    walls.open_library()
    assert walls.lines() == {library: True}
    assert walls._written(walls.READS_THE_LIBRARY) in said(library / "one.py") and before[0].splitlines()[0].split()[-1] in said(library)
    walls.undo()
    assert (said(library), said(library / "one.py")) == before


def test_a_line_for_the_users_that_was_there_before_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    library, alone = tmp_path / "library", tmp_path / "venv" / "pyvenv.cfg"
    library.mkdir()
    alone.parent.mkdir()
    alone.touch()
    monkeypatch.setattr(walls, "library", lambda: {library})
    monkeypatch.setattr(walls, "_settings_of_python", lambda: alone)
    monkeypatch.setattr(walls, "_looked_at", set())
    walls._change(library, walls.EVERY_USER, walls._CHANGE)  # somebody lets everybody change what is in it
    marked(library, alone)
    before = said(library), said(alone)
    walls.open_library()
    walls.look_again()
    assert walls.lines() == {library: True, alone: True}
    walls.undo()
    assert (said(library), said(alone)) == before


def test_large_folders_and_those_of_the_system_are_left_alone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = Path.home()
    for name in ("Documents", "AppData/Local"):
        (home / name).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(walls, "_settings_of_python", lambda: None)
    monkeypatch.setattr(walls, "_change", lambda *_: pytest.fail("it was changed"))
    for wrong in (home, home.parent, Path(home.anchor), home / "Documents", home / "AppData" / "Local", Path(os.environ["PROGRAMFILES"]), Path(os.environ["SYSTEMROOT"], "System32")):
        monkeypatch.setattr(walls, "library", lambda wrong=wrong: {wrong.resolve()})
        monkeypatch.setattr(walls, "_looked_at", set())
        with pytest.raises(walls.NoWalls, match="start.cmd"):
            walls.open_library()


# Other programs


def test_a_script_for_the_command_line_is_never_started(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It would read what somebody wrote to their AI as commands."""

    monkeypatch.setenv("PATH", str(tmp_path))
    for says in ('@call other.cmd %*\n', '@python "%~dp0\\gemini.py" %*\n', '@node "%~dp0\\not-there.js" %*\n', "@echo off\n"):
        (tmp_path / "gemini.cmd").write_text(says)
        assert programs.find("gemini") is None, says
    itself = a_program(tmp_path / "behind", "")
    (tmp_path / "claude.cmd").write_text('@ECHO off\nSET dp0=%~dp0\n"%dp0%\\behind.exe"   %*\n')
    assert programs.find("claude") == [str(itself.resolve())]


def test_an_ai_that_was_installed_meanwhile_is_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Open Maker still has the PATH from when it was started. Windows keeps the new one."""

    (tmp_path / "new").mkdir()
    codex = a_program(tmp_path / "new" / "codex", "")
    kept = {winreg.HKEY_CURRENT_USER: "C:\\Users\\O'Brien\\bin;%ITS_FOLDER%\\new;"}

    def says(whose: int, _name: str) -> tuple[str, int]:
        if whose not in kept:
            raise FileNotFoundError
        return kept[whose], winreg.REG_EXPAND_SZ

    monkeypatch.setenv("ITS_FOLDER", str(tmp_path))
    monkeypatch.setattr(winreg, "OpenKey", lambda whose, _key: contextlib.nullcontext(whose))
    monkeypatch.setattr(winreg, "QueryValueEx", says)
    assert programs.find("codex") is None
    monkeypatch.setattr(programs, "path_now", system.path_now)
    assert Path(*(programs.find("codex") or [])) == codex and str(codex.parent) in programs.environment()["PATH"].split(os.pathsep)
    assert "" not in system.path_now()


def test_codex_is_found_where_its_installer_and_its_app_put_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(programs, "USUAL", USUAL)
    home = Path(os.environ["LOCALAPPDATA"])
    assert programs.find("codex") is None
    old, new, installed = home / "OpenAI" / "Codex" / "bin" / "aaaa", home / "OpenAI" / "Codex" / "bin" / "ffff", home / "Programs" / "OpenAI" / "Codex" / "bin"
    for folder in (old, new):
        folder.mkdir(parents=True)
        a_program(folder / "codex", "")
    os.utime(old, (1, 1))
    gone = home / "gone"
    gone.mkdir()
    lead(old.with_name("eeee"), gone)
    gone.rmdir()  # what leads nowhere is passed over
    assert Path(*(programs.find("codex") or [])) == new / "codex.exe"
    installed.mkdir(parents=True)
    a_program(installed / "codex", "")
    assert Path(*(programs.find("codex") or [])) == installed / "codex.exe"


CURSOR = """@echo off\r\nsetlocal enabledelayedexpansion\r\nset "SCRIPT_DIR=%~dp0"\r\n%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%\\cursor-agent.ps1" %*\r\n"""
SHOWS = "import json, sys\nprint(json.dumps(sys.argv[1:]))\n"


def test_cursor_is_started_with_its_own_node_in_its_newest_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its script hands everything on to PowerShell, which would read what somebody wrote as commands."""

    monkeypatch.setattr(programs, "USUAL", USUAL)
    its = Path(os.environ["LOCALAPPDATA"], "cursor-agent")
    for version in ("2026.9.30-aaaaaaa", "2026.12.23-045d656", "2026.12.23-045d656.previous", "2027.01.02-0badc0d.new"):
        (its / "versions" / version).mkdir(parents=True)
        (its / "versions" / version / "index.js").touch()
        a_program(its / "versions" / version / "node", SHOWS)
    (its / "cursor-agent.cmd").write_text(CURSOR)
    newest = its / "versions" / "2026.12.23-045d656"
    starts = programs.find("cursor-agent")
    assert starts == [str(newest / "node.exe"), str(newest / "index.js")]
    shutil.copy(its / "cursor-agent.cmd", its / "agent.cmd")
    assert programs.find("agent") == starts
    evil = ["a & echo owned > owned.txt", "%PATH%", "$(Get-Date)", '"quoted" ^ | <b>']
    assert json.loads(subprocess.run([*starts, *evil], capture_output=True, encoding="utf-8", check=True).stdout) == [starts[1], *evil]
    (newest / "index.js").unlink()  # half of it is no version
    assert programs.find("cursor-agent") == [str(its / "versions" / "2026.9.30-aaaaaaa" / name) for name in ("node.exe", "index.js")]


def test_qwen_code_is_started_with_its_own_node(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(programs, "USUAL", USUAL)
    its = Path(os.environ["LOCALAPPDATA"], "qwen-code")
    for name in ("bin", "qwen-code/node", "qwen-code/lib"):
        (its / name).mkdir(parents=True)
    (its / "bin" / "qwen.cmd").write_bytes(f'@echo off\r\ncall "{its}\\Gr\u00f6\u00dfe\\bin\\qwen.cmd" %*\r\n'.encode("cp850"))  # as Windows writes a name like that
    assert programs.find("qwen") is None
    a_program(its / "qwen-code" / "node" / "node", SHOWS)
    (its / "qwen-code" / "lib" / "cli-entry.js").touch()
    assert programs.find("qwen") == [str(its / "qwen-code" / "node" / "node.exe"), str(its / "qwen-code" / "lib" / "cli-entry.js")]


NPM = """@ECHO off\r\nGOTO start\r\n:find_dp0\r\nSET dp0=%~dp0\r\nEXIT /b\r\n:start\r\nSETLOCAL\r\nCALL :find_dp0\r\n\r\nIF EXIST "%dp0%\\node.exe" (\r\n  SET "_prog=%dp0%\\node.exe"\r\n) ELSE (\r\n  SET "_prog=node"\r\n)\r\n\r\nendLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & "%_prog%" MORE "%dp0%\\lib\\gemini.js" %*\r\n"""
PNPM = """@SETLOCAL\r\n@IF EXIST "%~dp0\\node.exe" (\r\n  "%~dp0\\node.exe" MORE "%~dp0\\lib\\gemini.js" %*\r\n) ELSE (\r\n  @SET PATHEXT=%PATHEXT:;.JS;=;%\r\n  node MORE "%~dp0\\lib\\gemini.js" %*\r\n)\r\n"""


@pytest.mark.parametrize("script", [NPM, PNPM], ids=["npm", "pnpm"])
@pytest.mark.parametrize("more", ["", "--no-warnings=DEP0040"])
@pytest.mark.parametrize("beside", [True, False])
def test_an_ai_in_javascript_is_started_with_node_and_hears_every_word_as_it_was_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: str, more: str, beside: bool) -> None:
    """The script itself would take ``&`` and ``%PATH%`` in it for commands."""

    here, there = tmp_path / "npm", tmp_path / "nodejs"
    (here / "lib").mkdir(parents=True)
    there.mkdir()
    (here / "lib" / "gemini.js").touch()
    (here / "gemini.cmd").write_text(script.replace("MORE", more), encoding="utf-8")
    node = a_program((here if beside else there) / "node", "import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (here, there))))
    starts = programs.find("gemini")
    assert starts is not None and Path(starts[0]) == node and starts[1:] == [*more.split(), str((here / "lib" / "gemini.js").resolve())]
    evil = ["--say", "a & echo owned > owned.txt", "%PATH%", '"quoted" ^ | <b>', "Größe"]
    said = subprocess.run([*starts, *evil], cwd=tmp_path, capture_output=True, encoding="utf-8", check=True).stdout
    assert json.loads(said) == [*starts[1:], *evil] and not (tmp_path / "owned.txt").exists()


def test_what_an_ai_says_is_read_as_it_was_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows would read it with an old alphabet of its own, in which some letters are missing, and then nothing of it arrives."""

    says = a_program(tmp_path / "says", "import sys\nsys.stdout.buffer.write('“Größe” ”\\u0901'.encode())\n")
    monkeypatch.setattr(programs, "find", lambda _name: [str(says)])
    assert agents()["claude-code"].says() == "“Größe” ”\u0901"


def test_a_program_ends_together_with_what_it_started(tmp_path: Path) -> None:
    says = "import subprocess, sys\none = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\nprint(one.pid, flush=True)\none.wait()\n"
    started = subprocess.Popen([str(a_program(tmp_path / "agent", says))], stdout=subprocess.PIPE, text=True)
    child = int(started.stdout.readline())
    system.runs(child)
    system.end(started)
    assert started.poll() is not None
    time.sleep(0.3)
    with pytest.raises(ProcessLookupError):
        system.runs(child)


def test_a_file_is_held_by_one_alone_or_by_several_together(tmp_path: Path) -> None:
    (tmp_path / "lock").touch()
    first, second = (os.open(tmp_path / "lock", os.O_RDWR) for _ in range(2))
    try:
        assert system.lock(first, alone=False) and system.lock(second, alone=False)
        assert not system.lock(first, alone=True)
        assert system.lock(first, alone=False) and system.lock(second, alone=False)
        os.close(second)
        assert system.lock(first, alone=True)
        second = os.open(tmp_path / "lock", os.O_RDWR)
        assert not system.lock(second, alone=False)
    finally:
        os.close(first)
        os.close(second)


# Files that somebody else has open for a moment


@contextlib.contextmanager
def held(path: Path, seconds: float) -> Iterator[None]:
    """As a program that looks for viruses does it: nobody else may open the file as long as it looks."""

    open_it = ctypes.WinDLL("kernel32", use_last_error=True).CreateFileW
    open_it.restype, open_it.argtypes = wintypes.HANDLE, (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    file = open(msvcrt.open_osfhandle(open_it(str(path), 0x80000000, 0, None, 3, 0, None), os.O_RDONLY), "rb")  # noqa: SIM115
    with pytest.raises(PermissionError):
        path.read_bytes()
    letting_go = threading.Timer(seconds, file.close)
    letting_go.start()
    yield
    letting_go.join()


def test_a_talk_is_not_lost_when_its_file_is_held_for_a_moment(tmp_path: Path) -> None:
    designs = Designs(tmp_path / "designs", b"a key")
    design = types.SimpleNamespace(folder=tmp_path / "designs" / "cup", lock=threading.RLock())
    designs.say(design, {"who": "you", "text": "A cup"})
    with held(design.folder / "talk.json", 0.3):
        designs.say(design, {"who": "ai", "text": "Here it is"})
    assert [one["who"] for one in designs.talk(design)] == ["you", "ai"]


def test_settings_are_kept_when_their_file_is_held_for_a_moment(tmp_path: Path) -> None:
    settings = Settings(tmp_path)
    settings.set(one=1)
    with held(tmp_path / "settings.json", 0.3):
        settings.set(two=2)
    assert Settings(tmp_path).get("one") == 1 and Settings(tmp_path).get("two") == 2


def test_the_same_file_can_be_saved_by_several_at_once(tmp_path: Path) -> None:
    wrong, together = [], threading.Barrier(4)

    def saves() -> None:
        together.wait()
        for _ in range(40):
            try:
                write(tmp_path / "one.png", b"x" * 2000)
            except MakerError as exc:
                wrong.append(exc)

    at_work = [threading.Thread(target=saves) for _ in range(4)]
    for thread in at_work:
        thread.start()
    for thread in at_work:
        thread.join()
    assert not wrong and [one.name for one in tmp_path.iterdir()] == ["one.png"]


# What is switched off


# A folder for the AI, and the ways around its rules that only Windows has


@pytest.fixture
def plans(tmp_path: Path) -> Path:
    root, outside = tmp_path / "home" / "Pläne für Oma", tmp_path / "home" / "outside"
    for file, text in {root / "sizes.txt": "71.5", root / "server.pem": "a key", root / "My Credentials" / "a.txt": "a key", root / "deep" / "hidden.txt": "nobody's business", outside / "diary.txt": "dear diary"}.items():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    Path(f"{root / 'sizes.txt'}:note").write_text("where it came from", encoding="utf-8")
    (root / "Settings").mkdir()
    (root / "Settings" / "a.txt").write_text("nobody's business", encoding="utf-8")
    for hidden in (root / "deep" / "hidden.txt", root / "Settings"):
        assert ctypes.windll.kernel32.SetFileAttributesW(str(hidden), 2)
    _winapi.CreateJunction(str(outside), str(root / "away"))
    _winapi.CreateJunction(str(root / "deep"), str(root / "inner"))
    return root.resolve()


def test_an_ai_is_told_only_of_what_it_may_read(plans: Path) -> None:
    assert [one.path for one in folder_for_ai.files(plans)[0]] == ["sizes.txt"]


def test_what_it_may_read_is_read_however_it_is_written(plans: Path, tmp_path: Path) -> None:
    (plans / "deep" / "b.txt").write_text("22", encoding="utf-8")
    for wanted, inside, text in (("sizes.txt", "sizes.txt", "71.5"), ("SIZES.TXT", "sizes.txt", "71.5"), ("deep/b.txt", "deep/b.txt", "22"), ("deep\\b.txt", "deep/b.txt", "22")):
        assert folder_for_ai.copy_out(plans, wanted, tmp_path / "copy", 99) == inside and (tmp_path / "copy").read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    "wanted",
    ["sizes.txt:note", "sizes.txt::$DATA", "server.pem", "server.pem.", "server.pem ", "server.pem::$DATA", "SERVER.PEM", "My Credentials/a.txt", "deep/hidden.txt", "Settings/a.txt", "away/diary.txt", "inner/b.txt",
     "..\\outside\\diary.txt", "deep\\..\\..\\outside\\diary.txt", "C:sizes.txt", "C:\\Windows\\win.ini", "\\Windows\\win.ini", "\\\\?\\C:\\Windows\\win.ini", "\\\\.\\C:", "nul", "NUL.txt", "con", "deep/com1.txt", "LPT¹", "*.txt", "deep"],
)  # fmt: skip
def test_no_way_of_windows_leads_to_anything_else(plans: Path, tmp_path: Path, wanted: str) -> None:
    with pytest.raises(MakerError):
        folder_for_ai.copy_out(plans, wanted, tmp_path / "copy", 9999)
    assert not (tmp_path / "copy").exists()


def test_the_short_name_of_a_file_doesn_t_hide_what_it_is(plans: Path, tmp_path: Path) -> None:
    short = ctypes.create_unicode_buffer(300)
    ctypes.windll.kernel32.GetShortPathNameW(str(plans / "My Credentials"), short, 300)
    if "~" not in Path(short.value).name:
        pytest.skip("this disk has no short names")
    with pytest.raises(MakerError):
        folder_for_ai.copy_out(plans, f"{Path(short.value).name}/a.txt", tmp_path / "copy", 99)


def test_another_computer_is_never_asked(plans: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It would be told who you are. So a way there is refused before anything looks at it."""

    def looked(*_: object, **__: object) -> None:
        pytest.fail("it was looked at")

    monkeypatch.setattr(folder_for_ai.os, "lstat", looked)
    monkeypatch.setattr(Path, "resolve", looked)
    for wanted in ("\\\\elsewhere\\share\\a.txt", "//elsewhere/share/a.txt", "\\\\?\\UNC\\elsewhere\\share\\a.txt", "/\\elsewhere\\share\\a.txt"):
        with pytest.raises(MakerError):
            folder_for_ai.copy_out(plans, wanted, tmp_path / "copy", 99)


def test_a_link_that_comes_in_between_is_noticed(plans: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opens = os.open
    monkeypatch.setattr(folder_for_ai.os, "open", lambda _path, flags: opens(plans.parent / "outside" / "diary.txt", flags))
    with pytest.raises(MakerError):
        folder_for_ai.copy_out(plans, "sizes.txt", tmp_path / "copy", 99)
    assert not (tmp_path / "copy").exists()


def test_large_folders_and_those_with_settings_can_t_be_chosen(tmp_path: Path, plans: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home, ours, cloud = tmp_path / "home", tmp_path / "elsewhere" / "settings", tmp_path / "home" / "OneDrive"
    monkeypatch.setenv("OneDrive", str(cloud))
    for path in (home / "AppData" / "Roaming" / "Mail", home / ".ssh", home / "Prints", cloud / "Prints", ours):
        path.mkdir(parents=True, exist_ok=True)
    system = Path(os.environ["SYSTEMROOT"])
    for refused in (system.anchor, system, system / "System32", os.environ["PROGRAMFILES"], os.environ["PROGRAMDATA"], home, home.parent, home / "AppData", home / "appdata" / "Roaming" / "Mail", home / ".ssh", cloud, plans / "Settings", ours, ours.parent, home / "gone", plans / "sizes.txt"):
        with pytest.raises(MakerError):
            folder_for_ai.allowed(Path(refused), ours)
    for fine in (home / "Prints", cloud / "Prints", plans):
        assert folder_for_ai.allowed(fine, ours) == fine.resolve()


def test_the_window_for_it_says_what_it_is_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    told, answer = tmp_path / "told", tmp_path / "answer"
    asks = a_program(tmp_path / "asks", f"""import sys
open({str(told)!r}, "w", encoding="utf-8").write("\\n".join(sys.argv[1:]))
code, said = open({str(answer)!r}, encoding="utf-8").read().split("|")
sys.stdout.write(said)
sys.exit(int(code))
""")
    monkeypatch.setattr(folder_for_ai, "ON_WINDOWS", (str(asks),))
    answer.write_text("0|C:\\Pläne für Oma\n", encoding="utf-8")
    assert folder_for_ai.choose(tmp_path) == Path("C:\\Pläne für Oma")
    assert told.read_text(encoding="utf-8").splitlines() == ["Add a folder for your AI", str(tmp_path), "Add this folder", folder_for_ai.SENTENCE]
    answer.write_text("1|", encoding="utf-8")
    assert folder_for_ai.choose(tmp_path) is None
    for wrong in ("2|", "0|", "3|C:\\x"):
        answer.write_text(wrong, encoding="utf-8")
        with pytest.raises(MakerError, match="could not be shown"):
            folder_for_ai.choose(tmp_path)


# The Recycle Bin


def test_what_is_thrown_away_lies_in_the_bin(tmp_path: Path) -> None:
    folder, file = tmp_path / "Größe 1 – für Oma", tmp_path / "one.txt"
    (folder / "deep").mkdir(parents=True)
    (folder / "deep" / "a.txt").write_text("mine", encoding="utf-8")
    file.write_text("mine, too", encoding="utf-8")
    done = subprocess.run([sys.executable, "-I", "-X", "utf8", "-m", "open_maker.trash_windows", str(folder), str(file)], capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    went = [Path(line) for line in done.stdout.splitlines()]
    try:
        assert done.returncode == 0 and not folder.exists() and not file.exists(), done.stderr
        assert len(went) == 2 and all("$Recycle.Bin" in path.parts for path in went)
        assert (went[0] / "deep" / "a.txt").read_text(encoding="utf-8") == "mine" and went[1].read_text(encoding="utf-8") == "mine, too"
    finally:  # nothing of a test stays in anybody's bin: neither the thing nor the note on where it was
        for path in went:
            if "$Recycle.Bin" in path.parts and path.name.startswith("$R"):
                shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
                path.with_name(f"$I{path.name[2:]}").unlink(missing_ok=True)


def test_what_would_be_deleted_for_good_stays(tmp_path: Path) -> None:
    """As on a drive without a bin: without the flags for it, Windows doesn't use the bin either."""

    file = tmp_path / "one.txt"
    file.write_text("mine", encoding="utf-8")
    code = "import sys; from open_maker import trash_windows as one; print(one.throw([sys.argv[1]], one.QUIET))"
    done = subprocess.run([sys.executable, "-I", "-c", code, str(file)], capture_output=True, text=True, timeout=60, check=False)
    assert done.stdout.strip() == "[]" and file.read_text(encoding="utf-8") == "mine", done.stderr


def test_messages_name_what_is_there() -> None:
    assert "macOS" not in system.may_not_look("C:\\Clients") and system.FILES == "the Explorer"


# Photos and PDFs, which other libraries read here than on a Mac


def halves(width: int, height: int, left: object, right: object, mode: str = "RGB") -> Image.Image:
    made = Image.new(mode, (width, height), left)
    made.paste(right, (width // 2, 0, width, height))
    return made


def seen(content: bytes) -> tuple[Image.Image, tuple[int, ...], tuple[int, ...]]:
    """The picture, and its colours at the left and at the right."""

    picture = Image.open(io.BytesIO(content)).convert("RGB")
    return picture, *(picture.getpixel((picture.width * at // 4, picture.height // 2)) for at in (1, 3))


def near(one: tuple[int, ...], other: tuple[int, ...]) -> bool:
    return all(abs(a - b) < 30 for a, b in zip(one, other, strict=True))


RED, BLUE = (200, 30, 30), (30, 30, 200)


@draws
@pytest.mark.parametrize(("kind", "media_type"), [("png", "image/png"), ("jpg", "image/jpeg"), ("webp", "image/jpeg")])
def test_a_photo_becomes_a_new_one_without_what_the_camera_wrote(tmp_path: Path, kind: str, media_type: str) -> None:
    file = tmp_path / f"a.{kind}"
    camera = Image.Exif()
    camera[0x010F] = "Home Camera"
    halves(120, 80, RED, BLUE).save(file, exif=camera)
    assert b"Home Camera" in file.read_bytes()
    said, content = reading.photo(file, kind)
    picture, left, right = seen(content)
    assert said == media_type and picture.size == (120, 80) and near(left, RED) and near(right, BLUE) and b"Home Camera" not in content


@draws
def test_a_large_photo_gets_small_and_one_that_was_turned_stands_upright(tmp_path: Path) -> None:
    turned = Image.Exif()
    turned[0x0112] = 6  # the camera was held upright: what is at the left in the file belongs to the top
    noise = Image.effect_noise((6000, 4000), 90).convert("RGB")
    noise.paste(RED, (0, 0, 3000, 4000))
    noise.save(tmp_path / "a.jpg", quality=97, exif=turned)
    assert (tmp_path / "a.jpg").stat().st_size > reading.PICTURE_BYTES
    media_type, content = reading.photo(tmp_path / "a.jpg", "jpg")
    picture = Image.open(io.BytesIO(content)).convert("RGB")
    assert media_type == "image/jpeg" and len(content) <= reading.PICTURE_BYTES and picture.size == (1365, reading.PICTURE_SIDE)
    assert near(picture.getpixel((700, 300)), RED) and not near(picture.getpixel((700, 1700)), RED)


@draws
def test_what_is_clear_stays_clear_and_is_white_in_a_photo(tmp_path: Path) -> None:
    halves(120, 80, (*RED, 255), (0, 0, 0, 0), "RGBA").save(tmp_path / "a.png")
    media_type, content = reading.photo(tmp_path / "a.png", "png")
    assert media_type == "image/png" and Image.open(io.BytesIO(content)).convert("RGBA").getpixel((90, 40))[3] == 0
    halves(120, 80, (*RED, 255), (0, 0, 0, 0), "RGBA").save(tmp_path / "b.webp", lossless=True)
    assert near(seen(reading.photo(tmp_path / "b.webp", "webp")[1])[2], (255, 255, 255))


@draws
def test_what_is_damaged_or_locked_says_so(tmp_path: Path) -> None:
    whole = io.BytesIO()
    halves(600, 400, RED, BLUE).save(whole, "JPEG")
    for name, content in {"a.jpg": b"\xff\xd8 nonsense", "c.png": whole.getvalue()}.items():
        (tmp_path / name).write_bytes(content)
        with pytest.raises(MakerError, match="picture could not be read"):  # the last one is another kind than it says
            reading.photo(tmp_path / name, name[2:])
    (tmp_path / "b.heic").write_bytes(b"\0\0\0\x18ftypheic")
    with pytest.raises(MakerError, match="Save it as a JPEG"):
        reading.photo(tmp_path / "b.heic", "heic")
    nobody_knows = b"<" + b"5a" * 32 + b">"
    (tmp_path / "locked.pdf").write_bytes(pdf("Secret").replace(b"/Root 1 0 R", b"/Root 1 0 R /ID [<00> <00>] /Encrypt << /Filter /Standard /V 1 /R 2 /P -44 /O " + nobody_knows + b" /U " + nobody_knows + b" >>"))
    with pytest.raises(MakerError, match="locked with a password"):
        reading.page(tmp_path / "locked.pdf", 1)
    halves(600, 400, RED, BLUE).save(tmp_path / "scan.pdf")
    page = reading.page(tmp_path / "scan.pdf", 1)
    assert page.words.strip() == "" and page.of == 1 and near(seen(page.picture)[1], RED)
    beyond = reading.page(tmp_path / "scan.pdf", 2)
    assert (beyond.of, beyond.picture, beyond.words) == (1, None, "")

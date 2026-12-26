"""What is particular to Linux, as far as it can be tried anywhere. The walls of its box are in test_box_linux.py and test_box.py."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from urllib.parse import unquote

import pytest

from open_maker import ask_linux, connect, trash_linux

only_there = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="this can only be tried on Linux")


# The window for a folder


def programs(folder: Path, *names: str) -> str:
    folder.mkdir()
    for name in names:
        file = folder / (f"{name}.exe" if sys.platform == "win32" else name)
        file.write_text("#!/bin/sh\n", encoding="utf-8")
        file.chmod(0o755)
    return str(folder)


def test_the_desktop_s_own_window_is_asked(tmp_path: Path) -> None:
    both = programs(tmp_path / "both", "zenity", "kdialog")
    for desktop, name in (("ubuntu:GNOME", "zenity"), ("KDE", "kdialog"), ("", "zenity")):
        asks = ask_linux.command("Which folder?", "/home/maya", desktop=desktop, there=both)
        assert asks and Path(asks[0]).stem.lower() == name
    assert ask_linux.command("Which folder?", "/home/maya", "Add this folder", "Your AI may read it.", there=both)[1:] == ["--file-selection", "--directory", "--title=Which folder. Your AI may read it.", "--filename=/home/maya/"]
    only = programs(tmp_path / "only", "kdialog")
    assert ask_linux.command("Which folder?", "/home/maya", desktop="GNOME", there=only)[1:] == ["--title", "Which folder?", "--getexistingdirectory", "/home/maya"]
    assert ask_linux.command("Which folder?", "/", there=programs(tmp_path / "none")) is None
    assert ask_linux.command("x", "/", there=both)[-1] == "--filename=/"


def test_without_a_screen_it_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sys, "argv", ["ask", "Which folder?", "/"])
    assert ask_linux.main() == ask_linux.NOTHING_THERE not in (0, 1)  # 1 is that somebody closed the window


# The Trash


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return tmp_path


def test_what_is_thrown_away_can_be_put_back(home: Path) -> None:
    for text in ("first", "second"):
        folder = home / "Größe 1 – für Oma"
        folder.mkdir()
        (folder / "a.txt").write_text(text, encoding="utf-8")
        there = trash_linux.throw(folder, 1000)
        assert not folder.exists() and (there / "a.txt").read_text(encoding="utf-8") == text
        note = (home / "data" / "Trash" / "info" / f"{there.name}.trashinfo").read_text(encoding="utf-8").splitlines()
        assert note[0] == "[Trash Info]" and unquote(note[1].removeprefix("Path=")) == str(folder) and " " not in note[1]
        assert note[2].startswith("DeletionDate=20") and len(note[2]) == len("DeletionDate=2026-12-24T12:00:00")
    assert sorted(one.name for one in (home / "data" / "Trash" / "files").iterdir()) == ["Größe 1 – für Oma", "Größe 1 – für Oma 2"]


def test_what_can_t_be_moved_stays_and_leaves_no_note(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (home / "a.txt").write_text("mine", encoding="utf-8")

    def refused(*_: object) -> None:
        raise OSError("another disk")

    monkeypatch.setattr(trash_linux.os, "rename", refused)
    with pytest.raises(OSError, match="another disk"):
        trash_linux.throw(home / "a.txt", 1000)
    assert (home / "a.txt").read_text(encoding="utf-8") == "mine" and not list((home / "data" / "Trash" / "info").iterdir())


def test_a_relative_place_for_the_trash_counts_for_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", "somewhere")
    assert trash_linux.home_trash() == Path.home() / ".local" / "share" / "Trash"


@only_there
def test_it_works_as_a_program_and_only_you_can_look_in(home: Path) -> None:
    (home / "a.txt").write_text("mine", encoding="utf-8")
    done = subprocess.run([sys.executable, "-I", "-m", "open_maker.trash_linux", str(home / "a.txt"), str(home / "nowhere")], capture_output=True, text=True, check=False)
    assert done.returncode == 1 and Path(done.stdout.strip()).read_text(encoding="utf-8") == "mine"
    assert stat.S_IMODE(os.stat(home / "data" / "Trash").st_mode) == 0o700


def test_claude_desktop_is_found_where_linux_keeps_its_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(connect.sys, "platform", "linux")
    monkeypatch.setattr(connect, "ELSEWHERE", connect.ON_LINUX)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(connect.Path, "home", lambda: tmp_path)
    (agent,) = (replace(one, signs=()) for one in connect.AGENTS if one.id == "claude-desktop")  # a Mac on which this runs may have it
    assert connect._file(agent) == (tmp_path / ".config" / "Claude" / "claude_desktop_config.json").resolve()
    assert not connect._is_here(agent)
    (tmp_path / ".config" / "Claude").mkdir(parents=True)
    assert connect._is_here(agent)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "elsewhere"))
    assert connect._file(agent).parent.parent == (tmp_path / "elsewhere").resolve()

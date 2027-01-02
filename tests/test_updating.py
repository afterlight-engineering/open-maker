"""What Open Maker itself does about updates, on every system. How a version is put in place stands in test_updates.py and test_update_windows.py."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from open_maker import __main__, updates
from open_maker.server import Maker, Server
from open_maker.settings import Settings
from open_maker.updates import Updates, hold


def release(folder: Path, number: int) -> Path:
    folder.mkdir(parents=True)
    (folder / ".release").write_text(f"version 0.{number}.0\nnumber {number}\n", encoding="utf-8")
    return folder


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    there = tmp_path / "program"
    release(there / "versions" / "0.1.0-1", 1)
    monkeypatch.setenv("OPEN_MAKER_HOME", str(there))
    return there


@pytest.fixture
def mine(home: Path, tmp_path: Path) -> Updates:
    return Updates(Settings(tmp_path / "settings"), root=home / "versions" / "0.1.0-1")


NEWER = {"version": "0.2.0", "number": 2, "what": []}


def until(true: Any, seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "It took too long."
        time.sleep(0.02)


def instead_of_the_installer(monkeypatch: pytest.MonkeyPatch, does: str) -> None:
    """And nothing else: what ends a program on Windows is a program, too."""

    real = subprocess.Popen
    installs = lambda command: any("update_windows" in one or "install.sh" in one for one in command)  # noqa: E731
    monkeypatch.setattr(updates.subprocess, "Popen", lambda command, *more, **how: real([sys.executable, "-c", does] if installs(command) else command, *more, **how))


def test_an_update_ends_with_open_maker(mine: Updates, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without that it would go on without anybody, or break off in the middle and leave its lock behind."""

    ticks = tmp_path / "ticks"
    goes_on = f"import time\nwhile True:\n    open({str(ticks)!r}, 'a').write('x'); time.sleep(0.05)"
    instead_of_the_installer(monkeypatch, goes_on)
    mine.settings.set(newest=NEWER)
    mine.bring(pressed=True)
    until(ticks.is_file)
    mine.close()
    until(lambda: not mine.working)
    was = ticks.stat().st_size
    time.sleep(0.4)
    assert ticks.stat().st_size == was and mine.settings.get("update_failed") is None  # that was no fault of the new version
    mine.bring(pressed=True)
    until(lambda: not mine.working)
    assert ticks.stat().st_size == was


@pytest.mark.parametrize("whose", ["its own", "of another one"])
def test_what_it_ended_leaves_no_lock_behind(whose: str, mine: Updates, home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On Windows a program that is ended can't tidy up after itself. The next update would have to wait for an hour."""

    lies = home / ".installing"
    if whose == "of another one":
        lies.mkdir()
        os.utime(lies, (time.time() - 60,) * 2)
    takes = f"import os, signal, time\nif os.name != 'nt': signal.signal(signal.SIGTERM, signal.SIG_IGN)\nos.makedirs({str(lies)!r}, exist_ok=True); open({str(home / 'there')!r}, 'w').close(); time.sleep(60)"
    instead_of_the_installer(monkeypatch, takes)
    mine.settings.set(newest=NEWER)
    mine.bring(pressed=True)
    until((home / "there").is_file)
    mine.close()
    assert lies.exists() is (whose == "of another one")


def test_on_a_full_disk_it_does_not_look_busy_for_ever(mine: Updates, monkeypatch: pytest.MonkeyPatch) -> None:
    mine.settings.set(newest=NEWER)

    def full(**_: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(mine.settings, "set", full)
    monkeypatch.setattr(threading, "excepthook", lambda *_: None)
    monkeypatch.setattr(updates.subprocess, "Popen", lambda *_, **__: (_ for _ in ()).throw(OSError("nothing starts either")))
    mine.bring(pressed=True)
    until(lambda: not mine.working, 5)
    mine.looking = True
    monkeypatch.setattr(updates, "signed_list", lambda *_: (_ for _ in ()).throw(OSError("no internet")))
    with pytest.raises(OSError, match="No space"):
        mine.look()
    assert not mine.looking


def test_a_version_that_somebody_still_runs_is_not_tidied_away(home: Path, mine: Updates) -> None:
    """An agent may have been open for days."""

    runs, idle = release(home / "versions" / "0.0.1-9", 9), release(home / "versions" / "0.0.2-8", 8)
    with subprocess.Popen([sys.executable, "-c", f"from pathlib import Path; from open_maker.updates import hold; held = hold(Path({str(runs)!r})); print('holds', flush=True); input()"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as other:
        assert other.stdout and other.stdin and other.stdout.readline().strip() == b"holds"
        mine.tidy()
        assert runs.is_dir() and not idle.exists()
        other.stdin.close()
        other.wait(10)
    mine.tidy()
    assert not runs.exists()


def test_each_start_holds_its_own_version(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    held = []
    monkeypatch.setattr(__main__, "hold", lambda: held.append(hold(home / "versions" / "0.1.0-1")) or held[0])
    monkeypatch.setattr(__main__, "_main", lambda: int(held[0].closed))
    assert __main__.main() == 0 and held[0].closed


def test_an_older_one_that_starts_says_nothing_about_the_new_one(home: Path, mine: Updates) -> None:
    trial = home / "on-trial"
    release(home / "current", 2)
    trial.write_text("new\n", encoding="utf-8")
    mine.runs()
    assert trial.read_text(encoding="utf-8") == "new\n"
    Updates(mine.settings, root=home / "current").runs()
    assert trial.read_text(encoding="utf-8") == ""


@pytest.mark.parametrize(("said", "after"), [("begun\n", "new\n"), ("", "")])
def test_a_wrong_word_is_no_fault_of_a_new_version(home: Path, monkeypatch: pytest.MonkeyPatch, said: str, after: str) -> None:
    (home / "on-trial").write_text(said, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["open-maker", "--port", "abc"])
    with pytest.raises(SystemExit):
        __main__.main()
    assert (home / "on-trial").read_text(encoding="utf-8") == after


def test_a_new_start_waits_for_a_slice(server: Server, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    busy = [True]
    monkeypatch.setattr(type(maker.slicing.jobs), "busy", property(lambda _: busy[0]))
    again = threading.Thread(target=server.start_again, daemon=True)
    again.start()
    time.sleep(0.8)
    assert again.is_alive() and not server.again
    busy[0] = False
    again.join(10)
    assert server.again

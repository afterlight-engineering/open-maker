"""Programs that Open Maker can put on this computer: slicers, AIs, and what plugins run on (Node.js and uv). It begins only when a person presses Install, never by an AI.

A slicer is its maker's own file, in the exact version and with the checksum that stand in ``catalog.json`` (``tools/installs.py`` writes
both). It is fetched and unpacked beside its place, started once, and only then gets its name there. So whatever goes wrong before that
leaves everything as it was. An AI comes with the installer of its own makers (``vendor.py``), and belongs to the person from then on.
Nothing here asks for an administrator, and nothing touches a program that somebody installed themselves.
"""

from __future__ import annotations

import contextlib
import errno
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..ai import AIs, programs
from ..engine.errors import MakerError
from ..jobs import FAILED, REMOVING, Job, Jobs
from ..plugins import RUNTIMES
from ..printing.slicers import bambu
from ..settings import Settings
from ..system import LINUX, patiently, take_away
from ..words import understood
from . import fetch, unpack, vendor

LIST = Path(__file__).with_name("catalog.json")
PROCESSORS = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
ROOM = 5  # so many times the size of the download has to be free: for itself, and for what is in it
LEFT_BEHIND = 24 * 3600  # after that long nobody is still at work in a folder of ours: the computer went off
BESIDE = ".open-maker-"
STARTING = "starting"
THEIRS = "data_dir"  # when somebody makes this folder in OrcaSlicer's own, it keeps all of their settings in there


def system() -> str:
    """As ``catalog.json`` calls this computer. An app for the Mac that is made for both processors stands there under both."""

    name = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
    return f"{name}-{PROCESSORS.get(platform.machine().lower(), 'other')}"


def _file(one: dict[str, Any], here: str) -> dict[str, Any] | None:
    """What one gets on this computer. A slicer for the newest Linux doesn't start with an older glibc. Its makers may have another file for that."""

    file = one["files"].get(here)
    kind, version = platform.libc_ver() if LINUX else ("", "")
    if file and "glibc" in file and kind == "glibc" and _numbers(version) < _numbers(file["glibc"]):
        return file.get("older")
    return file


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(number) for number in version.split(".")[:2])


def _mark(folder: Path) -> list[int] | None:
    """Which folder it is, whatever lies in it. Another one that somebody puts in the same place has another number."""

    try:
        its = folder.stat(follow_symlinks=False)
    except OSError:
        return None
    return [its.st_dev, its.st_ino]


class Installs:
    def __init__(self, settings: Settings, ais: AIs, get: fetch.Open = fetch.opened) -> None:
        self._settings, self._ais, self._get, self._here = settings, ais, get, system()
        self._list: dict[str, dict[str, Any]] = {one["id"]: one for one in understood(LIST.read_bytes()) if one["kind"] != "ai" or one["id"] in ais.known}
        self._last_step = threading.Lock()  # one that was stopped may still be on its way out when the next one begins
        self.jobs = Jobs()

    @property
    def at_work(self) -> bool:
        return self.jobs.at_work

    def all(self) -> list[dict[str, Any]]:
        jobs = self.jobs.all()
        return [self._describe(one, file, jobs.get(one["id"])) for one in self._list.values() if (file := _file(one, self._here))]

    def _describe(self, one: dict[str, Any], file: dict[str, Any], job: Job | None) -> dict[str, Any]:
        ours = self._ours(one["id"])
        here = ours is not None or self._is_here(one)
        if job and job.state == FAILED and job.kind == "install" and here:  # it came all the same, or somebody brought it meanwhile
            self.jobs.stop(one["id"])
            job = None
        return {
            "id": one["id"], "name": one["name"], "kind": one["kind"], "page": one["page"], "version": one.get("version"), "size": file.get("size"),
            "here": here, "ours": ours["version"] if ours else None,
            "job": job.describe() if job else None,
        }  # fmt: skip

    def _is_here(self, one: dict[str, Any]) -> bool:
        """Whoever put it there."""

        if one["kind"] == "runtime":
            return programs.find(RUNTIMES[one["id"]][0]) is not None
        return (self._ais.known[one["id"]].command() if one["kind"] == "ai" else bambu.available(one["name"])) is not None

    def _ours(self, name: str) -> dict[str, Any] | None:
        """What we put here, as long as it is still the same folder. Somebody may have thrown it away since, and put their own there."""

        kept = (self._settings.get("installs") or {}).get(name)
        return kept if kept and _mark(Path(kept["folder"])) == kept["mark"] else None

    def _wanted(self, name: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        one = self._list.get(name) if isinstance(name, str) else None
        file = _file(one, self._here) if one else None
        if not one or not file:
            raise MakerError(404, "unknown_program", "Open Maker can't install this here.")
        return one, file

    def start(self, name: Any) -> None:
        """Also for a newer version of one that we put here. It takes the place of the old one in a single step."""

        one, file = self._wanted(name)
        ours = self._ours(one["id"])
        if (ours and ours["version"] == one["version"]) or (not ours and self._is_here(one)):
            raise MakerError(409, "already_here", f"{one['name']} is on this computer already.")
        self.jobs.start(one["id"], Job("update" if ours else "install", {"id": one["id"]}), lambda job: self._its_own_way(one, file, job) if one["kind"] == "ai" else self._install(one, file, job))

    def _its_own_way(self, one: dict[str, Any], file: dict[str, Any], job: Job) -> None:
        vendor.install(self._ais.known[one["id"]], file, job, self._get)
        self._ais.look()

    def sign_in(self, name: Any) -> None:
        """To an AI that is here, whoever put it there."""

        known = self._ais.known.get(name) if isinstance(name, str) else None
        if not known or not known.signs_in:
            raise MakerError(404, "unknown_program", "Open Maker can't sign in there. Do it in the Terminal.")

        def work(job: Job) -> None:
            vendor.sign_in(known, job)
            self._ais.look()

        self.jobs.start(known.id, Job("sign-in", {"id": known.id}), work)

    def stop(self, name: Any) -> None:
        if not isinstance(name, str) or not self.jobs.stop(name):
            raise MakerError(404, "not_at_work", "Nothing is being installed there.")

    def remove(self, name: Any) -> None:
        """Only what we put here."""

        one, _file = self._wanted(name)
        if not self._ours(one["id"]):
            raise MakerError(409, "not_ours", f"Open Maker didn't install {one['name']}, so it doesn't remove it.")

        def work(job: Job) -> None:
            job.state = REMOVING
            with self._last_step:
                if ours := self._ours(one["id"]):
                    folder = Path(ours["folder"])
                    if (folder / THEIRS).exists():
                        raise MakerError(409, "holds_theirs", f"Your own settings of {one['name']} lie in {folder / THEIRS}. Take that folder out first, and try again.")
                    with _beside(folder) as aside:
                        _move(one["name"], folder, aside / "old")
                        self._keep(one["id"], None)

        self.jobs.start(one["id"], Job("remove", {"id": one["id"]}), work)

    def _keep(self, name: str, what: dict[str, Any] | None) -> None:
        self._settings.change("installs", lambda kept: {key: value for key, value in {**(kept or {}), name: what}.items() if value} or None)

    def _install(self, one: dict[str, Any], file: dict[str, Any], job: Job) -> None:
        ours = self._ours(one["id"])
        place = Path(ours["folder"]) if ours else _place(one)
        _free(one["name"], place, ours)
        try:
            place.parent.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(place.parent).free < file["size"] * ROOM:
                raise OSError(errno.ENOSPC, "")
            with _beside(place) as work:
                packed = work / ("download" + Path(file["url"]).suffix)
                fetch.take(file, packed, job, self._get)
                new = unpack.WAYS[file["how"]](packed, work / "new", job)
                packed.unlink()
                _starts(one, new, job)
                with self._last_step:
                    job.go_on()
                    _free(one["name"], place, ours)
                    if ours:
                        _move(one["name"], place, work / "old")
                    try:
                        if ours and (work / "old" / THEIRS).exists():
                            shutil.copytree(work / "old" / THEIRS, new / THEIRS, symlinks=True)
                        patiently(lambda: os.rename(new, place))
                    except OSError:
                        if ours:
                            os.rename(work / "old", place)
                        raise
                    self._keep(one["id"], {"version": one["version"], "folder": str(place), "mark": _mark(place)})
        except OSError as exc:
            if exc.errno == errno.ENOSPC or getattr(exc, "winerror", None) == 112:
                raise MakerError(507, "no_space", f"There isn't enough space. {one['name']} needs {file['size'] * ROOM / 1e9:.1f} GB while it is being installed.") from exc
            if isinstance(exc, PermissionError):
                raise MakerError(403, "not_allowed", f"Open Maker may not write into {place.parent}. Get {one['name']} from its own page instead.") from exc
            raise


def _place(one: dict[str, Any]) -> Path:
    """Where a person would put it. On a Mac that is the folder for all, when this person may write there, or else their own. What plugins
    run on is only for Open Maker, and lies with its own things."""

    name = one["name"]
    if one["kind"] == "runtime":
        return programs.our_runtime(one["id"])

    if sys.platform == "darwin":
        for_all = Path("/Applications")
        return (for_all if os.access(for_all, os.W_OK) else Path.home() / "Applications") / f"{name}.app"
    return bambu.our_folder(name)


def _free(name: str, place: Path, ours: dict[str, Any] | None) -> None:
    if os.path.lexists(place) and (not ours or _mark(place) != ours["mark"]):
        raise MakerError(409, "place_taken", f"{place} is there already, and Open Maker didn't put it there. Move it away, and try again. Or get {name} from its own page.")


def _move(name: str, folder: Path, to: Path) -> None:
    """In one step, so there is never half of it, and never while it runs."""

    open_ = MakerError(409, "in_use", f"{name} is open, or something of it is. Close it, and try again.")
    if _runs(folder):
        raise open_
    try:
        patiently(lambda: os.rename(folder, to))
    except PermissionError as exc:
        raise open_ from exc


def _runs(folder: Path) -> bool:
    """Windows lets nobody write to a program that runs, but lets its folder go. Elsewhere the list of what runs says it."""

    if sys.platform == "win32":
        for program in folder.glob("*.exe"):
            try:
                with open(program, "r+b"):
                    pass
            except OSError:
                return True
        return False
    try:
        listed = subprocess.run(["/bin/ps", "-axo", "args="], capture_output=True, encoding="utf-8", errors="replace", timeout=10, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return f"{folder}{os.sep}" in listed


@contextlib.contextmanager
def _beside(place: Path) -> Iterator[Path]:
    """A folder of our own on the same disk, so that the last step only changes a name. It goes at the end, whatever happened."""

    for left in place.parent.glob(BESIDE + "*"):
        with contextlib.suppress(OSError):
            if time.time() - left.stat().st_mtime > LEFT_BEHIND:
                take_away(left, or_leave_it=True)
    work = Path(tempfile.mkdtemp(prefix=BESIDE, dir=place.parent))
    try:
        yield work
    finally:
        take_away(work, or_leave_it=True)


def _starts(one: dict[str, Any], folder: Path, job: Job) -> None:
    """It has to say its version once. The first start of something new can take long: Windows looks through all of it for viruses."""

    name = one["name"]
    job.go_on()
    job.state = STARTING
    running = bambu.Running(patience=180)
    over = threading.Event()

    def watch() -> None:
        while not over.wait(0.1):
            if job.stopped:
                return running.close()

    threading.Thread(target=watch, name="maker-install", daemon=True).start()
    try:
        if one["kind"] == "runtime":
            _says(one, folder, running)
        else:
            bambu.in_folder(name, folder).version(running, by_starting=True)
    except MakerError as exc:
        job.go_on()
        print(f"[open-maker] {exc.traceback or exc}", file=sys.stderr, flush=True)  # for whoever wants to know why
        needs = "On Ubuntu, sudo apt install libopengl0 libsm6 libwebkit2gtk-4.1-0 brings what it lacks most often." if LINUX and one["kind"] == "slicer" else "Its own page says what it needs."
        raise MakerError(422, "does_not_start", f"{name} doesn't start on this computer, so it was not installed. {needs}") from exc
    finally:
        over.set()
    job.go_on()


def _says(one: dict[str, Any], folder: Path, running: bambu.Running) -> None:
    command = "node" if one["id"] == "node" else "uvx"
    inside = Path(f"{command}.exe") if sys.platform == "win32" else Path("bin", command) if one["id"] == "node" else Path(command)
    with tempfile.TemporaryDirectory(prefix="maker-version-") as held, tempfile.TemporaryFile(dir=held) as output:
        status = running.run([str(folder / inside), "--version"], Path(held), output)
        output.seek(0)
        if status or one["version"] not in output.read(1000).decode("utf-8", "replace"):
            raise MakerError(422, "does_not_start", "It says another version.")

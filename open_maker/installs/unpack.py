"""What comes out of each kind of file. Each way gets the file and a folder that isn't there yet, and says which folder is the program."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import tarfile
import zipfile
import zlib
from pathlib import Path

from ..engine.errors import MakerError
from ..jobs import Job
from ..paths import within
from ..system import end

UNPACKING = "unpacking"
MOST_FILES, MOST_BYTES = 40_000, 6_000_000_000
NOT_NEEDED = ".pdb"  # only for the people who make it, and more than half of Bambu Studio
TAKES = 600  # seconds


def _zip(packed: Path, to: Path, job: Job) -> Path:
    try:
        with zipfile.ZipFile(packed) as files:
            listed = [one for one in files.infolist() if not one.is_dir() and not one.filename.endswith(NOT_NEEDED)]
            of = sum(one.file_size for one in listed)
            if len(listed) > MOST_FILES or of > MOST_BYTES:
                raise MakerError(422, "too_large", "What was downloaded is far too large, so nothing was installed.")
            to.mkdir()
            done = 0
            for one in listed:
                _far(job, done, of)
                file = within(to, one.filename)
                file.parent.mkdir(parents=True, exist_ok=True)
                with files.open(one) as inside, open(file, "xb") as out:
                    shutil.copyfileobj(inside, out, 1 << 20)
                done += one.file_size
    except zipfile.BadZipFile as exc:
        raise _unreadable() from exc
    return _inside(to)


def _tar(packed: Path, to: Path, job: Job) -> Path:
    """Only for the Mac and Linux. Python's own filter refuses whatever leads out, also by a link."""

    of, count, took = packed.stat().st_size, 0, 0
    to.mkdir()
    try:
        with open(packed, "rb") as raw, tarfile.open(fileobj=raw, mode="r:gz") as files:
            for one in files:
                _far(job, raw.tell(), of)
                count, took = count + 1, took + one.size
                if count > MOST_FILES or took > MOST_BYTES:
                    raise MakerError(422, "too_large", "What was downloaded is far too large, so nothing was installed.")
                files.extract(one, to, filter="data")
    except (tarfile.TarError, EOFError, zlib.error) as exc:
        raise _unreadable() from exc
    return _inside(to)


def _inside(to: Path) -> Path:
    """Many pack all of it into one folder."""

    its = list(to.iterdir())
    return its[0] if len(its) == 1 and its[0].is_dir() else to


def _dmg(packed: Path, to: Path, job: Job) -> Path:
    """A disk of its own, which is opened for a moment. What is in it gets copied with everything that its signature speaks of."""

    disk = to.with_name("disk")
    disk.mkdir()
    _far(job, 0, 0)
    try:
        _runs(job, ["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(disk), str(packed)])
        apps = [one for one in disk.glob("*.app") if not one.is_symlink()]
        if len(apps) != 1:
            raise _unreadable()
        to.mkdir()
        _runs(job, ["/usr/bin/ditto", str(apps[0]), str(to / apps[0].name)])
        return to / apps[0].name
    finally:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(["/usr/bin/hdiutil", "detach", "-force", str(disk)], stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False)


def _appimage(packed: Path, to: Path, job: Job) -> Path:
    """It unpacks itself. Started as it is, it would need FUSE, which many a Linux doesn't bring any more."""

    to.mkdir()
    _far(job, 0, 0)
    packed.chmod(0o700)
    _runs(job, [str(packed), "--appimage-extract"], to)
    out = to / "squashfs-root"
    if not (out / "AppRun").is_file():
        raise _unreadable()
    return out


WAYS = {"zip": _zip, "tar": _tar, "dmg": _dmg, "appimage": _appimage}


def _far(job: Job, done: int, of: int) -> None:
    job.step(done, of)
    job.state = UNPACKING


def _runs(job: Job, command: list[str], folder: Path | None = None) -> None:
    try:
        process = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:  # no program, or a disk on which none may be started
        raise _unreadable() from exc
    try:
        for _ in range(TAKES * 10):
            job.go_on()
            with contextlib.suppress(subprocess.TimeoutExpired):
                if process.wait(0.1):
                    raise _unreadable()
                return
        raise _unreadable()
    finally:
        end(process)


def _unreadable() -> MakerError:
    return MakerError(422, "not_unpacked", "What was downloaded could not be unpacked, so nothing was installed.")

"""Bring the newest version, for the app for Windows. On a Mac `install.sh` does that, and this does the same in the same order:

    python -m open_maker.update_windows

It fetches our signed list and the version that it names, puts it beside the one that runs, and lets it show its page and draw
something. Only then does the next start take it. Python and the libraries belong to the app, so a version that wants others
is left alone: that one needs a new app.

It ends with 0 when the newest version is in place, with 75 when it is worth another try soon, with 76 when it needs a new app, and
with 1 otherwise. Its last line says why. What lies where, and who takes which version, stands in `desktop/windows/open_maker_where.py`.
"""

from __future__ import annotations

import compileall
import contextlib
import hashlib
import io
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tarfile
import time
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from .plugins import fetch
from .system import patiently, words_in
from .updates import NEW_APP, NOT_FETCHED, PAGE, ROOT, read_list, signed_list, where_from, why_not

LIBRARIES = ("uv.lock", ".python-version")
MOST_BYTES, MOST_FILES = 200_000_000, 20_000
TRY_SECONDS = 180


def _fetch(url: str) -> bytes:
    return fetch(url, MOST_BYTES)


class Stopped(Exception):  # noqa: N818 - it is what is said at the end
    def __init__(self, says: str, code: int = 1) -> None:
        super().__init__(says)
        self.code = code


def bring(home: Path, root: Path = ROOT, get: Callable[[str], bytes] = _fetch) -> str:
    lock = home / ".installing"
    (home / "versions").mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        if time.time() - lock.stat().st_mtime > 3600:  # left behind by a computer that went off
            lock.rmdir()
    try:
        lock.mkdir()
    except OSError:
        raise Stopped("Open Maker is being installed already.", NOT_FETCHED) from None
    try:
        return _bring(home, root, get)
    finally:
        with contextlib.suppress(OSError):
            lock.rmdir()


def _bring(home: Path, root: Path, get: Callable[[str], bytes]) -> str:
    try:
        text = signed_list(root, get)
    except ValueError:
        raise Stopped("The list of versions is not signed by us. Nothing was changed.") from None
    except Exception as exc:
        raise Stopped(f"{why_not(exc)} Nothing was changed.", NOT_FETCHED) from exc
    newest, checksum = read_list(text), re.search(r"^sha256 ([0-9a-f]{64})$", text, re.MULTILINE)
    if not checksum:
        raise Stopped("The list of versions can't be read. Nothing was changed.")
    version, number = newest["version"], newest["number"]
    if number <= max(_number(home / "current"), _number(root)):
        return "You have the newest version."

    print(f"Fetching version {version}", flush=True)
    try:
        packed = get(f"{where_from(root)}/open-maker-{version}.tar.gz")
    except Exception as exc:
        raise Stopped(f"Version {version} could not be fetched. {why_not(exc)} Nothing was changed.", NOT_FETCHED) from exc
    if hashlib.sha256(packed).hexdigest() != checksum[1]:
        raise Stopped(f"What was fetched is not version {version}. Nothing was changed.", NOT_FETCHED)

    new = home / "versions" / f"{version}-{number}"
    if new.exists():  # an attempt that broke off
        patiently(lambda: shutil.rmtree(new))
    unpack(packed, new)
    if any(words_in(new / name) != words_in(root / name) for name in LIBRARIES):  # one that can't be read is not another one
        shutil.rmtree(new, ignore_errors=True)
        raise Stopped(f"Version {version} needs a new app. Get it from {PAGE}, and install it over this one. Your designs stay.", NEW_APP)
    # The box may not store what Python compiles. By what is in a file, as in the app.
    compileall.compile_dir(new / "open_maker", quiet=2, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    (new / ".release").write_text(text, encoding="utf-8", newline="\n")
    try:
        print(f"Trying whether version {version} draws on this computer", flush=True)
        said = _runs(new, "--version")
        if said != version:
            raise Stopped(f"What was fetched says that it is version {said[:40] or 'nothing'}, and not {version}. Nothing was changed.")
        _runs(new, "--try")
    except Stopped:
        shutil.rmtree(new, ignore_errors=True)
        raise

    # The one to go back to is one that has really run here. The current one may have been put here quietly, and never started.
    if _number(home / "current") and not _words(home / "on-trial").strip():
        _point(home / "previous", (home / "current").resolve())
    (home / "on-trial").write_text("new\n", encoding="utf-8")  # first, so there is never a new one that is not on trial
    _point(home / "current", new)
    return f"Version {version} is ready"


def unpack(packed: bytes, to: Path) -> None:
    """All of it lies in one folder in there, and that one is left out."""

    to.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as files:
        took = 0
        for count, one in enumerate(files):
            took += one.size
            if count > MOST_FILES or took > MOST_BYTES:
                raise Stopped("What was fetched is far too large. Nothing was changed.")
            inside = PurePosixPath(*PurePosixPath(one.name).parts[1:])
            if inside.parts and (one.isfile() or one.isdir()):  # Open Maker needs no links
                files.extract(one.replace(name=str(inside), deep=False), to, filter="data")


def _runs(version: Path, what: str) -> str:
    # Without a home for updates: what is only tried shall not look for any.
    env = {**os.environ, "OPEN_MAKER_RUNS": str(version), "OPEN_MAKER_HOME": ""}
    try:
        done = subprocess.run([sys.executable, "-I", "-m", "open_maker", what], env=env, cwd=version, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=TRY_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        raise Stopped("The new version did not work on this computer: it took too long. Nothing was changed: you still have the one before.") from None
    if done.returncode:
        why = next((line.strip() for line in reversed(done.stderr.splitlines()) if line.strip()), "")
        raise Stopped(f"The new version did not work on this computer. Nothing was changed: you still have the one before. {why[:200]}".strip())
    return done.stdout.strip()


def _point(way: Path, to: Path) -> None:
    """A junction, which anybody may make on Windows. It can't be changed in one step. For the moment without it, the version inside the app is there."""

    import _winapi

    beside = way.with_name(f".{way.name}.new")
    with contextlib.suppress(FileNotFoundError):  # of an attempt that broke off
        patiently(beside.rmdir)
    _winapi.CreateJunction(str(to), str(beside))
    with contextlib.suppress(FileNotFoundError):
        patiently(way.rmdir)  # only the way: nothing behind it is touched
    patiently(lambda: beside.rename(way))


def _number(folder: Path) -> int:
    try:
        return int(read_list(_words(folder / ".release"))["number"])
    except ValueError:
        return 0


def _words(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8")
    except OSError:
        return ""


def main() -> int:
    home = os.environ.get("OPEN_MAKER_HOME")
    if sys.platform != "win32" or not home or not _number(ROOT):
        print("This Open Maker did not come with the app for Windows, so it can't update itself.")
        return 1
    try:
        print(bring(Path(home)))
        return 0
    except Stopped as exc:
        print(exc)
        return exc.code
    except (OSError, tarfile.TarError, shutil.Error) as exc:
        print(f"The new version could not be put in place: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

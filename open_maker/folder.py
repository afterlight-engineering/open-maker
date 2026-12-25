"""Where your designs are kept: another folder, and what is in the old one along with it.

Moving never loses anything. Every design is copied, and each copy is read again and compared. Only when all of them are
there and the same does Open Maker switch to the new folder, and only after that do the old ones go to the Trash. Whatever
goes wrong before, everything stays as it was. If the computer is switched off in the middle, the next start finds a note in
the settings of how far it was, and tidies up.

A folder that was there and is gone, like a drive that is not plugged in, is never replaced by an empty one.

One design alone goes to another disk in the same way (``carry``).
"""

from __future__ import annotations

import contextlib
import ctypes
import errno
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from .designs import Designs, write
from .engine.errors import MakerError
from .roots import FIRST, is_design
from .settings import Settings
from .system import WINDOWS, lock, may_not_look, patiently

try:
    import fcntl
except ImportError:  # Windows has none. For a lock it has its own (system.py)
    fcntl = None  # type: ignore[assignment]

NAME = "Open Maker"
STAGING = ".open-maker-moving-"  # beside the designs while they are copied, and never a design itself
_CUT_OFF = re.compile(re.escape(STAGING) + r"[0-9a-f]{12}")
UNSEEN = {".DS_Store", ".localized"}
ROOM_TO_SPARE = 20 * 1024**2
# What puts things into the bin, before their names. macOS has a program for it since version 15.
TRASH = (sys.executable, "-I", "-X", "utf8", "-m", "open_maker.trash_windows") if WINDOWS else ("/usr/bin/trash", "-s")
OSASCRIPT = "/usr/bin/osascript"
LOCK = "open.lock"  # in the settings: every Open Maker that runs with them holds it together with the others
COPYFILE_XATTR = 1 << 2  # copyfile.h: Finder's tags, and what else belongs to a file besides its content
ASK_SECONDS = 15 * 60
WAIT_SECONDS = 8  # one that an agent started in the background goes by itself within five (mcp_server.py)
ASKS = ("on run {what, begin}", "activate", "POSIX path of (choose folder with prompt what default location (POSIX file begin as alias))", "end run")
ON_WINDOWS = (sys.executable, "-I", "-X", "utf8", "-m", "open_maker.ask_windows")
WHERE = "Where should Open Maker keep your designs?"
WHICH = "Which folder should stand in My projects?"


def usual() -> Path:
    return Path.home() / NAME


def shown(path: Path) -> str:
    home = str(Path.home())
    return f"~{str(path)[len(home) :]}" if str(path) == home or str(path).startswith(f"{home}{os.sep}") else str(path)


class Folder:
    """``quiet`` is asked before anything moves. It raises while an AI works or something is drawn, and lets nothing begin after that."""

    def __init__(self, settings: Settings, designs: Designs, quiet: Callable[[], None] = lambda: None, given: bool = False) -> None:
        self.settings, self.designs, self._quiet, self._given = settings, designs, quiet, given
        self.done: tuple[int, int] | None = None  # while it moves: how many of how many are copied
        self.note: str | None = None  # what the person should know since the last start
        self._one = threading.Lock()
        self._asking = threading.Lock()
        designs.began, designs.carry = self.remember, self.carry
        self._lock = _opened(settings.folder / LOCK)
        alone = self._alone()
        if not alone and not self._within(WAIT_SECONDS, self._together):
            self.close()
            raise MakerError(409, "moving", "Open Maker is open already, and moves your designs to another folder right now. Start this one again in a moment.")
        self._as_noted()  # another one may have moved them since the settings were read
        with contextlib.suppress(OSError, MakerError):  # on a full disk it is tried again at the next start
            if alone:
                self._tidy_up()
        self._together()
        if settings.damaged:
            self.note = f"The settings of Open Maker could not be read, so they begin anew. The designs you see are in {shown(designs.folder)}. If yours are somewhere else, choose that folder in the settings. Nothing was deleted."
        if designs.known is None and designs.places():
            self.remember()

    def close(self) -> None:
        if self._lock is not None:
            os.close(self._lock)
            self._lock = None

    def _alone(self) -> bool:
        """Whether no other Open Maker runs with these settings, and none can begin to move or to tidy up meanwhile."""

        return self._lock is None or lock(self._lock, alone=True)

    def _together(self) -> bool:
        """Beside others, as long as none of them moves anything."""

        return self._lock is None or lock(self._lock, alone=False)

    def _within(self, seconds: float, does: Callable[[], bool]) -> bool:
        until = time.monotonic() + seconds
        while not does():
            if time.monotonic() > until:
                return False
            time.sleep(0.1)
        return True

    def _as_noted(self) -> None:
        self.settings.again()
        kept = self.settings.get("designs")
        if not self._given and isinstance(kept, dict) and isinstance(kept.get("folder"), str) and (kept["folder"], kept.get("mark")) != (str(self.designs.folder), self.designs.known):
            self.designs.use(Path(kept["folder"]), kept.get("mark"))

    def describe(self) -> dict[str, Any]:
        there = not self.designs.gone()
        done = self.done
        return {"folder": shown(self.designs.folder), "there": there, "count": self.designs.count() if there else 0, "moving": {"done": done[0], "of": done[1]} if done else None, "note": self.note}

    def remember(self) -> None:
        """From now on this folder has to be there. One that was only given for this start is nobody's choice for the next."""

        if self.designs.known is None and not self._given:
            with contextlib.suppress(OSError, MakerError):  # one that can't be written into says so itself, when something is saved
                self._switch(self.designs.folder)

    # Asking for one

    def ask(self, what: str = WHERE) -> str | None:
        """The computer's own dialog. ``None`` when the person closes it. It opens where the last folder was that somebody chose, or in their home folder: left to itself, it opens the folder that this program runs in."""

        if sys.platform not in ("darwin", "win32"):
            raise MakerError(501, "no_dialog", "Open Maker can only ask for a folder on a Mac or on Windows so far. Start it with --designs and the folder.")
        if not self._asking.acquire(blocking=False):
            raise MakerError(409, "asking", "The window to choose a folder is open already. It may be behind another one.")
        last = self.settings.get("asked_in")
        begin = Path(last) if isinstance(last, str) and Path(last).is_absolute() and Path(last).is_dir() else Path.home()
        command = ON_WINDOWS if sys.platform == "win32" else (OSASCRIPT, *(word for line in ASKS for word in ("-e", line)))
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        try:
            said = subprocess.run([*command, what, str(begin)], capture_output=True, text=True, encoding="utf-8", timeout=ASK_SECONDS, check=False, **hidden)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MakerError(500, "no_dialog", "The window to choose a folder did not answer. Try again.") from exc
        finally:
            self._asking.release()
        if sys.platform == "win32" and said.returncode not in (0, 1):  # 1 is that the person closed it (ask_windows.py)
            raise MakerError(500, "no_dialog", "Windows could not show the window to choose a folder. Start Open Maker with --designs and the folder.")
        chosen = said.stdout.removesuffix("\n") if said.returncode == 0 else ""
        if chosen:
            self.settings.set(asked_in=str(Path(chosen).parent))  # so that it stands there among its neighbours
        return chosen or None

    def plan(self, chosen: Any) -> dict[str, Any]:
        """What would happen with this folder. Nothing is changed yet."""

        to = self._target(chosen)
        gone = self.designs.gone()
        return {"folder": str(to), "shown": shown(to), "here": 0 if gone else len(self.designs.places()), "there": len(Designs(to, b"").places()), "from": shown(self.designs.folder)}

    def _target(self, chosen: Any) -> Path:
        if not isinstance(chosen, str) or not Path(chosen).is_absolute():
            raise MakerError(422, "no_folder", "Choose a folder.")
        to, now, gone = Path(chosen).resolve(), self.designs.folder.resolve(), self.designs.gone()
        planned = to.name == NAME and not to.exists() and to.parent.is_dir()  # what `plan` has answered, and is made now
        if not to.is_dir() and not planned:
            raise MakerError(404, "no_folder", f"{shown(to)} is not there.")
        try:
            if to != now and not planned and not _ours(to) and _others(to):
                to = to / NAME  # among other things they get a folder of their own
        except OSError as exc:
            raise MakerError(403, "may_not_look", may_not_look(shown(to))) from exc
        if to == now and not gone:
            raise MakerError(409, "same_folder", f"Your designs are kept in {shown(to)} already.")
        if (to != now and (to.is_relative_to(now) or now.is_relative_to(to))) or to.is_relative_to(self.settings.folder.resolve()):
            raise MakerError(409, "inside", f"{shown(to)} and the folder of your designs lie inside each other. Choose another one.")
        if (to.exists() or to.is_symlink()) and (to.is_symlink() or not to.is_dir() or (not _ours(to) and _others(to))):
            raise MakerError(409, "name_taken", f"There is already something else called {shown(to)}. Choose another folder.")
        if not os.access(to if to.is_dir() else to.parent, os.W_OK | os.X_OK):
            raise MakerError(403, "read_only", f"Open Maker may not write into {shown(to)}. Choose another folder.")
        return to

    # Using it

    def use(self, chosen: Any, move: Any) -> dict[str, Any]:
        to = self._target(chosen)
        if not self._one.acquire(blocking=False):
            raise MakerError(409, "moving", "Your designs are being moved already.")
        try:
            if not self._within(WAIT_SECONDS, self._alone):
                raise MakerError(409, "not_alone", "Open Maker is open twice, for example as an app and in the Terminal. Close the other one, and try again.")
            self._quiet()
            with self.designs.held():
                old, gone = self.designs.folder, self.designs.gone()
                designs = [] if gone else [path.relative_to(old) for path in self.designs.places()]
                items = [] if gone else [*designs, *(path.relative_to(old) for path in self.designs.boxes())]  # the deleted ones come along
                if move is not True or not items:
                    self._begin_there(to)
                    return {"moved": 0, "folder": shown(to), "from": shown(old), "left": len(designs)}
                signs = self._move(old, to, items)
            # What somebody changed there in the last second stays, and is told as well.
            self._trash(old, [item for item in items if _same(old / item, signs[item])])
            with contextlib.suppress(MakerError):
                self._notes(moving=None)
            return {"moved": len(designs), "folder": shown(to), "from": shown(old), "left": sum((old / item).exists() for item in designs)}
        finally:
            self.done = None
            self.designs.moving = False
            self._together()
            self._one.release()

    def _begin_there(self, to: Path) -> None:
        made, brought = not to.exists(), []
        try:
            to.mkdir(exist_ok=True)
            brought = _bring(self.designs.folder, to)
            self._switch(to)
        except (OSError, MakerError) as exc:
            for copy in brought:
                copy.unlink(missing_ok=True)
            _drop_mark(to, made)
            raise self._says(exc, to, self.designs.folder) from exc

    def _switch(self, to: Path) -> None:
        """The one moment at which the new folder counts. The settings are written all at once or not at all."""

        to.mkdir(parents=True, exist_ok=True)
        mark = Designs(to, b"").mark()
        self._notes(designs={"folder": str(to), "mark": mark})
        self.designs.use(to, mark)

    def _notes(self, **what: Any) -> None:
        try:
            self.settings.set(**what)
        except OSError:
            raise MakerError(507, "not_saved", f"Open Maker could not save its settings in {shown(self.settings.folder)}. Is that disk full? Nothing was changed: your designs are still in {shown(self.designs.folder)}.") from None

    def _move(self, old: Path, to: Path, items: list[Path]) -> dict[Path, dict[str, str]]:
        """Gives back what was in each design when it was compared."""

        self.done = (0, len(items))
        taken = [item for item in items if (to / item).exists() or (to / item).is_symlink()]
        if taken:
            raise MakerError(409, "name_taken", f"{shown(to)} already has a folder called “{taken[0]}”. Nothing was moved.")
        made = not to.exists()
        folders = {Path(one["path"]) for one in self.designs.look(FIRST, "")["folders"]} | {above for item in items for above in item.parents if above != Path()}
        groups = [group for group in sorted(folders, key=lambda one: len(one.parts)) if not (to / group).exists()]  # those further up first
        staging = to / f"{STAGING}{secrets.token_hex(6)}"
        note = {"from": str(old), "to": str(to), "staging": staging.name, "made": made, "items": [str(item) for item in items]}
        placed: list[Path] = []
        brought: list[Path] = []
        signs: dict[Path, dict[str, str]] = {}
        try:
            if shutil.disk_usage(to if to.exists() else to.parent).free < sum(_size(old / item) for item in items) + ROOM_TO_SPARE:
                raise OSError(errno.ENOSPC, "not enough room")
            self._notes(moving={**note, "stage": "copying"})
            to.mkdir(exist_ok=True)
            staging.mkdir()
            disk = to.stat().st_dev
            for at, item in enumerate(items):
                _still_there(to, disk)
                _copy(old / item, staging / item)
                self.done = (at + 1, len(items))
            for item in items:
                signs[item] = _signs(old / item)
                if signs[item] != _signs(staging / item, really=True):
                    raise OSError(errno.EIO, "a copy differs")
            _still_there(to, disk)
            self._notes(moving={**note, "stage": "placing"})
            for group in groups:
                (to / group).mkdir(exist_ok=True)
            for item in items:
                _put(staging / item, to / item)
                placed.append(item)
            brought = _bring(old, to)
            _sync(to, whole=True)
            _still_there(to, disk)
            self._switch(to)
        except (OSError, MakerError) as exc:
            # Back to how it was. What is taken away here are copies that were made a moment ago.
            for item in placed:
                shutil.rmtree(to / item, ignore_errors=True)
            for copy in brought:
                copy.unlink(missing_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
            for group in reversed(groups):
                with contextlib.suppress(OSError):
                    (to / group).rmdir()  # only an empty one goes
            _drop_mark(to, made)
            with contextlib.suppress(MakerError):
                self._notes(moving=None)
            raise self._says(exc, to, old) from exc
        shutil.rmtree(staging, ignore_errors=True)
        with contextlib.suppress(MakerError):
            self._notes(moving={**note, "stage": "switched"})
        return signs

    def _says(self, exc: OSError | MakerError, to: Path, old: Path, still: str = "Nothing was changed: your designs are still in") -> MakerError:
        if isinstance(exc, MakerError):
            if not isinstance(exc.__cause__, OSError):
                return exc  # it says itself what is the matter
            exc = exc.__cause__
        why = {
            errno.ENOSPC: f"There is not enough room in {shown(to)}.",
            errno.EDQUOT: f"There is not enough room in {shown(to)}.",
            errno.EROFS: f"Nothing can be written into {shown(to)}.",
            errno.EACCES: f"Open Maker may not write into {shown(to)}.",
            errno.EPERM: f"Open Maker may not write into {shown(to)}.",
        }.get(exc.errno or 0)
        if exc.filename and exc.filename2 is None and Path(str(exc.filename)).is_relative_to(old):  # with two names it is about the copy
            why = f"{shown(Path(str(exc.filename)))} could not be read."
        if not why:
            why = f"{shown(to)} went away in the middle of copying. Is the drive still there?" if exc.errno in (errno.ENXIO, errno.ENODEV, errno.ENOENT) else f"The copies in {shown(to)} did not turn out right."
        return MakerError(507, "not_moved", f"{why} {still} {shown(old)}.")

    def _trash(self, old: Path, items: list[Path]) -> None:
        """The old ones, together with their folder when nothing else is in it. They can be put back from there."""

        if not items:
            return
        with contextlib.suppress(OSError):  # what doesn't go there stays, and is told
            others = [path for path in _others(old) if not _holds(path, {old / item for item in items}) and not self._came_along(path)]
            what = [old / item for item in items] if others or old.is_symlink() else [old]
            self._throw(what)

    def carry(self, old: Path, to: Path, top: Path) -> bool:
        """One design to another disk. The old one goes only when its copy was read again and is the same. Before that, whatever goes
        wrong, all is as it was. Says whether the old one may go, also where the Trash didn't take it. ``top``: the root that it goes
        to. There lies the copy until it is whole, so that the next start finds one that was cut off (``sweep``)."""

        beside, placed = top / f"{STAGING}{secrets.token_hex(6)}", False
        try:
            if shutil.disk_usage(to.parent).free < _size(old) + ROOM_TO_SPARE:
                raise OSError(errno.ENOSPC, "not enough room")
            disk = to.parent.stat().st_dev
            _copy(old, beside / to.name)
            _still_there(to.parent, disk)
            signs = _signs(old)
            if signs != _signs(beside / to.name, really=True):
                raise OSError(errno.EIO, "a copy differs")
            _put(beside / to.name, to)
            placed = True
            _sync(to.parent, whole=True)
            _still_there(to.parent, disk)
            if not to.is_dir():
                raise OSError(errno.ENXIO, "it is not there")
        except (OSError, MakerError) as exc:
            if placed:  # a copy that was made a moment ago
                shutil.rmtree(to, ignore_errors=True)
            shutil.rmtree(beside, ignore_errors=True)
            raise self._says(exc, to.parent, old.parent, "The design is still in") from exc
        shutil.rmtree(beside, ignore_errors=True)
        if not _same(old, signs):  # what somebody changed there in the last second stays
            return False
        self._throw([old])
        return True

    def sweep(self) -> None:
        """Copies that were cut off in the middle, by a power cut or a drive that was pulled out. What they are copies of lies where it was."""

        if not self._alone():
            self._together()  # on Windows the failed try has let go of it
            return  # another Open Maker may be moving something right now
        try:
            for root in self.designs.roots:
                if not self.designs.gone(root):
                    for one in root.folder.glob(f"{STAGING}*"):
                        if _CUT_OFF.fullmatch(one.name) and one.is_dir() and not one.is_symlink():
                            shutil.rmtree(one, ignore_errors=True)
        except OSError:
            pass  # at the next start, then
        finally:
            self._together()

    def _throw(self, what: list[Path]) -> None:
        """Into the Trash, or into the Recycle Bin of Windows. Where there is none, or it doesn't take it, it stays."""

        if Path(TRASH[0]).is_file():
            hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                subprocess.run([*TRASH, *map(str, what)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300, check=False, **hidden)

    def _came_along(self, path: Path) -> bool:
        """What every AI should know, and their filaments: a copy of it lies in the new folder."""

        new = self.designs.folder / path.name
        return path.name in Designs.BESIDE and path.is_file() and not path.is_symlink() and new.is_file() and new.read_bytes() == path.read_bytes()

    def _tidy_up(self) -> None:
        """The last move was cut off in the middle. Nothing is deleted here but unfinished copies."""

        note = self.settings.get("moving")
        if not isinstance(note, dict):
            return
        try:
            old, to, items = Path(note["from"]), Path(note["to"]), [Path(item) for item in note["items"]]
            staging, stage = to / Path(note["staging"]).name, note["stage"]
        except (KeyError, TypeError, ValueError):
            return self.settings.set(moving=None)
        if not staging.name.startswith(STAGING):
            return self.settings.set(moving=None)
        if (self.settings.get("designs") or {}).get("folder") == str(to):
            stage = "switched"  # only the note about it could not be written
        with contextlib.suppress(OSError, MakerError):
            if stage == "placing" and to.is_dir():
                # All copies were compared already, so the rest of them only has to be put in its place, and looked at once more.
                for item in items:
                    if (staging / item).is_dir() and not (to / item).exists():
                        (to / item).parent.mkdir(parents=True, exist_ok=True)
                        _put(staging / item, to / item)
                _bring(old, to)
                if all(not (staging / item).exists() and _signs(old / item) == _signs(to / item, really=True) for item in items):
                    self._switch(to)
                    stage = "switched"
            if to.is_dir():
                shutil.rmtree(staging, ignore_errors=True)
            if stage == "copying":
                _drop_mark(to, bool(note.get("made")))
        if stage == "switched":
            self.note = f"Open Maker was ended while it moved your designs. All of them are in {shown(to)} now." + (f" The old ones are still in {shown(old)}: have a look, and then delete them yourself." if any((old / item).exists() for item in items) else "")
        else:
            self.note = f"Open Maker was ended while it moved your designs to {shown(to)}. Nothing was changed: they are still in {shown(old)}."
        return self.settings.set(moving=None)


def _bring(old: Path, to: Path) -> list[Path]:
    """What every AI should know and the person's filaments go along, also when the designs stay. A folder that has its own keeps that."""

    brought = []
    for name in Designs.BESIDE:
        one, new = old / name, to / name
        if one.is_file() and not one.is_symlink() and not new.exists() and not new.is_symlink():
            write(new, one.read_bytes())
            brought.append(new)
    return brought


def _others(folder: Path) -> list[Path]:
    """What a person sees in it, or has hidden there."""

    return [path for path in folder.iterdir() if not _of_macos(path) and path.name != Designs.MARK and not path.name.startswith(STAGING)]


def _of_macos(path: Path) -> bool:
    """Finder's own files, which come and go, and the shadow ``._x`` that macOS puts beside each ``x`` on a USB stick."""

    return path.name in UNSEEN or (path.name.startswith("._") and path.with_name(path.name[2:]).exists())


def _ours(folder: Path) -> bool:
    return (folder / Designs.MARK).is_file() or any((path / "design.json").is_file() for path in folder.iterdir())


def _holds(path: Path, items: set[Path]) -> bool:
    """Whether it is one of the designs, or a folder that holds nothing but them, or nothing at all."""

    return path in items or (path.is_dir() and not path.is_symlink() and all(_holds(one, items) for one in path.iterdir() if not _of_macos(one)))


def _still_there(folder: Path, disk: int) -> None:
    """When a drive is pulled out, an empty folder of its name may stay, on this computer's own disk."""

    if folder.stat().st_dev != disk:
        raise OSError(errno.ENXIO, "another disk")


def _drop_mark(folder: Path, made: bool) -> None:
    """Takes a folder away again that was only made for a move that did not happen."""

    if made and folder.is_dir() and not _others(folder):
        (folder / Designs.MARK).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            folder.rmdir()


def _all(folder: Path, inside: Path = Path(), of_a_design: bool = False) -> Iterator[tuple[Path, str]]:
    """Everything in it, folders before what is in them. A link is a thing of its own, wherever it leads. One that can't be looked into is an error, and not empty."""

    of_a_design = of_a_design or is_design(folder / inside)
    for path in sorted((folder / inside).iterdir()):
        relative = inside / path.name
        if _of_macos(path):
            continue
        if path.is_symlink():
            yield relative, "link"
        elif of_a_design and path.is_junction():
            continue  # copied, what it leads to would belong to the design. It stays where it is
        elif path.is_dir():
            yield relative, "folder"
            yield from _all(folder, relative, of_a_design)
        elif path.is_file():
            yield relative, "file"
        else:
            raise OSError(errno.EINVAL, "neither a file nor a folder")


def _size(folder: Path) -> int:
    return sum((folder / path).lstat().st_size for path, kind in _all(folder) if kind == "file")


def _copy(one: Path, to: Path) -> None:
    to.mkdir(parents=True)
    for path, kind in _all(one):
        if kind == "folder":
            (to / path).mkdir()
        elif kind == "link":
            os.symlink(os.readlink(one / path), to / path)
            continue
        else:
            shutil.copy2(one / path, to / path)
            _sync(to / path)
        _tags(one / path, to / path)
    _tags(one, to)


def _tags(one: Path, to: Path) -> None:
    """The colours and tags from Finder. They come along where the disk can hold them."""

    if sys.platform == "darwin":
        with contextlib.suppress(OSError, AttributeError):
            ctypes.CDLL(None).copyfile(os.fsencode(one), os.fsencode(to), None, COPYFILE_XATTR)


def _signs(folder: Path, really: bool = False) -> dict[str, str]:
    """What is in it, and a checksum of each file. ``really``: read from the disk, not from what macOS still remembers of it."""

    signs = {}
    for path, kind in _all(folder):
        name = unicodedata.normalize("NFC", str(path))  # some disks write an umlaut in two pieces
        if kind == "file":
            with (folder / path).open("rb") as file:
                if really and hasattr(fcntl, "F_NOCACHE"):  # macOS
                    fcntl.fcntl(file.fileno(), fcntl.F_NOCACHE, 1)
                signs[name] = hashlib.file_digest(file, "sha256").hexdigest()
        else:
            signs[name] = kind if kind == "folder" else os.readlink(folder / path)
    return signs


def _same(folder: Path, signs: dict[str, str]) -> bool:
    try:
        return _signs(folder) == signs
    except OSError:
        return False


def _sync(path: Path, whole: bool = False) -> None:
    """To the disk. ``whole``: out of the memory of the disk itself, too, for everything until now. That takes a moment, so it is done once."""

    if WINDOWS and path.is_dir():  # it writes the names in a folder down by itself
        return
    handle = os.open(path, os.O_RDWR | os.O_BINARY if WINDOWS else os.O_RDONLY)  # as text, Windows would cut a last byte of 26 off
    try:
        os.fsync(handle)
        if whole and hasattr(fcntl, "F_FULLFSYNC"):
            with contextlib.suppress(OSError):  # not every disk knows it
                fcntl.fcntl(handle, fcntl.F_FULLFSYNC)
    finally:
        os.close(handle)


def _opened(path: Path) -> int | None:
    try:
        return os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0), 0o600)
    except OSError:
        return None


def _put(one: Path, to: Path) -> None:
    """Never over something that is there: ``rename`` would replace an empty folder without a word."""

    if to.exists() or to.is_symlink():
        raise MakerError(409, "name_taken", f"{shown(to.parent)} already has a folder called “{to.name}”. Nothing was moved.")
    patiently(lambda: os.rename(one, to))

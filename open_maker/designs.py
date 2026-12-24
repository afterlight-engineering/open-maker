"""Your designs: a folder of plain files that belong to you.

    Open Maker/
      cable-clip-3f9a1c/
        design.json          its title, its versions, which one is shown, the filament that was chosen for it, and what was
                             changed by hand and not saved yet
        talk.json            what you and your AI said
        1/part.py            the program that draws version 1
        1/part.stl           version 1 as a mesh
        1/version.json       its sizes, how its joints were left, and what it says about itself
        1/part.step          its exact shape, once somebody saved it that way
        files/               what you brought along (brought.py)

Designs may also lie in folders of the person's own, one level deep: ``Open Maker/Gifts/cable-clip-3f9a1c``. Such a folder is
nothing but a folder. It can be made, renamed and filled in Finder as well as on the page.

Lengths are millimetres, and Z points up. ``format`` is the number of this layout, so that a later Open Maker can still open
what this one saved. ``parts`` is empty for a design in one part. Otherwise it names each and says how many of the triangles
in ``part.stl`` are its own, one part after the other, and how it lies and opens (``parts/named.py``).

A deleted design lies complete in ``.deleted/<key>/``, hidden, until the person brings it back or removes it for good. An
archived one stays where it is, and its ``design.json`` says so.

Nothing else is kept anywhere. Copy the folder and you have a copy, delete it and it is gone. A hidden file in it,
``.open-maker.json``, says which folder it is, so that an empty one of the same name on another drive is not taken for it.

A design's program is only run again when this Open Maker wrote it itself, which a mark in ``version.json`` shows. Somebody
else's design can be looked at, but its program is not run: a Mac's locked box is meant for one's own work.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import hmac
import itertools
import json
import os
import re
import secrets
import shutil
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .engine import Drawing
from .engine.errors import MakerError
from .engine.geometry import is_number, size_mm
from .engine.stl import Triangle, read_stl_bytes
from .filaments.filament import Filament, sound
from .parts import named
from .system import patiently, words_in

_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_KEY = re.compile(r"[0-9a-f]{12}\Z")
_NOT_IN_A_NAME = re.compile(r'[/\\:*?"<>|\x00-\x1f]')  # on a Mac, on Windows, or on a drive that both read
FORMAT = 1
MAX_TITLE = 80
MAX_GROUP = 60
MESHES_IN_MEMORY = 4


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def write(path: Path, content: bytes | str) -> None:
    """All of it or nothing, so a full disk or a power cut never leaves half a file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    beside = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        beside.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        patiently(lambda: os.replace(beside, path))
    except OSError as exc:
        beside.unlink(missing_ok=True)
        raise MakerError(507, "not_saved", f"Open Maker could not save into {path.parent}. Is the disk full?") from exc


def as_json(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(words_in(path))
    except (OSError, ValueError) as exc:
        raise MakerError(404, "unknown_design", "This design is not here, or its files are damaged.") from exc
    if not isinstance(value, dict):
        raise MakerError(404, "unknown_design", "This design's files are damaged.")
    return value


@dataclass(frozen=True)
class Version:
    number: int
    code: str
    schema: dict[str, dict[str, float | str]]
    sizes: dict[str, float]
    size_mm: list[float]
    notes: list[str]
    made_at: str
    why: str
    ours: bool  # this Open Maker wrote its program, so it may be run again
    folder: Path
    parts: list[dict[str, Any]] = field(default_factory=list)  # empty: it is in one. As the program says them
    bent: dict[str, float] = field(default_factory=dict)  # the joints that somebody left otherwise, by the names of their parts

    @property
    def posed(self) -> list[dict[str, Any]]:
        """Its parts as they stand."""

        return named.posed(self.parts, self.bent)

    @property
    def stl(self) -> bytes:
        return (self.folder / "part.stl").read_bytes()


@dataclass
class Design:
    id: str
    folder: Path
    title: str
    made_at: str
    shown: int = 0
    versions: list[dict[str, Any]] = field(default_factory=list)  # number, why and when, oldest first
    sessions: dict[str, str] = field(default_factory=dict)  # which conversation of which AI goes on here
    named: bool = False  # the person gave it its name, so no AI changes that
    archived: bool = False
    filament: Filament | None = None  # what it is shown in. It changes nothing in the shape
    painted: bool = False  # the person chose it, so no AI changes that
    unsaved: dict[str, dict[str, dict[str, float]]] = field(default_factory=dict)  # for the number of a version: its "sizes" and joints ("bent") that were changed by hand since
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def same_as(self, other: Design) -> bool:
        """The same design and as far, and not a copy that somebody has worked on."""

        return all(getattr(self, what) == getattr(other, what) for what in ("made_at", "versions", "title", "named", "archived", "filament"))

    def describe(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "made_at": self.made_at, "shown": self.shown, "versions": self.versions, "archived": self.archived, **({"filament": self.filament} if self.filament else {}), **({"unsaved": self.unsaved} if self.unsaved else {})}


def writes(method: Callable[..., Any]) -> Callable[..., Any]:
    """For everything that changes a file: not while the designs are being moved, and not into a folder that is gone."""

    @functools.wraps(method)
    def does(self: Designs, *given: Any, **more: Any) -> Any:
        self.has_to_be_there()
        while not self._gate.acquire(timeout=0.1):
            self._stands_still()
        try:
            self._stands_still()
            if given and isinstance(given[0], Design):
                self._find_again(given[0])
            return method(self, *given, **more)
        finally:
            self._gate.release()

    return does


class Designs:
    MARK = ".open-maker.json"
    KNOWS = "For my AI.txt"  # what the person wants every AI to know, in their own words
    FILAMENTS = "my-filaments.json"  # the ones they have at home
    BESIDE = (KNOWS, FILAMENTS)  # these files are theirs as well, and go along when the designs move
    MAX_KNOWS = 4000
    DELETED = ".deleted"

    def __init__(self, folder: Path, key: bytes, known: str | None = None) -> None:
        self.folder = folder
        self.known = known  # what the mark in this folder said the last time. None: nothing was ever kept there
        self.moving = False  # they are being moved, and nothing may be written meanwhile
        self.began: Callable[[], None] = lambda: None  # told when the first design is saved here
        self._key = key
        self._open: dict[str, Design] = {}
        self._lock = threading.Lock()
        self._gate = threading.RLock()  # held for each change, and for the whole of a move
        self._meshes: OrderedDict[tuple[str, int], list[Triangle]] = OrderedDict()
        self._sizes: dict[tuple[str, int, str], list[float] | None] = {}  # how large each one is in all, for the list

    # The folder

    def places(self) -> list[Path]:
        """The folder of each design, whether it can be read or not."""

        return [*_designs_in(self.folder), *(path for group in self.groups() for path in _designs_in(self.folder / group))]

    def groups(self) -> list[str]:
        """The folders that a person has made in it for some of them."""

        return sorted((path.name for path in _folders_in(self.folder) if not (path / "design.json").exists() and not (path / self.MARK).exists()), key=str.casefold)

    def _named(self) -> dict[str, Path]:
        """The name that each design has in an address. Two folders may hold one of the same name, when somebody copied it."""

        named: dict[str, Path] = {}
        for path in self.places():
            if _ID.match(path.name):
                name = path.name if path.name not in named else f"{path.name}-in-{hashlib.sha256(path.parent.name.encode('utf-8')).hexdigest()[:6]}"
                named.setdefault(name, path)
        return named

    def _group_of(self, path: Path) -> str | None:
        return None if path.parent == self.folder else path.parent.name

    def _find_again(self, design: Design) -> None:
        """Somebody may have moved its folder in Finder while it was open here. And nobody may write down an old list of its versions."""

        with self._lock:
            known = self._open.setdefault(design.id, design)
            if known is not design:
                if not known.same_as(design):
                    raise MakerError(409, "changed_meanwhile", f"“{design.title}” was changed somewhere else meanwhile. Open it again.")
                self._open[design.id] = design
        if not (design.folder / "design.json").is_file() or not design.folder.is_relative_to(self.folder):
            found = self._named().get(design.id)
            if found is None or not self._load(design.id, found).same_as(design):
                raise self._missing(design.id) or MakerError(404, "unknown_design", f"“{design.title}” is not in the folder of your designs any more.")
            design.folder = found

    def gone(self) -> bool:
        """It was here, and now it isn't: its drive is not plugged in, or it was deleted or renamed."""

        if self.known is None:
            return False
        try:
            if not self.folder.is_dir():
                return True
            says = self._mark_says()  # without a mark, somebody may have copied the designs back without the hidden file
            return says != self.known and (says is not None or not self.places())
        except OSError:
            return True

    def has_to_be_there(self) -> None:
        if self.gone():
            raise MakerError(503, "folder_gone", f"The folder of your designs is not there: {self.folder}. Is its drive plugged in? You can choose another folder in the settings.")

    def mark(self) -> str:
        """Says which folder this is, for the next start."""

        found = self._mark_says()
        if not found:
            found = secrets.token_hex(8)
            write(self.folder / self.MARK, as_json({"format": FORMAT, "id": found}))
        return found

    def _mark_says(self) -> str | None:
        try:
            said = json.loads(words_in(self.folder / self.MARK))["id"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return said if isinstance(said, str) and said else None

    def use(self, folder: Path, known: str | None) -> None:
        """From now on they are here. What is open and came along stays open: whoever works on it goes on in the new place."""

        with self._lock:
            before, self.folder, self.known = self.folder, folder, known
            if folder == before:
                return
            for name, design in list(self._open.items()):
                there = folder / design.folder.relative_to(before)
                if (there / "design.json").is_file():
                    design.folder = there
                else:
                    del self._open[name]
                    self._meshes = OrderedDict((slot, mesh) for slot, mesh in self._meshes.items() if slot[0] != name)

    @contextlib.contextmanager
    def held(self) -> Iterator[None]:
        """For a move: waits until the last change is written, and lets none begin before it is over."""

        with self._gate:
            yield

    def _stands_still(self) -> None:
        if self.moving:
            raise MakerError(409, "moving", "Your designs are being moved right now. Try it again in a moment.")

    # Which designs there are

    def all(self) -> list[dict[str, Any]]:
        """Newest first."""

        self.has_to_be_there()
        found = []
        for name, path in self._named().items():
            try:
                design = self._read(name, path)
            except MakerError:
                continue
            last = design.versions[-1]["made_at"] if design.versions else design.made_at
            found.append({"id": design.id, "title": design.title, "versions": len(design.versions), "shown": design.shown, "changed_at": last, "group": self._group_of(path), "archived": design.archived, "size_mm": self._size_of(design), **({"colour": design.filament["hexes"][0]} if design.filament else {})})
        return sorted(found, key=lambda one: one["changed_at"], reverse=True)

    def untouched(self, program: str) -> Design | None:
        """One that is still exactly this program, and nobody has said anything about it."""

        for one in self.all():
            design = self.open(one["id"])
            if not design.archived and len(design.versions) == 1 and not design.unsaved and not self.talk(design) and self.version(design, 1).code == program:
                return design
        return None

    @writes
    def new(self, title: str) -> Design:
        title = tidy(title)
        design_id = _new_id(title)
        design = Design(design_id, self.folder / design_id, title, now())
        with self._lock:
            self._open[design_id] = design
        self._save(design)
        self.began()
        return design

    def open(self, design_id: Any) -> Design:
        if not isinstance(design_id, str) or len(design_id) > 80 or not _ID.match(design_id):
            raise MakerError(404, "unknown_design", "There is no design with this name.")
        self.has_to_be_there()
        folder = self._named().get(design_id)
        if folder is None:
            raise self._missing(design_id) or MakerError(404, "unknown_design", "There is no design with this name.")
        return self._read(design_id, folder)

    def _read(self, design_id: str, folder: Path) -> Design:
        with self._lock:
            known = self._open.get(design_id)
        if known and known.folder == folder:
            return known
        design = self._load(design_id, folder)
        with self._lock:
            known = self._open.get(design_id)
            if known and known.same_as(design):  # it was only moved, and somebody may be working on it
                known.folder = folder
                return known
            self._open[design_id] = design
            return design

    @staticmethod
    def _load(design_id: str, folder: Path) -> Design:
        kept = _read(folder / "design.json")
        if type(kept.get("format")) is not int or kept["format"] > FORMAT:
            raise MakerError(409, "newer_design", "This design was saved by a newer Open Maker. Update this one to open it.")
        try:
            versions = [
                {"number": int(one["number"]), "why": str(one.get("why", "")), "made_at": str(one.get("made_at", ""))}
                for one in kept.get("versions", [])
            ]
            sessions = {str(ai): str(session) for ai, session in dict(kept.get("sessions", {})).items()}
            return Design(design_id, folder, tidy(str(kept.get("title", design_id))), str(kept.get("made_at", "")), int(kept.get("shown", 0)), versions, sessions, kept.get("named") is True, kept.get("archived") is True, sound(kept.get("filament")), kept.get("painted") is True, _unsaved(kept.get("unsaved"), versions))
        except (KeyError, TypeError, ValueError) as exc:
            raise MakerError(404, "unknown_design", "This design's files are damaged.") from exc

    @writes
    def rename(self, design: Design, title: Any, by_hand: bool = False) -> None:
        """A name follows what the design has become, until the person gives it one. Theirs stays."""

        with design.lock:
            if design.named and not by_hand:
                return
            design.title, design.named = tidy(title), by_hand
            self._save(design)

    @writes
    def paint(self, design: Design, filament: Filament, by_hand: bool = False) -> None:
        """Like the name: its colour follows what the design has become, until the person chooses one."""

        with design.lock:
            if design.painted and not by_hand:
                return
            design.filament, design.painted = filament, by_hand
            self._save(design)

    def _save(self, design: Design) -> None:
        write(design.folder / "design.json", as_json({"format": FORMAT, **design.describe(), "named": design.named, "painted": design.painted, "sessions": design.sessions}))

    def _size_of(self, design: Design) -> list[float] | None:
        last = next((one["made_at"] for one in design.versions if one["number"] == design.shown), None)
        if last is None:
            return None
        key = (design.id, design.shown, last)
        if key not in self._sizes:
            try:
                size = _read(design.folder / str(design.shown) / "version.json").get("size_mm")
            except MakerError:
                size = None
            self._sizes[key] = size if isinstance(size, list) and len(size) == 3 and all(type(one) in (int, float) for one in size) else None
        return self._sizes[key]

    # Put away, made twice, deleted

    @writes
    def archive(self, design: Design, archived: bool) -> None:
        with design.lock:
            design.archived = archived
            self._save(design)

    @writes
    def duplicate(self, design: Design) -> Design:
        """With all its versions, but without what was said: that conversation belongs to the first one."""

        titles = {one["title"].casefold() for one in self.all()}
        numbered = re.fullmatch(r"(.+) \d+", design.title)
        words = numbered[1] if numbered and numbered[1].casefold() in titles else design.title
        title = next(says for number in itertools.count(2) if (says := f"{words[: MAX_TITLE - 5].rstrip()} {number}").casefold() not in titles)
        with design.lock:
            twin = Design(_new_id(title), design.folder, title, now(), design.shown, [dict(one) for one in design.versions], named=design.named, filament=design.filament, painted=design.painted)
            place, beside = design.folder.parent / twin.id, design.folder.parent / f".{twin.id}"
            try:
                beside.mkdir()
                for one in twin.versions:
                    shutil.copytree(design.folder / str(one["number"]), beside / str(one["number"]), symlinks=True)
                twin.folder = beside
                self._save(twin)
                patiently(lambda: os.rename(beside, place))
            except (OSError, MakerError) as exc:
                shutil.rmtree(beside, ignore_errors=True)
                raise MakerError(507, "not_copied", f"“{design.title}” could not be duplicated. Is the disk full?") from exc
        twin.folder = place
        with self._lock:
            self._open[twin.id] = twin
        return twin

    @writes
    def delete(self, design: Design) -> str:
        """Into a hidden folder beside the others, from which it can be brought back. Nothing empties that by itself."""

        key = secrets.token_hex(6)
        box = self.folder / self.DELETED / key
        with design.lock:
            try:
                write(box / "deleted.json", as_json({"format": FORMAT, "design": design.id, "title": design.title, "group": self._group_of(design.folder), "at": now()}))
                patiently(lambda: os.rename(design.folder, box / design.folder.name))
            except (OSError, MakerError) as exc:
                shutil.rmtree(box, ignore_errors=True)
                raise MakerError(507, "not_deleted", f"“{design.title}” could not be deleted. It is still where it was.") from exc
        self._forget(design.id)
        return key

    def deleted(self) -> list[dict[str, Any]]:
        """Last deleted first."""

        found = []
        for box in self.boxes():
            try:
                about = _read(box / "deleted.json")
                took = sum(path.lstat().st_size for path in box.rglob("*") if path.is_file())
            except (MakerError, OSError):
                continue
            found.append({"key": box.name, "design": str(about.get("design", "")), "title": tidy(str(about.get("title", ""))), "at": str(about.get("at", "")), "group": about.get("group"), "bytes": took})
        return sorted(found, key=lambda one: one["at"], reverse=True)

    def boxes(self) -> list[Path]:
        """Where the deleted ones lie, each with a note on where it was."""

        inside = self.folder / self.DELETED
        return [] if inside.is_symlink() else [box for box in _folders_in(inside) if _KEY.match(box.name) and len(_designs_in(box)) == 1]

    @writes
    def bring_back(self, key: Any) -> str:
        """To where it was. If its folder is gone it comes to the others, and if its place is taken it gets one beside that."""

        box = self._box(key)
        (inside,), group = _designs_in(box), _read(box / "deleted.json").get("group")
        parent = self.folder / group if group in self.groups() else self.folder
        name = inside.name
        while (parent / name).exists() or (parent / name).is_symlink():
            name = f"{inside.name[:70]}-{secrets.token_hex(2)}"
        self._does(lambda: os.rename(inside, parent / name))
        shutil.rmtree(box, ignore_errors=True)
        back = next(id_ for id_, path in self._named().items() if path == parent / name)
        self._forget(back)
        return back

    @writes
    def remove(self, key: Any) -> None:
        """For good. Only when the person has said so twice."""

        box = self._box(key)
        self._does(lambda: shutil.rmtree(box))

    def _box(self, key: Any) -> Path:
        found = next((box for box in self.boxes() if box.name == key), None)
        if found is None:
            raise MakerError(404, "unknown_design", "This design is not among the deleted ones any more.")
        return found

    def _forget(self, design_id: str) -> None:
        with self._lock:
            self._open.pop(design_id, None)
            self._meshes = OrderedDict((slot, mesh) for slot, mesh in self._meshes.items() if slot[0] != design_id)

    def _missing(self, design_id: str) -> MakerError | None:
        """For whoever still has it open: another window, or an agent."""

        title = next((one["title"] for one in self.deleted() if one["design"] == design_id), None)
        return MakerError(410, "deleted", f"“{title}” is deleted. You can bring it back in My designs, under Deleted.") if title else None

    # What every AI should know

    def knows(self) -> str:
        """Never through a link: a folder from somebody else could have one that leads to a secret, and this goes to an AI."""

        file = self.folder / self.KNOWS
        try:
            if file.is_symlink() or not file.is_file():
                return ""
            with file.open("rb") as opened:
                return opened.read(4 * self.MAX_KNOWS).decode("utf-8", "replace").strip()[: self.MAX_KNOWS]
        except OSError:
            return ""

    @writes
    def know(self, text: Any) -> str:
        text = text.replace("\r\n", "\n").strip() if isinstance(text, str) else None
        if text is None or len(text) > self.MAX_KNOWS:
            raise MakerError(422, "too_long", f"This may have {self.MAX_KNOWS} letters at most.")
        if text:
            write(self.folder / self.KNOWS, text + "\n")
            self.began()
        else:
            self._does(lambda: (self.folder / self.KNOWS).unlink(missing_ok=True))
        return text

    @writes
    def put_beside(self, name: str, content: str) -> None:
        write(self.folder / name, content)
        self.began()

    # Folders for some of them

    @writes
    def new_group(self, name: Any) -> str:
        name = self._group_name(name)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._does(lambda: (self.folder / name).mkdir())
        self.began()
        return name

    @writes
    def rename_group(self, group: Any, name: Any) -> str:
        path = self._group(group)
        name = self._group_name(name, but=group)
        self._does(lambda: os.rename(path, self.folder / name))
        for design in list(self._open.values()):
            if design.folder.parent == path:
                design.folder = self.folder / name / design.folder.name
        return name

    @writes
    def remove_group(self, group: Any) -> None:
        """Only an empty one. What is in it belongs to the person."""

        path = self._group(group)
        if any(one.name != ".DS_Store" for one in path.iterdir()):
            raise MakerError(409, "not_empty", f"There is still something in “{group}”. Move it out first.")
        (path / ".DS_Store").unlink(missing_ok=True)
        self._does(path.rmdir)

    @writes
    def put(self, design: Design, group: Any) -> str:
        """Into one of the folders, or with ``None`` out of it. Gives back its name in addresses, which can be another one now."""

        to = (self.folder if group is None else self._group(group)) / design.folder.name
        with design.lock:
            if to != design.folder:
                if to.exists() or to.is_symlink():
                    raise MakerError(409, "name_taken", f"There is already a folder called “{to.name}” in “{to.parent.name}”.")
                self._does(lambda: os.rename(design.folder, to))
                design.folder = to
        name = next(name for name, path in self._named().items() if path == to)
        if name != design.id:
            with self._lock:
                self._open.clear()
        return name

    def _group(self, name: Any) -> Path:
        if name not in self.groups():
            raise MakerError(404, "unknown_group", "This folder is not there any more.")
        return self.folder / name

    def _group_name(self, name: Any, but: str | None = None) -> str:
        name = _one_line(name) if isinstance(name, str) else ""
        if not name or len(name) > MAX_GROUP or name.startswith(".") or name.endswith(".") or _NOT_IN_A_NAME.search(name):
            raise MakerError(422, "bad_name", f"Give the folder a name of 1 to {MAX_GROUP} letters, without a dot at its beginning or end and without / \\ : * ? \" < > |.")
        there = next((path.name for path in self.folder.iterdir() if _alike(path.name) == _alike(name)), None) if self.folder.is_dir() else None
        there = next((file for file in self.BESIDE if _alike(file) == _alike(name)), there)  # a file of that name may come later
        if there and there != but:
            raise MakerError(409, "name_taken", f"There is already something called “{there}”.")
        return name

    @staticmethod
    def _does(change: Callable[[], Any]) -> None:
        try:
            patiently(change)
        except OSError as exc:
            raise MakerError(507, "not_changed", f"This could not be changed in your folder: {exc.strerror or exc}.") from exc

    # Its versions

    @writes
    def change(self, design: Design, number: int, sizes: dict[str, float], bent: dict[str, float]) -> None:
        """What somebody changed by hand and hasn't saved. It waits here until they do, or until nothing differs any more."""

        with design.lock:
            design.unsaved = {one: change for one, change in design.unsaved.items() if one != str(number)} | ({str(number): {"sizes": sizes, "bent": bent}} if sizes or bent else {})
            self._save(design)

    @writes
    def add(self, design: Design, drawn: Drawing, why: str, bent: dict[str, float] | None = None, saves: int = 0) -> Version:
        """``bent``: its joints as somebody left them. ``saves``: the version whose changes by hand it holds, so that they wait no longer."""

        with design.lock:
            number = max((one["number"] for one in design.versions), default=0) + 1
            made_at = now()
            size, parts = size_mm(drawn.triangles), named.kept(drawn.parts)
            folder = design.folder / str(number)
            about = {"format": FORMAT, "units": "mm", "up": "z", "parts": parts, **({"bent": bent} if bent else {}), "number": number, "made_at": made_at, "why": why, "sizes": drawn.sizes, "size_mm": size, "notes": list(drawn.notes), "schema": drawn.schema, "mark": self._mark(drawn.program)}
            write(folder / "part.py", drawn.program)
            write(folder / "part.stl", drawn.stl)
            write(folder / "version.json", as_json(about))
            design.versions.append({"number": number, "why": why, "made_at": made_at})
            design.shown = number
            design.unsaved.pop(str(saves), None)
            self._save(design)
            self._keep(design.id, number, list(drawn.triangles))
            return Version(number, drawn.program, drawn.schema, drawn.sizes, size, list(drawn.notes), made_at, why, True, folder, parts, bent or {})

    @writes
    def keep_step(self, design: Design, number: int, step: bytes) -> None:
        """Beside its STL, wherever the design is by now: drawing it took a while."""

        folder = design.folder / str(number)
        if folder.is_dir():
            write(folder / "part.step", step)

    def version(self, design: Design, number: Any) -> Version:
        if type(number) is not int or not any(one["number"] == number for one in design.versions):
            raise MakerError(404, "unknown_version", "This design has no such version.")
        folder = design.folder / str(number)
        about = _read(folder / "version.json")
        try:
            code = (folder / "part.py").read_text(encoding="utf-8")
            return Version(
                number, code, dict(about["schema"]), {str(name): float(value) for name, value in dict(about["sizes"]).items()}, [float(side) for side in about["size_mm"]],
                [str(note) for note in about.get("notes", [])], str(about.get("made_at", "")), str(about.get("why", "")),
                hmac.compare_digest(str(about.get("mark", "")), self._mark(code)), folder, named.again(about.get("parts")), _numbers(about.get("bent")),
            )  # fmt: skip
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise MakerError(404, "unknown_version", "This version's files are damaged.") from exc

    def show(self, design: Design, number: Any) -> Version:
        version = self.version(design, number)
        if design.shown != version.number:
            self._shows(design, version.number)
        return version

    @writes
    def _shows(self, design: Design, number: int) -> None:
        with design.lock:
            design.shown = number
            self._save(design)

    def triangles(self, design: Design, version: Version) -> list[Triangle]:
        slot = (design.id, version.number)
        with self._lock:
            if slot in self._meshes:
                self._meshes.move_to_end(slot)
                return self._meshes[slot]
        try:
            triangles = read_stl_bytes(version.stl)[1]
        except (OSError, ValueError) as exc:
            raise MakerError(404, "unknown_version", "This version's mesh is damaged.") from exc
        return self._keep(*slot, triangles)

    def _keep(self, design_id: str, number: int, triangles: list[Triangle]) -> list[Triangle]:
        with self._lock:
            self._meshes[design_id, number] = triangles
            while len(self._meshes) > MESHES_IN_MEMORY:
                self._meshes.popitem(last=False)
        return triangles

    def _mark(self, code: str) -> str:
        return hmac.new(self._key, code.encode("utf-8"), hashlib.sha256).hexdigest()

    # What was said

    def talk(self, design: Design) -> list[dict[str, Any]]:
        try:
            said = json.loads(words_in(design.folder / "talk.json"))
        except (OSError, ValueError):
            return []
        return [one for one in said if isinstance(one, dict)] if isinstance(said, list) else []

    @writes
    def say(self, design: Design, *said: dict[str, Any]) -> None:
        with design.lock:
            write(design.folder / "talk.json", as_json([*self.talk(design), *said]))

    @writes
    def goes_on(self, design: Design, ai: str, session: str | None) -> None:
        """Remember which conversation of this AI belongs to the design, or forget it."""

        with design.lock:
            if design.sessions.get(ai) != session:
                design.sessions = {name: kept for name, kept in design.sessions.items() if name != ai} | ({ai: session} if session else {})
                self._save(design)


def _numbers(said: Any) -> dict[str, float]:
    return {str(name): float(value) for name, value in said.items() if is_number(value)} if isinstance(said, dict) else {}


def _unsaved(said: Any, versions: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, float]]]:
    """Of the versions that there are. If it is damaged, the design is as it was saved."""

    numbers = {str(one["number"]) for one in versions}
    found = {number: {"sizes": _numbers(one.get("sizes")), "bent": _numbers(one.get("bent"))} for number, one in said.items() if number in numbers and isinstance(one, dict)} if isinstance(said, dict) else {}
    return {number: one for number, one in found.items() if one["sizes"] or one["bent"]}


def _new_id(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-") or "design"
    return f"{words}-{secrets.token_hex(3)}"


def _folders_in(folder: Path) -> list[Path]:
    try:
        return sorted(path for path in folder.iterdir() if not path.name.startswith(".") and not path.is_symlink() and path.is_dir())
    except OSError:
        return []


def _designs_in(folder: Path) -> list[Path]:
    return [path for path in _folders_in(folder) if (path / "design.json").is_file()]


def _one_line(name: str) -> str:
    """Without what nobody can see, like a sign that turns the direction of the letters."""

    return " ".join("".join(letter if letter.isprintable() else " " for letter in name).split())


def _alike(name: str) -> str:
    """The same for all that a Mac takes for one name: large and small letters, and an é in one piece or in two."""

    return unicodedata.normalize("NFC", name).casefold()


def tidy(title: Any) -> str:
    if not isinstance(title, str):
        raise MakerError(422, "bad_title", "A design needs a name.")
    title = _one_line(title)
    return (title if len(title) <= MAX_TITLE else title[: MAX_TITLE - 1].rstrip() + "…") or "New design"

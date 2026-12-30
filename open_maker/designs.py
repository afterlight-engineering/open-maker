"""Your designs: a folder of plain files that belong to you.

    Open Maker/
      cable-clip-3f9a1c/
        design.json          its title, its versions, which one is shown, the filament that was chosen for it, and what was
                             changed by hand and not saved yet
        colours.json         the parts that have a filament of their own. Beside design.json, because an Open Maker before 0.1.2
                             writes that one anew without them
        talk.json            what you and your AI said
        talk.mark            that it was said in this Open Maker, as each version has a mark for its program
        in-use.json          the scene that you asked your AI for (scene/says.py)
        1/part.py            the program that draws version 1
        1/part.stl           version 1 as a mesh
        1/version.json       its sizes, how its joints were left, how large all of it is, and what it says about itself
        1/part.step          its exact shape, once somebody saved it that way
        1/rounded.step       the matching surface for a rounded loft mesh
        1/moves-crank.json   how it moves with this size, once somebody has seen it in use (scene/plays.py)
        1/steps.json         how it is put together, once an AI has said it (steps/kept.py)
        files/               what you brought along (brought.py)

Designs may also lie in folders of the person's own, as deep as they like: ``Open Maker/Gifts/Diwali/cable-clip-3f9a1c``. Such a
folder is nothing but a folder. It can be made, renamed and filled in Finder as well as on the page. And beside this first one the
person may add others, wherever they are (``roots.py``).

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
import errno
import functools
import hashlib
import hmac
import io
import itertools
import json
import os
import re
import secrets
import shutil
import threading
import time
import tokenize
import unicodedata
from collections import OrderedDict
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .edits import Edit, data, kept
from .engine import Drawing
from .engine.box import MAX_STL_BYTES
from .engine.errors import MakerError
from .engine.geometry import is_number, size_mm
from .engine.program import BOUND_KEYS, MAX_SOURCE_CHARS, ROUNDED_LOFT
from .engine.stl import Triangle, read_stl_bytes
from .filaments.filament import Filament, sound
from .parts import named
from .paths import next_one
from .roots import FIRST, Root, Walk, folders_in, is_design, walk, within
from .system import FILES, lock, patiently, put, take_away, words_in
from .words import understood

_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_KEY = re.compile(r"[0-9a-f]{12}\Z")
CONVERSATION = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")  # how Claude Code numbers them. To be used with fullmatch
_NOT_IN_A_NAME = re.compile(r'[/\\:*?"<>|\x00-\x1f]')  # on a Mac, on Windows, or on a drive that both read
FORMAT = 1
DESIGN_FORMAT = 2  # only design.json, and only for a history the first reader cannot safely edit
MAX_TITLE = 80
MAX_FOLDER = 60
MESHES_IN_MEMORY = 4
CACHED_TRIANGLES = 300_000  # across all saved versions. Larger meshes can always be read back from disk.


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def write(path: Path, content: bytes | str) -> None:
    """All of it or nothing, so a full disk or a power cut never leaves half a file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        put(path, content if isinstance(content, bytes) else content.encode("utf-8"))
    except OSError as exc:
        raise MakerError(507, "not_saved", f"Open Maker could not save into {path.parent}. Is the disk full?") from exc


def as_json(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


class Leads(OSError):
    """A link in the folder of a design."""


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()  # Windows has both


def inside(folder: Path, *way: str) -> Path:
    """Something in a design's folder, and never through a link. The folder may be from anybody, a link in it could lead to a secret, and what is read here goes to an AI."""

    for name in way:
        folder = folder / name
        if is_link(folder) or folder.name != name:
            raise Leads(errno.ELOOP, "a link in the folder of a design", str(folder))
    return folder


def _it_leads() -> MakerError:
    return MakerError(409, "a_link", "This version can't be read, because there is a link in its folder that leads somewhere else. Open Maker doesn't follow it. The other versions of this design still open.")


def _read(folder: Path, *way: str) -> dict[str, Any]:
    try:
        value = understood(words_in(inside(folder, *way)))
    except Leads as exc:
        raise _it_leads() from exc
    except (OSError, ValueError) as exc:
        raise MakerError(404, "unknown_design", "This design is not here, or its files are damaged.") from exc
    if not isinstance(value, dict):
        raise MakerError(404, "unknown_design", "This design's files are damaged.")
    return value


def _new_features(code: str, schema: dict[str, Any], pieces: int) -> bool:
    # The first reader drops every part name when a design exceeds its old limit.
    if pieces > 12 or code.startswith(ROUNDED_LOFT):
        return True
    if any(not isinstance(spec, dict) or "kind" in spec or not BOUND_KEYS.isdisjoint(spec) for spec in schema.values()):
        return True
    if "maker_" not in code:
        return False
    try:
        tokens = tokenize.generate_tokens(io.StringIO(code).readline)
        return any(t.type == tokenize.NAME and t.string in {"maker_coil", "maker_vessel", "maker_copies"} for t in tokens)
    except (SyntaxError, tokenize.TokenError):
        return True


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
    edits: tuple[Edit, ...] = ()  # what was changed by hand, after the program and its sizes: how large all of it is (edits)
    damaged_parts: bool = False  # still viewable as a whole, but unsafe to slice as one part

    @property
    def posed(self) -> list[dict[str, Any]]:
        """Its parts as they stand."""

        return named.posed(self.parts, self.bent)

    @property
    def stl(self) -> bytes:
        try:
            file = inside(self.folder, "part.stl")
            if file.stat().st_size > MAX_STL_BYTES:  # nothing that was drawn here is as large, so it is from elsewhere. It would fill the memory
                raise MakerError(422, "too_large", "This version's mesh is larger than Open Maker takes.")
            return file.read_bytes()
        except Leads as exc:
            raise _it_leads() from exc
        except OSError as exc:
            raise MakerError(404, "unknown_version", "This version's mesh is damaged.") from exc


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
    dressed: dict[str, Filament] = field(default_factory=dict)  # the parts that have one of their own, by name. ``by_hand``: the person chose it
    unsaved: dict[str, dict[str, Any]] = field(default_factory=dict)  # for the number of a version: its "sizes" and joints ("bent") that were changed by hand since, and its "edits" when those were
    web: bool = False  # an AI has looked something up for it. So its program and what the AI said may hold words from a website
    may_search: tuple[bytes, bool] | None = field(default=None, compare=False)  # the notes the AI got (as a digest) and the person's answer, only for this run
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    seen: tuple[str, ...] = field(default=(), repr=False, compare=False)  # its files as this Open Maker read or wrote them last

    locked: tuple[str, ...] = ()  # the names whose shown values the AI must preserve
    reader: int | None = FORMAT  # None until we have checked a history saved before this distinction

    def pinned(self, version: Version) -> dict[str, float]:
        """AI changes can only start from the locked values the person sees."""
        pins = {k: version.sizes[k] for k in self.locked if k in version.sizes}
        draft = self.unsaved.get(str(version.number), {}).get("sizes", {})
        if any(draft.get(key, value) != value for key, value in pins.items()):
            raise MakerError(409, "locked_draft", "A locked slider has unsaved changes. Save those changes before editing with AI.")
        return pins

    def same_as(self, other: Design) -> bool:
        """The same design and as far, and not a copy that somebody has worked on."""

        return all(getattr(self, what) == getattr(other, what) for what in ("made_at", "versions", "title", "named", "archived", "filament", "dressed", "locked"))

    def describe(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "made_at": self.made_at, "shown": self.shown, "versions": self.versions, "archived": self.archived, **({"filament": self.filament} if self.filament else {}), **({"dressed": self.dressed} if self.dressed else {}), **({"unsaved": self.unsaved} if self.unsaved else {}), **({"locked": list(self.locked)} if self.locked else {})}


def writes(method: Callable[..., Any]) -> Callable[..., Any]:
    """For everything that changes a file: not while the designs are being moved, and not into a folder that is gone."""

    @functools.wraps(method)
    def does(self: Designs, *given: Any, **more: Any) -> Any:
        self.has_to_be_there(self.root_of(given[0].folder) if given and isinstance(given[0], Design) else None)
        while not self._gate.acquire(timeout=0.1):
            self._stands_still()
        try:
            self._stands_still()
            with self._alone():
                if given and isinstance(given[0], Design):
                    self._find_again(given[0])
                    self._catch_up(given[0])
                return method(self, *given, **more)
        finally:
            self._gate.release()

    return does


class Designs:
    MARK = ".open-maker.json"
    KNOWS = "For my AI.txt"  # what the person wants every AI to know, in their own words
    FILAMENTS = "my-filaments.json"  # the ones they have at home
    SCENE = "in-use.json"  # beside design.json: the scene that was asked for
    BESIDE = (KNOWS, FILAMENTS)  # these files are theirs as well, and go along when the designs move
    MAX_KNOWS = 4000
    DELETED = ".deleted"

    def __init__(self, folder: Path, key: bytes, known: str | None = None) -> None:
        self.folder = folder
        self.known = known  # what the mark in this folder said the last time. None: nothing was ever kept there
        self.more: list[Root] = []  # the folders that the person added beside this one
        self.moving = False  # they are being moved, and nothing may be written meanwhile
        self.began: Callable[[], None] = lambda: None  # told when the first design is saved here
        self.changed: Callable[[], None] = lambda: None  # told when one of the others changed its place
        self.carry: Callable[[Path, Path, Path], bool] = _nowhere  # takes one to another disk (folder.py), and says whether the old one may go
        self.slice_files: Callable[[str, Path], tuple[Path, ...]] = lambda design, folder: ()
        self._walks: dict[str, Walk] = {}
        self._key = key
        self._open: dict[str, Design] = {}
        self._lock = threading.Lock()
        self._gate = threading.RLock()  # held for each change, and for the whole of a move
        self.one_at_a_time: Path | None = None  # a file that whoever changes a design holds: an app and the Terminal may both have an Open Maker running
        self._holds = 0  # how often this one holds it, under the gate
        self._meshes: OrderedDict[tuple[str, int], tuple[bytes, list[Triangle]]] = OrderedDict()
        self._sizes: dict[tuple[str, int, str], list[float] | None] = {}  # how large each one is in all, for the list

    # The folders

    @property
    def roots(self) -> list[Root]:
        return [Root(FIRST, self.folder, self.known), *self.more]

    def root_of(self, path: Path) -> Root | None:
        """The one that it lies in. One may lie in another."""

        return max((root for root in self.roots if path.is_relative_to(root.folder)), key=lambda root: len(root.folder.parts), default=None)

    def places(self) -> list[Path]:
        """The folder of each design in the first one, whether it can be read or not. All of them, however long that takes."""

        return list(walk(self.folder, {root.folder for root in self.more}))

    def count(self) -> int:
        """In the first one, as far as it is read."""

        return sum(self.root_of(path) == self.roots[0] for path in self._paths())

    def _paths(self, whole: bool = False) -> list[Path]:
        """Of all designs. When a large folder is still being read, those that are known."""

        roots = self.roots
        return [path for root in roots if not self.gone(root) for path in self._walks.setdefault(root.id, Walk()).now(root.folder, {one.folder for one in roots if one.id != root.id}, whole)]

    @property
    def reading(self) -> bool:
        return any(one.reading for one in self._walks.values())

    def anew(self, root: Root) -> None:
        """It is somewhere else now, so nothing is known of it any more."""

        self._walks.pop(root.id, None)

    def _tell(self, gone: Path | None, new: Path | None) -> None:
        """What was just moved, made or put away here is known at once, also in a folder that takes long to read."""

        for root in self.roots:
            found = self._walks.get(root.id)
            if found:
                mine = new if new and self.root_of(new) == root else None
                found.change(lambda paths, mine=mine: [*(path for path in paths if path not in (gone, mine)), *([mine] if mine else [])])  # type: ignore[misc]

    def _named(self, whole: bool = False) -> dict[str, Path]:
        """The name that each design has in an address. It keeps the one it had. Two folders may hold one of the same name, when somebody copied it."""

        paths = self._paths(whole)
        with self._lock:
            mine = {design.folder: name for name, design in self._open.items()}
        named = {mine[path]: path for path in paths if path in mine}
        for path in paths:
            if path not in mine and _ID.match(path.name):
                named.setdefault(self._name_for(path, named), path)
        return named

    def _name_for(self, path: Path, named: dict[str, Path]) -> str:
        with self._lock:
            other = self._open.get(path.name)
        taken = path.name in named or (other is not None and other.folder != path and is_design(other.folder))
        return f"{path.name}-in-{hashlib.sha256(str(path.parent).encode('utf-8')).hexdigest()[:6]}" if taken else path.name

    def _where(self, path: Path) -> dict[str, str]:
        root = self.root_of(path) or self.roots[0]
        return {"root": root.id, "path": within(path.parent, root.folder)}

    def _find_again(self, design: Design) -> None:
        """Somebody may have moved its folder in Finder while it was open here. And nobody may write down an old list of its versions."""

        with self._lock:
            known = self._open.setdefault(design.id, design)
            if known is not design:
                if not known.same_as(design):
                    raise MakerError(409, "changed_meanwhile", f"“{design.title}” was changed somewhere else meanwhile. Open it again.")
                self._open[design.id] = design
        if not is_design(design.folder) or self.root_of(design.folder) is None:
            found = self._named(whole=True).get(design.id)
            if found is None or not self._load(design.id, found).same_as(design):
                raise self._missing(design.id) or MakerError(404, "unknown_design", f"“{design.title}” is not in the folder of your designs any more.")
            design.folder = found

    @contextlib.contextmanager
    def _alone(self) -> Iterator[None]:
        """No other Open Maker writes meanwhile. A change takes a moment, so nobody waits long."""

        if self.one_at_a_time is None or self._holds:
            yield
            return
        with self.one_at_a_time.open("ab") as file:
            until = time.monotonic() + 20
            while not lock(file.fileno(), alone=True):
                if time.monotonic() > until:
                    raise MakerError(409, "busy", "Another Open Maker is writing into your designs right now. Close it, or try again in a moment.")
                time.sleep(0.02)
            self._holds += 1
            try:
                yield
            finally:
                self._holds -= 1

    def _catch_up(self, design: Design) -> None:
        """What another Open Maker has saved in this design since it was read here. Without this its versions would be written over."""

        if not design.lock.acquire(blocking=False):
            return  # somebody here is at it, and has caught up
        try:
            there = _as_it_lies(design.folder)
            if there == design.seen or not there[0]:
                return
            now_ = self._load(design.id, design.folder)
            for what in ("title", "shown", "versions", "sessions", "named", "archived", "filament", "painted", "dressed", "unsaved", "web", "locked", "reader", "seen"):
                setattr(design, what, getattr(now_, what))
        except MakerError as error:
            if error.code == "newer_design":
                raise
            # Damaged there, and whole here: then what is here is written.
        finally:
            design.lock.release()

    def gone(self, root: Root | None = None) -> bool:
        """It was here, and now it isn't: its drive is not plugged in, or it was deleted or renamed."""

        root = root or self.roots[0]
        if root.known is None:
            return False
        try:
            if not root.folder.is_dir():
                return True
            says = self.mark_says(root.folder)  # without a mark, somebody may have copied the designs back without the hidden file
            return says != root.known and (says is not None or next(walk(root.folder, most=2000), None) is None)
        except OSError:
            return True

    def has_to_be_there(self, root: Root | None = None) -> None:
        root = root or self.roots[0]
        if self.gone(root):
            what = "The folder of your designs" if root.id == FIRST else f"“{root.folder.name}”"
            raise MakerError(503, "folder_gone", f"{what} is not there: {root.folder}. Is its drive plugged in?{' You can choose another folder in the settings.' if root.id == FIRST else ''}")

    def mark(self, folder: Path | None = None) -> str:
        """Says which folder this is, for the next start."""

        folder = folder or self.folder
        found = self.mark_says(folder)
        if not found:
            found = secrets.token_hex(8)
            write(folder / self.MARK, as_json({"format": FORMAT, "id": found}))
        return found

    def mark_says(self, folder: Path) -> str | None:
        try:
            said = understood(words_in(folder / self.MARK))["id"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return said if isinstance(said, str) and said else None

    def use(self, folder: Path, known: str | None) -> None:
        """From now on they are here. What is open and came along stays open: whoever works on it goes on in the new place."""

        with self._lock:
            before, self.folder, self.known = self.folder, folder, known
            if folder == before:
                return
            self._walks.clear()
            others = [root for root in self.more if root.folder != folder]  # one of them may be the first one now
            if len(others) != len(self.more):
                self.more[:] = others
                self.changed()
            for name, design in list(self._open.items()):
                if not design.folder.is_relative_to(before) or any(design.folder.is_relative_to(root.folder) for root in others if root.folder.is_relative_to(before)):
                    continue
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
        return self._listed(self._named())

    def _listed(self, named: dict[str, Path]) -> list[dict[str, Any]]:
        found = []
        for name, path in named.items():
            try:
                design = self._read(name, path)
                last = design.versions[-1]["made_at"] if design.versions else design.made_at
            except Exception:  # noqa: BLE001, S112 - its files may be from anybody, and one damaged design must not hide all the others
                continue
            found.append({"id": design.id, "title": design.title, "versions": len(design.versions), "shown": design.shown, "changed_at": last, **self._where(path), "archived": design.archived, "size_mm": self._size_of(design), **({"colour": design.filament["hexes"][0]} if design.filament else {}), **({"dressed": {part: one["hexes"][0] for part, one in design.dressed.items()}} if design.dressed else {})})
        return sorted(found, key=lambda one: one["changed_at"], reverse=True)

    def untouched(self, program: str) -> Design | None:
        """One that is still exactly this program, and nobody has said anything about it."""

        for one in self.all():
            design = self.open(one["id"])
            if not design.archived and len(design.versions) == 1 and not design.unsaved and not self.talk(design) and self.version(design, 1).code == program:
                return design
        return None

    @writes
    def new(self, title: str, root: Any = FIRST, path: Any = "") -> Design:
        title, folder = tidy(title), self._inside(root, path)
        design_id = _new_id(title)
        design = Design(design_id, folder / design_id, title, now())
        with self._lock:
            self._open[design_id] = design
        self._save(design, alone=True)
        self._tell(None, design.folder)
        self.began()
        return design

    def open(self, design_id: Any) -> Design:
        if not isinstance(design_id, str) or len(design_id) > 80 or not _ID.match(design_id):
            raise MakerError(404, "unknown_design", "There is no design with this name.")
        with self._lock:
            known = self._open.get(design_id)
        if known and is_design(known.folder) and (root := self.root_of(known.folder)) and not self.gone(root):
            self._catch_up(known)
            return known  # the same one as before, also when somebody has put a copy of it somewhere else
        self.has_to_be_there()
        folder = self._named().get(design_id) or self._named(whole=True).get(design_id)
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
        seen = _as_it_lies(folder)
        kept = _read(folder, "design.json")
        if type(kept.get("format")) is not int or kept["format"] > DESIGN_FORMAT:
            raise MakerError(409, "newer_design", "This design was saved by a newer Open Maker. Update this one to open it.")
        try:
            versions = [
                {"number": int(one["number"]), "why": str(one.get("why", "")), "made_at": str(one.get("made_at", ""))}
                for one in kept.get("versions", [])
            ]
            # Only a number: this file may be from anybody, and what stands here goes to a program.
            sessions = {str(ai): session for ai, session in dict(kept.get("sessions", {})).items() if isinstance(session, str) and CONVERSATION.fullmatch(session)}
            pins = kept.get("locked")
            locked = tuple(dict.fromkeys(k for k in pins if isinstance(k, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", k))) if isinstance(pins, list) else ()
            return Design(design_id, folder, tidy(str(kept.get("title", design_id))), str(kept.get("made_at", "")), int(kept.get("shown", 0)), versions, sessions, kept.get("named") is True, kept.get("archived") is True, sound(kept.get("filament")), kept.get("painted") is True, _dressed(folder), _unsaved(kept.get("unsaved"), versions), kept.get("web") is True, seen=seen, locked=locked, reader=DESIGN_FORMAT if kept["format"] == DESIGN_FORMAT else None)
        except (KeyError, TypeError, ValueError) as exc:
            raise MakerError(404, "unknown_design", "This design's files are damaged.") from exc

    @writes
    def size_lock(self, design: Design, number: Any, name: Any, locked: Any) -> None:
        """Protect the value on the shown version. A manual edit or a change of version sets a new value."""
        with design.lock:
            if type(number) is not int or number != design.shown or not number:
                raise MakerError(409, "changed_version", "The shown version has changed. Open it again.")
            version = self.version(design, number)
            if not version.ours or not isinstance(name, str) or name not in version.sizes or type(locked) is not bool:
                raise MakerError(422, "bad_lock", "Choose an editable slider on this version and say whether to lock it.")
            previous = design.locked
            design.locked = tuple(sorted(set(previous) | {name} if locked else set(previous) - {name}))
            try:
                self._save(design)
            except (MakerError, OSError):
                design.locked = previous
                raise

    @writes
    def rename(self, design: Design, title: Any, by_hand: bool = False) -> None:
        """A name follows what the design has become, until the person gives it one. Theirs stays."""

        with design.lock:
            if design.named and not by_hand:
                return
            design.title, design.named = tidy(title), by_hand
            self._save(design)

    @writes
    def paint(self, design: Design, filament: Filament, by_hand: bool = False, all_of_it: bool = False) -> None:
        """Like the name: its colour follows what the design has become, until the person chooses one. ``all_of_it``: also the parts that had their own."""

        with design.lock:
            if design.painted and not by_hand:
                return
            design.filament, design.painted = filament, by_hand
            self._save(design)
            if all_of_it and design.dressed:
                self._dress(design, {})

    @writes
    def dress(self, design: Design, parts: dict[str, Filament]) -> None:
        """The same for some of its parts, by their names."""

        with design.lock:
            self._dress(design, design.dressed | {part: one for part, one in parts.items() if one.get("by_hand") or not design.dressed.get(part, {}).get("by_hand")})

    def _dress(self, design: Design, dressed: dict[str, Filament]) -> None:
        design.dressed = dressed
        write(design.folder / "colours.json", as_json({"format": FORMAT, "parts": dressed}))
        design.seen = _as_it_lies(design.folder)

    @writes
    def brings(self, design: Design) -> None:
        """A file, a folder, or an agent with tools of its own comes into it. Kept before anything else happens, and for good: an AI
        remembers what it has read, also when that is gone."""

        with design.lock:
            design.may_search = None  # a yes was for what was in it then
            self._save(design, alone=False)

    @writes
    def meets_the_web(self, design: Design) -> None:
        """An AI is about to look something up for it. Kept before that, and for good, so that it holds after a crash, too."""

        with design.lock:
            if not design.web:
                design.web = True
                self._save(design)

    def alone(self, design: Design) -> bool:
        """Nothing has come into it but what was said and drawn here (ai/looking_up.py). In doubt it isn't: only our mark says so, because
        the folder of somebody else can say anything. The mark is made with the talk, so a talk that was changed from outside has none.
        Read each time, because a second Open Maker may have this design open, too."""

        try:
            said = _read(design.folder, "design.json").get("alone")
        except MakerError:
            return False
        return isinstance(said, str) and said.isascii() and hmac.compare_digest(said, self._mark_of_alone(design))

    def _mark_of_alone(self, design: Design) -> str:
        said = b""
        with contextlib.suppress(OSError):
            said = inside(design.folder, "talk.json").read_bytes()
        return self._mark(f"alone {design.id} {hashlib.sha256(said).hexdigest()}")

    @staticmethod
    def needs_new_reader(design: Design) -> bool:
        """A previous build could save the new features under the first format. Check each version without running it."""
        if design.locked or design.reader == DESIGN_FORMAT:
            return True
        if design.reader == FORMAT:
            return False
        try:
            for version in design.versions:
                number = str(version["number"])
                if not all(inside(design.folder, number, name).is_file() for name in ("version.json", "part.py", "part.stl")):
                    return True
                about = _read(design.folder, number, "version.json")
                schema, parts = about.get("schema"), about.get("parts", [])
                if about.get("format", FORMAT) != FORMAT or not isinstance(schema, dict) or not isinstance(parts, list):
                    return True
                with inside(design.folder, number, "part.py").open(encoding="utf-8") as source:
                    code = source.read(MAX_SOURCE_CHARS + 1)
                if not code.strip() or len(code) > MAX_SOURCE_CHARS or _new_features(code, schema, len(parts)):
                    return True
        except (OSError, ValueError):
            return True
        return False

    def _save(self, design: Design, alone: bool | None = None) -> None:
        kept = {what: value for what, value in design.describe().items() if what != "dressed"}
        if self.alone(design) if alone is None else alone:
            kept["alone"] = self._mark_of_alone(design)
        reader = DESIGN_FORMAT if self.needs_new_reader(design) else FORMAT
        write(design.folder / "design.json", as_json({"format": reader, **kept, "named": design.named, "painted": design.painted, "sessions": design.sessions, **({"web": True} if design.web else {})}))
        design.reader = reader
        design.seen = _as_it_lies(design.folder)

    def _size_of(self, design: Design) -> list[float] | None:
        last = next((one["made_at"] for one in design.versions if one["number"] == design.shown), None)
        if last is None:
            return None
        key = (design.id, design.shown, last)
        if key not in self._sizes:
            try:
                size = _read(design.folder, str(design.shown), "version.json").get("size_mm")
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
            twin = Design(_new_id(title), design.folder, title, now(), design.shown, [dict(one) for one in design.versions], named=design.named, filament=design.filament, painted=design.painted, dressed=design.dressed, web=design.web, locked=design.locked, reader=design.reader)
            place, beside = design.folder.parent / twin.id, design.folder.parent / f".{twin.id}"
            try:
                beside.mkdir()
                for one in twin.versions:
                    source = inside(design.folder, str(one["number"]))
                    generated = self.slice_files(design.id, source)
                    skip = functools.partial(_skip, generated[0] if generated else None)
                    shutil.copytree(source, beside / source.name, ignore=skip)
                twin.folder = beside
                self._save(twin, alone=self.alone(design))
                if twin.dressed:
                    self._dress(twin, twin.dressed)
                patiently(lambda: os.rename(beside, place))
            except (OSError, MakerError) as exc:
                shutil.rmtree(beside, ignore_errors=True)
                raise MakerError(507, "not_copied", f"“{design.title}” could not be duplicated. Is the disk full?") from exc
        twin.folder = place
        with self._lock:
            self._open[twin.id] = twin
        self._tell(None, place)
        return twin

    @writes
    def delete(self, design: Design) -> str:
        """Into a hidden folder beside the others, from which it can be brought back. Nothing empties that by itself."""

        was = design.folder
        with design.lock:
            key = self._lay_away(design, was)
        self._forget(design.id)
        self._tell(was, None)
        return key

    def _lay_away(self, design: Design, was: Path) -> str:
        key = secrets.token_hex(6)
        root, path = self.root_of(was) or self.roots[0], self._where(was)["path"]
        box = root.folder / self.DELETED / key
        try:
            # `group` is for an older Open Maker, which knows only folders at the top.
            write(box / "deleted.json", as_json({"format": FORMAT, "design": design.id, "title": design.title, "path": path, "group": path if path and "/" not in path else None, "at": now()}))
            patiently(lambda: os.rename(was, box / was.name))
        except (OSError, MakerError) as exc:
            if not (box / was.name).exists():
                shutil.rmtree(box, ignore_errors=True)
            raise MakerError(507, "not_deleted", f"“{design.title}” could not be deleted. It is still where it was.") from exc
        return key

    def deleted(self) -> list[dict[str, Any]]:
        """Last deleted first."""

        found = []
        for box in self._all_boxes():
            try:
                about = _read(box / "deleted.json")
                took = sum(path.lstat().st_size for path in box.rglob("*") if path.is_file())
            except (MakerError, OSError):
                continue
            found.append({"key": box.name, "design": str(about.get("design", "")), "title": tidy(str(about.get("title", ""))), "at": str(about.get("at", "")), "from": " / ".join([box.parent.parent.name, *filter(None, _was_in(about).split("/"))]), "bytes": took})
        return sorted(found, key=lambda one: one["at"], reverse=True)

    def boxes(self, root: Root | None = None) -> list[Path]:
        """Where the deleted ones lie, each with a note on where it was. Each root keeps its own."""

        inside = (root.folder if root else self.folder) / self.DELETED
        return [] if inside.is_symlink() else [box for box in folders_in(inside) if _KEY.match(box.name) and len(_designs_in(box)) == 1]

    def deleted_ones(self) -> int:
        return len(self._all_boxes())

    def _all_boxes(self) -> list[Path]:
        return [box for root in self.roots if not self.gone(root) for box in self.boxes(root)]

    @writes
    def bring_back(self, key: Any) -> str:
        """To where it was. If its folder is gone it comes to the others, and if its place is taken it gets one beside that."""

        box = self._box(key)
        (inside,), root = _designs_in(box), self.root_of(box) or self.roots[0]
        try:
            parent = self._inside(root.id, _was_in(_read(box / "deleted.json")))
        except MakerError:
            parent = root.folder
        name = inside.name
        while (parent / name).exists() or (parent / name).is_symlink():
            name = f"{inside.name[:70]}-{secrets.token_hex(2)}"
        self._does(lambda: os.rename(inside, parent / name))
        take_away(box, or_leave_it=True)
        self._tell(None, parent / name)
        back = self._id_of(parent / name)
        self._forget(back)
        return back

    @writes
    def remove(self, key: Any) -> None:
        """For good. Only when the person has said so twice."""

        box = self._box(key)
        caches = []
        with contextlib.suppress(OSError, ValueError):
            design = _read(box, "deleted.json").get("design")
            (project,) = _designs_in(box)
            if isinstance(design, str) and _ID.fullmatch(design):
                owned = [files[1:] for folder in folders_in(project)
                         if folder.name.isdecimal() and (files := self.slice_files(design, folder))]
                if owned and design not in self._named(whole=True):
                    caches = owned
        self._does(lambda: take_away(box))
        for cache in caches:
            for path in cache:
                with contextlib.suppress(OSError):
                    path.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                cache[-1].parent.rmdir()

    def _box(self, key: Any) -> Path:
        found = next((box for box in self._all_boxes() if box.name == key), None)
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
        return MakerError(410, "deleted", f"“{title}” is deleted. You can bring it back in My projects, under Deleted.") if title else None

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

    # The folders inside the roots

    def look(self, root: Any, path: Any) -> dict[str, Any]:
        """What lies in one folder, read at this moment: the folders in it, and the designs."""

        folder, top, alone = self._inside(root, path), self._root(root).folder, {one.folder for one in self.roots}
        inside = [one for one in folders_in(folder) if one not in alone]  # those stand in the list by themselves
        with self._lock:
            mine = {design.folder: name for name, design in self._open.items()}
        named: dict[str, Path] = {}
        for one in inside:
            if is_design(one) and _ID.match(one.name):
                named[mine.get(one) or self._name_for(one, named)] = one
        return {
            "folders": [{"name": one.name, "path": within(one, top), "more": any(not is_design(deeper) and deeper not in alone for deeper in folders_in(one))} for one in sorted(inside, key=_as_people_sort) if not is_design(one)],
            "designs": self._listed(named),
        }

    def folder_of(self, root: Any, path: Any) -> Path:
        return self._inside(root, path)

    @writes
    def new_folder(self, root: Any, path: Any, name: Any) -> str:
        parent = self._inside(root, path)
        name = self._folder_name(name, parent)
        parent.mkdir(parents=True, exist_ok=True)
        self._does(lambda: (parent / name).mkdir())
        self.began()
        return within(parent / name, self._root(root).folder)

    @writes
    def rename_folder(self, root: Any, path: Any, name: Any) -> str:
        old = self._one_inside(root, path)
        name = self._folder_name(name, old.parent, but=old.name)
        new = old.parent / name
        self._does(lambda: os.rename(old, new))

        def moved(one: Path) -> Path:
            return new / one.relative_to(old) if one.is_relative_to(old) else one

        with self._lock:
            for design in self._open.values():
                design.folder = moved(design.folder)
        for found in self._walks.values():
            found.change(lambda paths: [moved(one) for one in paths])
        return within(new, self._root(root).folder)

    @writes
    def remove_folder(self, root: Any, path: Any) -> None:
        """Only an empty one. What is in it belongs to the person."""

        folder = self._one_inside(root, path)
        if any(one.name != ".DS_Store" for one in folder.iterdir()):
            raise MakerError(409, "not_empty", f"There is still something in “{folder.name}”. Move it out first.")
        (folder / ".DS_Store").unlink(missing_ok=True)
        self._does(folder.rmdir)

    @writes
    def put(self, design: Design, root: Any, path: Any = "") -> None:
        """Into this folder. On the same disk it only changes its place. To another one it is copied, and the old one goes when the copy is proven."""

        old, to = design.folder, self._inside(root, path) / design.folder.name
        with design.lock:
            if to == old:
                return
            self._is_free(design, to)
            to.parent.mkdir(parents=True, exist_ok=True)
            if _disk(to.parent) == _disk(old):
                self._does(lambda: os.rename(old, to))
                may_go = False
            else:
                may_go = self.carry(old, to, self._root(root).folder)
            design.folder = to
            if may_go and is_design(old):  # there is no Trash that takes it
                with contextlib.suppress(MakerError):
                    self._lay_away(design, old)
        self._tell(None if is_design(old) else old, to)

    def may_put(self, designs: list[Design], root: Any, path: Any = "") -> None:
        """Whether there is a place for each of them, before the first one is moved."""

        folder, taken = self._inside(root, path), set[Path]()
        for design in designs:
            to = folder / design.folder.name
            if to != design.folder:
                self._is_free(design, to, taken)
            taken.add(to)

    @staticmethod
    def _is_free(design: Design, to: Path, taken: Collection[Path] = ()) -> None:
        if to in taken or to.exists() or to.is_symlink():
            raise MakerError(409, "name_taken", f"“{design.title}” can't be moved: there is already a folder called “{to.name}” in “{to.parent.name}”.")

    def _root(self, id_: Any) -> Root:
        found = next((root for root in self.roots if root.id == id_), None)
        if found is None:
            raise MakerError(404, "unknown_folder", "This folder is not in the list any more.")
        return found

    def _inside(self, root: Any, path: Any) -> Path:
        """The folder that is meant. Nothing hidden, no link, and nothing in a design."""

        found = self._root(root)
        self.has_to_be_there(found)
        folder = found.folder
        for name in path.split("/") if isinstance(path, str) and path else [] if path == "" else [""]:
            step = next_one(folder, name)
            if step is None or step.is_symlink() or not step.is_dir() or is_design(step):
                raise MakerError(404, "unknown_folder", "This folder is not there any more.")
            folder = step
        return folder

    def _one_inside(self, root: Any, path: Any) -> Path:
        """One that may be renamed or removed: not a root itself, and none that holds one."""

        folder = self._inside(root, path)
        holds = next((one.folder for one in self.roots if one.folder.is_relative_to(folder)), None)
        if holds:
            raise MakerError(409, "holds_another", f"“{holds.name}” stands in the list by itself, so this can only be done in {FILES}." if holds != folder else f"“{folder.name}” stands in the list by itself. Rename it in {FILES}, and add it again.")
        return folder

    def _folder_name(self, name: Any, parent: Path, but: str | None = None) -> str:
        name = _one_line(name) if isinstance(name, str) else ""
        if not name or len(name) > MAX_FOLDER or name.startswith(".") or name.endswith(".") or _NOT_IN_A_NAME.search(name):
            raise MakerError(422, "bad_name", f"Give the folder a name of 1 to {MAX_FOLDER} letters, without a dot at its beginning or end and without / \\ : * ? \" < > |.")
        there = next((path.name for path in parent.iterdir() if _alike(path.name) == _alike(name)), None) if parent.is_dir() else None
        if parent == self.folder:
            there = next((file for file in self.BESIDE if _alike(file) == _alike(name)), there)  # a file of that name may come later
        if there and there != but:
            raise MakerError(409, "name_taken", f"There is already something called “{there}”.")
        return name

    def _id_of(self, path: Path) -> str:
        with self._lock:
            mine = next((name for name, design in self._open.items() if design.folder == path), None)
        return mine or self._name_for(path, {})

    @staticmethod
    def _does(change: Callable[[], Any]) -> None:
        try:
            patiently(change)
        except OSError as exc:
            raise MakerError(507, "not_changed", f"This could not be changed in your folder: {exc.strerror or exc}.") from exc

    # Its versions

    @writes
    def change(self, design: Design, number: int, sizes: dict[str, float], bent: dict[str, float], edits: list[Edit] | None = None) -> None:
        """What somebody changed by hand and hasn't saved. It waits here until they do, or until nothing differs any more."""

        with design.lock:
            design.unsaved = {one: change for one, change in design.unsaved.items() if one != str(number)} | ({str(number): {"sizes": sizes, "bent": bent, **({"edits": data(edits)} if edits is not None else {})}} if sizes or bent or edits is not None else {})
            self._save(design)

    @writes
    def add(self, design: Design, drawn: Drawing, why: str, bent: dict[str, float] | None = None, saves: int = 0, *, ai_before: Version | None = None, intent: dict[str, Any] | None = None) -> Version:
        """``bent``: its joints as somebody left them. ``saves``: the version whose changes by hand it holds, so that they wait no longer."""

        with design.lock:
            # Recheck after catching up with other windows, before creating any files.
            if ai_before is not None and design.locked:
                if design.shown != ai_before.number:
                    raise MakerError(409, "changed_version", "The shown version changed. Read the design again.")
                for key, value in design.pinned(ai_before).items():
                    if drawn.sizes.get(key) != value or drawn.schema.get(key, {}).get("kind") != ai_before.schema[key].get("kind"):
                        raise MakerError(422, "locked_size", f"Keep the locked slider {key} at {value:g} with the same kind.")
            last = max((one["number"] for one in design.versions), default=0)
            number = next(one for one in itertools.count(last + 1) if not os.path.lexists(design.folder / str(one)))  # never into one that is there
            made_at = now()
            size, parts = size_mm(drawn.triangles), named.kept(drawn.parts)
            folder = design.folder / str(number)
            about = {"format": FORMAT, "units": "mm", "up": "z", "parts": parts, **({"bent": bent} if bent else {}), **({"edits": data(drawn.edits)} if drawn.edits else {}), "number": number, "made_at": made_at, "why": why, "sizes": drawn.sizes, "size_mm": size, "notes": list(drawn.notes), "schema": drawn.schema, "mark": self._mark(drawn.program)}
            if intent is not None:
                about["intent"] = {**intent, "revision": number}
                about["review_mark"] = self._review_mark(about, drawn.stl)
            write(folder / "part.py", drawn.program)
            write(folder / "part.stl", drawn.stl)
            write(folder / "version.json", as_json(about))
            if _new_features(drawn.program, drawn.schema, len(parts)):
                design.reader = DESIGN_FORMAT
            design.versions.append({"number": number, "why": why, "made_at": made_at})
            design.shown = number
            design.unsaved.pop(str(saves), None)
            try:
                self._save(design)
            except (MakerError, OSError):
                if intent is not None and ai_before is not None:
                    design.versions.pop()
                    design.shown = ai_before.number
                raise
            self._keep(design.id, number, hashlib.sha256(drawn.stl).digest(), list(drawn.triangles))
            return Version(number, drawn.program, drawn.schema, drawn.sizes, size, list(drawn.notes), made_at, why, True, folder, parts, bent or {}, drawn.edits)

    @writes
    def keep_with(self, design: Design, number: int, name: str, content: bytes | str) -> None:
        """Beside this version's STL, wherever the design is by now: drawing it took a while."""

        folder = design.folder / str(number)
        if folder.is_dir() and not is_link(folder):
            write(folder / name, content)

    @writes
    def keep_scene(self, design: Design, scene: dict[str, Any]) -> None:
        write(design.folder / self.SCENE, as_json(scene))

    def version(self, design: Design, number: Any) -> Version:
        folder = design.folder
        try:
            return self._version(design, number)
        except MakerError:
            if not design.lock.acquire(timeout=5):
                raise
            design.lock.release()
            if design.folder != folder:
                return self._version(design, number)  # it was just being moved, and nothing is wrong with it
            if not is_design(folder) and (deleted := self._missing(design.id)):
                raise deleted from None  # and here it was just being deleted
            raise

    def _version(self, design: Design, number: Any) -> Version:
        if type(number) is not int or not any(one["number"] == number for one in design.versions):
            raise MakerError(404, "unknown_version", "This design has no such version.")
        folder = design.folder / str(number)
        about = _read(design.folder, str(number), "version.json")
        try:
            code = inside(folder, "part.py").read_text(encoding="utf-8")
            inside(folder, "part.stl")  # so that it is known before somebody sees the design
            edits = tuple(kept(about.get("edits")))
            parts = named.again(about.get("parts"), edits)
            return Version(
                number, code, dict(about["schema"]), {str(name): float(value) for name, value in dict(about["sizes"]).items()}, [float(side) for side in about["size_mm"]],
                [str(note) for note in about.get("notes", [])], str(about.get("made_at", "")), str(about.get("why", "")),
                hmac.compare_digest(str(about.get("mark", "")), self._mark(code)), folder, parts, _numbers(about.get("bent")), edits,
                damaged_parts=not parts and about.get("parts", []) != [],
            )  # fmt: skip
        except Leads as exc:
            raise _it_leads() from exc
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise MakerError(404, "unknown_version", "This version's files are damaged.") from exc

    def shown(self, design: Design) -> Version | None:
        """The version that is shown. If a link is in its folder, the newest one without, so that the design still opens."""

        try:
            return self.version(design, design.shown) if design.shown else None
        except MakerError as exc:
            if exc.code != "a_link":
                raise
            for one in sorted((one["number"] for one in design.versions if one["number"] != design.shown), reverse=True):
                with contextlib.suppress(MakerError):
                    return self.show(design, one)
            raise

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
        raw = version.stl
        digest = hashlib.sha256(raw).digest()
        with self._lock:
            if (previous := self._meshes.get(slot)) and previous[0] == digest:
                self._meshes.move_to_end(slot)
                return previous[1]
        try:
            triangles = read_stl_bytes(raw)[1]
        except (OSError, ValueError) as exc:
            raise MakerError(404, "unknown_version", "This version's mesh is damaged.") from exc
        return self._keep(*slot, digest, triangles)

    def _keep(self, design_id: str, number: int, digest: bytes, triangles: list[Triangle]) -> list[Triangle]:
        if len(triangles) > CACHED_TRIANGLES:
            return triangles
        with self._lock:
            self._meshes[design_id, number] = digest, triangles
            while len(self._meshes) > MESHES_IN_MEMORY or sum(len(mesh) for _, mesh in self._meshes.values()) > CACHED_TRIANGLES:
                self._meshes.popitem(last=False)
        return triangles

    def _review_mark(self, about: dict[str, Any], mesh: bytes) -> str:
        # Bind the exact saved pose, controls and intent to the mesh even when two shapes have identical spans.
        return self._mark(f"review {hashlib.sha256(mesh).hexdigest()} {json.dumps(about, sort_keys=True)}")

    def review_mesh(self, design: Design, version: Version, intent: dict[str, Any]) -> tuple[list[Triangle], bool]:
        about = _read(design.folder, str(version.number), "version.json")
        mesh = version.stl
        mark = about.pop("review_mark", None)
        if about.get("intent") != intent or (mark is not None and mark != self._review_mark(about, mesh)):
            raise MakerError(409, "review_changed", "This version has changed since the checks ran.")
        return read_stl_bytes(mesh)[1], mark is not None

    def _mark(self, code: str) -> str:
        return hmac.new(self._key, code.encode("utf-8"), hashlib.sha256).hexdigest()

    # What was said

    def talk(self, design: Design) -> list[dict[str, Any]]:
        try:
            said = understood(words_in(inside(design.folder, "talk.json")))
        except (OSError, ValueError):
            return []
        return [one for one in said if isinstance(one, dict)] if isinstance(said, list) else []

    @writes
    def say(self, design: Design, *said: dict[str, Any], instead_of: dict[str, Any] | None = None) -> None:
        """``instead_of``: the last answer, when this one goes on with it. If something was said since, both stay."""

        with design.lock:
            alone = self.alone(design)
            self._keep_a_damaged_talk(design.folder)
            talk, ours = self.talk(design), self.is_ours(design)
            words = as_json([*(talk[:-1] if instead_of and talk[-1:] == [instead_of] else talk), *said])
            write(design.folder / "talk.json", words)
            write(design.folder / "talk.mark", self._mark(words) if ours else "")  # what somebody else began never becomes ours
            if alone:
                self._save(design, alone=True)  # with a new mark. If it ends before that, it counts as one that something came into

    def is_ours(self, design: Design) -> bool:
        """Whether all of it was drawn and said in this Open Maker. Otherwise somebody else had it, and may have written there what they want."""

        try:
            if not all(self.version(design, one["number"]).ours for one in design.versions):
                return False
            words = words_in(inside(design.folder, "talk.json"))
        except FileNotFoundError:
            return True  # nothing was said yet
        except (OSError, ValueError, MakerError):
            return False
        try:
            return hmac.compare_digest(words_in(inside(design.folder, "talk.mark")).encode(), self._mark(words).encode())
        except FileNotFoundError:
            return bool(design.versions)  # from before 0.2.0, when a talk had no mark
        except (OSError, ValueError):
            return False

    def _keep_a_damaged_talk(self, folder: Path) -> None:
        """It can't be read, so it would count as empty, and the next message would be all that is left. It is put aside for whoever wants to look."""

        try:
            understood(words_in(inside(folder, "talk.json")))
        except (FileNotFoundError, Leads):
            return
        except ValueError:
            patiently(lambda: os.replace(folder / "talk.json", folder / f"talk.damaged-{secrets.token_hex(3)}.json"))
        except OSError as exc:  # perhaps it lies in a cloud, and can't be fetched right now
            raise MakerError(507, "not_saved", "What was said in this design can't be read right now, so nothing was added to it. Try again.") from exc

    @writes
    def goes_on(self, design: Design, ai: str, session: str | None) -> None:
        """Remember which conversation of this AI belongs to the design, or forget it."""

        with design.lock:
            if design.sessions.get(ai) != session:
                design.sessions = {name: kept for name, kept in design.sessions.items() if name != ai} | ({ai: session} if session else {})
                self._save(design)


def _as_it_lies(folder: Path) -> tuple[str, ...]:
    def words(name: str) -> str:
        with contextlib.suppress(OSError, ValueError):
            return words_in(inside(folder, name))
        return ""

    return words("design.json"), words("colours.json")


def _numbers(said: Any) -> dict[str, float]:
    return {str(name): float(value) for name, value in said.items() if is_number(value)} if isinstance(said, dict) else {}


def _unsaved(said: Any, versions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Of the versions that there are. If it is damaged, the design is as it was saved."""

    numbers = {str(one["number"]) for one in versions}
    found = {number: {"sizes": _numbers(one.get("sizes")), "bent": _numbers(one.get("bent")), **({"edits": data(edits)} if (edits := kept(one.get("edits"))) or one.get("edits") == [] else {})} for number, one in said.items() if number in numbers and isinstance(one, dict)} if isinstance(said, dict) else {}
    return {number: one for number, one in found.items() if one["sizes"] or one["bent"] or "edits" in one}


def _skip(generated: Path | None, folder: str, names: list[str]) -> list[str]:
    ignored = [name for name in names if is_link(Path(folder, name))]
    if generated and Path(folder).resolve() == generated.parent:
        ignored.append(generated.name)
    return ignored


def _dressed(folder: Path) -> dict[str, Filament]:
    """If the file is damaged, all of it is in the colour of the design."""

    try:
        said = _read(folder, "colours.json").get("parts")
    except MakerError:
        return {}
    found = {str(part): (sound(one), one) for part, one in said.items()} if isinstance(said, dict) else {}
    return {part: {**one, **({"by_hand": True} if kept.get("by_hand") is True else {})} for part, (one, kept) in found.items() if one}


def _new_id(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-") or "design"
    return f"{words}-{secrets.token_hex(3)}"


def _designs_in(folder: Path) -> list[Path]:
    return [path for path in folders_in(folder) if is_design(path)]


def _disk(path: Path) -> int:
    return path.stat().st_dev


def _was_in(about: dict[str, Any]) -> str:
    """Where a deleted design lay, also as an older Open Maker wrote it down."""

    said = about.get("path", about.get("group"))
    return said if isinstance(said, str) else ""


def _as_people_sort(path: Path) -> list[Any]:
    """Folder 2 before folder 10."""

    return [(1, int(one)) if one.isdecimal() else (0, one.casefold()) for one in re.split(r"(\d+)", path.name)]


def _nowhere(_one: Path, _to: Path, _top: Path) -> bool:
    raise MakerError(507, "not_moved", "This design can't be moved to another disk here.")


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

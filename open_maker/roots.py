"""The folders that designs lie in: the first one, and those that the person added beside it.

Such a folder is called a root here, because the page shows it at the root of a tree, with all folders inside it, however deep.
Adding one copies nothing, and taking it out of the list deletes nothing. A small hidden file in each, ``.open-maker.json``, says
which one it is, so that another drive of the same name is not taken for it.

The first one stands in the settings where it always stood (``designs``), and the others beside it (``folders``). So an older Open
Maker, which knows only one, still finds that one, and leaves the others in the settings as they are.
"""

from __future__ import annotations

import re
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .engine.errors import MakerError
from .system import may_not_look

if TYPE_CHECKING:
    from .designs import Designs
    from .settings import Settings

FIRST = "first"
_BUNDLE = re.compile(r"\.(app|bundle|framework|photoslibrary|musiclibrary|tvlibrary|imovielibrary|fcpbundle|xcodeproj|key|pages|numbers|rtfd)\Z", re.IGNORECASE)
QUICK = 0.3  # seconds. A folder that is read within this time is read each time anew
WAITS = 1.0  # so long somebody waits for one that takes longer
RESTS = 20.0  # and then it is read again only after this time
MOST = 50_000  # folders in one root. Whoever adds a whole disk sees its folders, and finds the designs in the first ones


@dataclass
class Root:
    id: str
    folder: Path
    known: str | None = None  # what the hidden file in it said the last time


def folders_in(folder: Path) -> list[Path]:
    """What a person takes for a folder. Not a hidden one, not a link (Windows has two kinds), and nothing that macOS shows as one thing, like an app."""

    try:
        return sorted(path for path in folder.iterdir() if not path.name.startswith(".") and not path.is_symlink() and not path.is_junction() and path.is_dir() and not _BUNDLE.search(path.name))
    except OSError:
        return []


def is_design(folder: Path) -> bool:
    return (folder / "design.json").is_file()


def walk(folder: Path, but: set[Path] = frozenset(), most: int = MOST, strict: bool = False) -> Iterator[Path]:  # type: ignore[assignment]
    """The folder of each design in it, those that lie further up first. ``but``: folders that stand in the list by themselves.
    ``strict``: it is an ``OSError`` when not all of it can be read."""

    level = [folder]
    while level:
        deeper: list[Path] = []
        for one in level:
            if strict:
                next(one.iterdir(), None)  # one that can't be read says so here. Below it would only look empty
            for path in folders_in(one):
                most -= 1
                if most < 0:
                    if strict:
                        raise OSError("more folders than are read")
                    return
                if is_design(path):
                    yield path
                elif path not in but:
                    deeper.append(path)
        level = deeper


class Walk:
    """Which designs lie in a root. A large one is read beside, and meanwhile counts what is known of it."""

    def __init__(self) -> None:
        self.reading = False
        self._found: list[Path] = []
        self._changes: list[Callable[[list[Path]], list[Path]]] = []  # of ours, while it is read
        self._took, self._at, self._first = 0.0, 0.0, True
        self._lock = threading.Lock()
        self._done = threading.Event()

    def now(self, folder: Path, but: set[Path], whole: bool = False) -> list[Path]:
        """``whole``: wait until all of it is read."""

        with self._lock:
            if not self.reading and (whole or self._first or self._took < QUICK or time.monotonic() - self._at > RESTS):
                self.reading, self._changes = True, []
                self._done.clear()
                threading.Thread(target=self._read, args=(folder, but), daemon=True, name="maker-walk").start()
            waits = self.reading and (whole or self._first or self._took < QUICK)
        if waits:
            self._done.wait(60 if whole else WAITS)
        with self._lock:
            return list(self._found)

    def change(self, does: Callable[[list[Path]], list[Path]]) -> None:
        """Something was moved, made or deleted here, and nobody has to look for it."""

        with self._lock:
            self._found = does(self._found)
            if self.reading:
                self._changes.append(does)

    def _read(self, folder: Path, but: set[Path]) -> None:
        begun, found = time.monotonic(), []
        for path in walk(folder, but):
            found.append(path)
            if self._first:
                with self._lock:
                    self._found.append(path)  # the first time one sees them come
        with self._lock:
            for does in self._changes:
                found = does(found)
            self._found, self.reading, self._first = found, False, False
            self._at = time.monotonic()
            self._took = self._at - begun
        self._done.set()


class Roots:
    """Adding a folder and taking it out of the list again. What is in them is the business of ``Designs``."""

    def __init__(self, settings: Settings, designs: Designs, shown: Callable[[Path], str]) -> None:
        self._settings, self._designs, self._shown = settings, designs, shown
        self._lock = threading.Lock()
        kept = settings.get("folders")
        for one in kept if isinstance(kept, list) else []:
            if isinstance(one, dict) and all(isinstance(one.get(name), str) and one[name] for name in ("id", "folder", "mark")) and one["id"] not in (FIRST, *(root.id for root in designs.more)):
                designs.more.append(Root(one["id"], Path(one["folder"]), one["mark"]))
        designs.changed = self._save  # whoever chooses another first folder may take one of these

    def describe(self) -> list[dict[str, Any]]:
        return [{"id": root.id, "name": root.folder.name or str(root.folder), "shown": self._shown(root.folder), "there": not self._designs.gone(root)} for root in self._designs.roots]

    def add(self, chosen: Any) -> dict[str, str]:
        """Where it stands now. One that lies in another one already is only shown there."""

        if not isinstance(chosen, str) or not Path(chosen).is_absolute():
            raise MakerError(422, "no_folder", "Choose a folder.")
        folder = Path(chosen).resolve()
        if not folder.is_dir():
            raise MakerError(404, "no_folder", f"{self._shown(folder)} is not there.")
        if self._settings.folder.resolve().is_relative_to(folder):
            raise MakerError(409, "too_large", f"{self._shown(folder)} holds nearly everything on this computer. Choose a folder in it.")
        if _hidden(folder) or folder.is_relative_to(self._settings.folder.resolve()):
            raise MakerError(409, "hidden", f"{self._shown(folder)} lies in a hidden folder or in an app. Choose another one.")
        with self._lock:
            says = self._designs.mark_says(folder)
            again = next((root for root in self._designs.more if says and root.known == says and self._designs.gone(root)), None)
            if again:  # it was renamed or moved, and is the same one
                again.folder = folder
                self._designs.anew(again)
                self._save()
                return {"root": again.id, "path": ""}
            holds = max((root for root in self._designs.roots if folder.is_relative_to(root.folder.resolve()) and not self._designs.gone(root)), key=lambda root: len(root.folder.resolve().parts), default=None)
            if holds:
                return {"root": holds.id, "path": within(folder, holds.folder.resolve())}
            if is_design(folder):
                raise MakerError(409, "a_design", f"{self._shown(folder)} is one design. Choose the folder that it lies in.")
            try:
                list(folder.iterdir())
            except OSError as exc:
                raise MakerError(403, "may_not_look", may_not_look(self._shown(folder))) from exc
            try:
                mark = self._designs.mark(folder)
            except MakerError as exc:
                raise MakerError(403, "read_only", f"Open Maker may not write into {self._shown(folder)}. Choose another folder.") from exc
            added = Root(secrets.token_hex(4), folder, mark)
            self._designs.more.append(added)
            self._save()
            return {"root": added.id, "path": ""}

    def remove(self, id_: Any) -> None:
        with self._lock:
            if id_ == FIRST:
                raise MakerError(409, "the_first", "New designs are kept in this one, so it stays. You can choose another one in the settings.")
            left = [root for root in self._designs.more if root.id != id_]
            if len(left) == len(self._designs.more):
                raise MakerError(404, "unknown_folder", "This folder is not in the list any more.")
            self._designs.more[:] = left
            self._save()

    def _save(self) -> None:
        self._settings.set(folders=[{"id": root.id, "folder": str(root.folder), "mark": root.known} for root in self._designs.more] or None)


def within(folder: Path, root: Path) -> str:
    """ "Gifts/Diwali", or "" for the root itself."""

    return "" if folder == root else folder.relative_to(root).as_posix()


def _hidden(folder: Path) -> bool:
    return any(part.startswith(".") or _BUNDLE.search(part) for part in folder.parts[1:])

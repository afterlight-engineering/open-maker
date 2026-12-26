"""Paths that somebody else wrote: a plugin, a design from elsewhere, a request. Each of them passes here before it is joined to a folder.

A path that is harmless on a Mac may be a whole disk on Windows (``C:/``), another computer (``//name/share``), or a second file behind
the first (``a.txt:b``). So the same is refused on every system, and what a test finds on one holds for all.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .engine.errors import MakerError

_DEVICE = re.compile(r"(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9\u00b9\u00b2\u00b3])\s*(\..*)?\Z", re.IGNORECASE)  # on Windows no file, whatever stands behind the dot


def stays(path: Any) -> bool:
    """Written plainly with ``/``, and it stays in the folder that it is joined to, on a Mac, on Windows and on Linux."""

    return isinstance(path, str) and all(_plain(name) for name in path.split("/"))


def _plain(name: str) -> bool:
    return name.strip(". ") != "" and name[-1] not in ". " and not any(letter in "\\:" or ord(letter) < 32 for letter in name) and not _DEVICE.match(name)


def within(folder: Path, path: Any) -> Path:
    """The file that is meant. It is looked where it really lies, too: a folder on the way may be a link."""

    if not stays(path) or not (folder / path).resolve().is_relative_to(folder.resolve()):
        raise MakerError(422, "leads_out", "A path in it leads out of its folder, so nothing was taken.")
    return folder / path


def next_one(folder: Path, name: str) -> Path | None:
    """The folder of this name in that one, or nothing when the name says more than a name. A person may have given it, so ``a:b`` is fine where the system takes it."""

    step = folder / name
    return step if name and not name.startswith(".") and "\0" not in name and step.parent == folder and step.name == name else None

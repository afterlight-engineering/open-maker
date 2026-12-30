"""Pictures bundled with installed slicers. Only the picker sees them."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from ..designs import is_link
from ..engine import photo
from ..engine.errors import MakerError
from ..paths import within

if TYPE_CHECKING:
    from ..printing.slicers.bambu import InstalledSlicer
    from .printer import Printer

_LIMIT = 2 * 1024 * 1024


def _picture(root: Path, file: Path) -> bytes | None:
    try:
        if is_link(file):
            return None
        path = within(root, file.relative_to(root).as_posix())
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _LIMIT:
            return None
        with path.open("rb") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                return None
            data = stream.read(_LIMIT + 1)
        if len(data) != info.st_size or data[8:16] != b"\0\0\0\rIHDR":
            return None
        image = photo.only_the_picture(data, "image/png")
        size = photo.sides(image, "image/png")
        if size and min(size) > 0 and max(size) <= 2048:
            return image
    except (OSError, ValueError, MakerError):
        pass
    return None


def _pictures(rows: list[Printer], engine: InstalledSlicer | None) -> Iterator[tuple[str, bytes]]:
    if not rows or not engine or is_link(engine.profiles):
        return
    root = engine.profiles
    wanted = {row["name"].casefold(): row["name"] for row in rows}
    matches: dict[str, Path | None] = {}
    for folder in root.glob("*"):
        if is_link(folder) or not folder.is_dir():
            continue
        for file in folder.glob("*_cover.png"):
            key = file.name.removesuffix("_cover.png").casefold()
            if key in wanted:
                matches[key] = None if key in matches else file
    for key, file in matches.items():
        if file and (image := _picture(root, file)):
            yield wanted.pop(key), image


def offered(rows: list[Printer], engine: InstalledSlicer | None = None) -> list[Printer]:
    names = {name for name, _ in _pictures(rows, engine)}
    return [dict(row, cover=True) if row["name"] in names else row for row in rows]


def cover(rows: list[Printer], model: str, engine: InstalledSlicer | None = None) -> bytes:
    # Never turn a request into a path. Only an exact catalogue name selects a row.
    for _, image in _pictures([row for row in rows if row["name"] == model], engine):
        return image
    raise MakerError(404, "no_cover", "No picture is available for this printer.")

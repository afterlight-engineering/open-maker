"""Into the Trash on Linux, as the desktops do it: https://specifications.freedesktop.org/trash-spec/

    python -m open_maker.trash_linux "/home/maya/Open Maker/cable-clip-3f9a1c"

Each thing goes into ``files``, and a note in ``info`` says where it was, so it can be put back in the program for the files. A thing is
only moved, and never copied: what lies on another disk goes into the Trash of that disk. Where there can be none, it stays where it is.
It writes where each one lies now, and ends with 0 when all of them are in the Trash.
"""

from __future__ import annotations

import os
import stat
import sys
import time
from pathlib import Path
from urllib.parse import quote


def home_trash() -> Path:
    kept = os.environ.get("XDG_DATA_HOME", "")
    return (Path(kept) if os.path.isabs(kept) else Path.home() / ".local" / "share") / "Trash"


def top_of(path: Path) -> Path:
    """Where the disk begins that it lies on."""

    while not os.path.ismount(path) and path != path.parent:
        path = path.parent
    return path


def trash_for(path: Path, me: int) -> tuple[Path, str]:
    """The Trash that takes it, made if need be, and how its place is written down there."""

    disk, home = os.lstat(path.parent).st_dev, home_trash()
    _made(home)
    if os.stat(home).st_dev == disk:
        return home, str(path)
    top = top_of(path.parent)
    shared = top / ".Trash"
    try:  # one that an administrator made for everybody. The specification wants it to be a folder where nobody can touch what is another one's
        about = os.lstat(shared)
        its = shared / str(me) if stat.S_ISDIR(about.st_mode) and about.st_mode & stat.S_ISVTX else top / f".Trash-{me}"
    except OSError:
        its = top / f".Trash-{me}"
    _made(its)
    if stat.S_ISLNK(os.lstat(its).st_mode) or os.stat(its).st_dev != disk:
        raise OSError("The Trash of this disk leads elsewhere")
    return its, path.relative_to(top).as_posix()


def _made(trash: Path) -> None:
    for one in (trash, trash / "files", trash / "info"):
        one.mkdir(mode=0o700, parents=True, exist_ok=True)


def throw(path: Path, me: int) -> Path:
    """Where it lies now."""

    trash, was = trash_for(path, me)
    note = f"[Trash Info]\nPath={quote(was)}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n"
    for number in range(1, 10_000):
        name = path.name if number == 1 else f"{path.stem} {number}{path.suffix}"
        info, there = trash / "info" / f"{name}.trashinfo", trash / "files" / name
        if os.path.lexists(there):
            continue
        try:  # whoever makes the note first has the name
            with info.open("x", encoding="utf-8") as noted:
                noted.write(note)
        except FileExistsError:
            continue
        try:
            os.rename(path, there)
        except OSError:
            info.unlink(missing_ok=True)
            raise
        return there
    raise OSError("There are too many of this name in the Trash")


def main() -> int:
    stays = 0
    for given in sys.argv[1:]:
        try:
            print(throw(Path(os.path.abspath(given)), os.getuid()))  # type: ignore[attr-defined]
        except OSError as exc:
            print(exc, file=sys.stderr)
            stays = 1
    return stays


if __name__ == "__main__":
    raise SystemExit(main())

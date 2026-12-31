"""Before a manual downgrade, check the library without opening the app or changing any designs."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from .designs import Designs, inside, is_link
from .folder import LOCK, usual
from .roots import walk
from .system import lock, words_in
from .updates import read_list
from .words import understood


def _supports_many_parts() -> bool:
    """Older or unknown rollback targets may drop part names above twelve."""
    home = os.environ.get("OPEN_MAKER_HOME")
    if not home:
        return False
    try:
        version = read_list((Path(home) / "previous" / ".release").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError):
        return False
    return bool(re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", version)) and tuple(map(int, version.split("."))) >= (0, 3, 2)


def _check_root(folder: Path, mark: str | None, limited_parts: bool) -> None:
    if not folder.is_absolute() or is_link(folder) or not folder.is_dir():
        raise ValueError
    if mark:
        info = understood(words_in(inside(folder, Designs.MARK)))
        if not isinstance(info, dict) or info.get("id") != mark:
            raise ValueError
    for root in (folder, folder / Designs.DELETED):
        if root != folder:
            try:
                mode = root.lstat().st_mode
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(mode) or is_link(root):
                raise ValueError
        for path in walk(root, strict=True):
            if Designs.needs_new_reader(Designs._load(path.name, path), limited_parts=limited_parts):
                raise SystemExit("The previous version cannot safely edit some saved designs. Keep this version. To go back, restore a separate backup made with the older version.")


def check(settings: Path) -> None:
    # Settings() may put damaged files aside. This check must leave them untouched.
    try:
        settings.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (settings / LOCK).open("ab") as held:
            if not lock(held.fileno(), alone=True):
                raise SystemExit("Close Open Maker before going back, then try again.")
            try:
                kept = understood(words_in(inside(settings, "settings.json")))
            except FileNotFoundError:
                kept = {}
            if not isinstance(kept, dict) or kept.get("moving") or not isinstance(kept.get("folders", []), list):
                raise ValueError
            limited_parts = not _supports_many_parts()
            roots = list(kept.get("folders", []))
            if "designs" in kept:
                roots.append(kept["designs"])
            elif usual().exists():
                _check_root(usual(), None, limited_parts)
            for entry in roots:
                if not isinstance(entry, dict) or not isinstance(entry.get("folder"), str):
                    raise ValueError
                _check_root(Path(entry["folder"]), entry.get("mark"), limited_parts)
    except (OSError, ValueError):
        raise SystemExit("Could not check all saved designs. Reconnect your design folders and check your settings before going back. Your current version is still selected.") from None

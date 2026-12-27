"""What Open Maker remembers about you: which AI you chose, and, if you typed one, your key. One folder, on this computer."""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .designs import as_json
from .system import patiently, put, words_in

_KEY = re.compile(rb"[0-9a-f]{64}\Z")  # as they were made from the first version on


def usual_folder() -> Path:
    """The folder `window` in it belongs to the apps for the Mac and Windows. Nothing here touches it."""

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Open Maker"
    if sys.platform == "win32":  # only you, Windows itself and its administrators can read in there
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Open Maker"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "open-maker"


class Settings:
    """Read once, saved at every change. The file is readable by you alone, because a key may be in it."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._file = folder / "settings.json"
        self._lock = threading.Lock()
        self._kept: dict[str, Any] = {}
        self.damaged = False
        if self._file.is_file():
            try:
                self.damaged = not isinstance(json.loads(words_in(self._file)), dict)
            except ValueError:
                self.damaged = True
            except OSError:
                pass
        if self.damaged:  # kept for whoever wants to look, and never written over
            with contextlib.suppress(OSError):
                aside = self._file.with_name(f"settings.damaged-{secrets.token_hex(3)}.json")
                patiently(lambda: os.replace(self._file, aside))
        self._kept = self._read()

    def _read(self) -> dict[str, Any]:
        try:
            kept = json.loads(words_in(self._file))
        except (OSError, ValueError):
            return self._kept
        return kept if isinstance(kept, dict) else self._kept

    def again(self) -> None:
        with self._lock:
            self._kept = self._read()

    def get(self, name: str, usual: Any = None) -> Any:
        return self._kept.get(name, usual)

    def set(self, **changed: Any) -> None:
        with self._lock:
            self._save(self._read(), changed)

    def change(self, name: str, how: Callable[[Any], Any]) -> None:
        """For what is made of what was there, such as a list with one more in it: ``how`` gets it as it stands in the file now, and not as this Open Maker knew it."""

        with self._lock:
            before = self._read()
            self._save(before, {name: how(before.get(name))})

    def _save(self, before: dict[str, Any], changed: dict[str, Any]) -> None:
        """``before`` was read just now: an app and the Terminal may both have an Open Maker running, with these settings."""

        kept = {name: value for name, value in {**before, **changed}.items() if value is not None}
        private(self._file, as_json(kept))
        self._kept = kept  # only what was really saved counts

    def mark_key(self) -> bytes:
        """What the programs that this Open Maker wrote are marked with (designs.py)."""

        return self._key("mark.key").encode("ascii")

    def page_key(self) -> tuple[str, bool]:
        """What a browser shows that was let in once, and whether it was made just now (server.py)."""

        new = not (self.folder / "page.key").is_file()
        return self._key("page.key"), new

    def _key(self, name: str) -> str:
        """Made when it isn't there, or when something else stands in it, such as nothing: a cookie without a key would let everybody in."""

        file = self.folder / name
        if not file.is_file() or not _KEY.match(file.read_bytes().strip()):
            private(file, secrets.token_hex(32))
        return file.read_text(encoding="utf-8").strip()


def private(path: Path, text: str) -> None:
    put(path, text.encode("utf-8"), 0o600)

"""What Open Maker remembers about you: which AI you chose, and, if you typed one, your key. One folder, on this computer."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import sys
import threading
from pathlib import Path
from typing import Any

from .designs import as_json
from .system import patiently, words_in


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
            # Read again first: an app and the Terminal may both have an Open Maker running, with these settings.
            kept = {name: value for name, value in {**self._read(), **changed}.items() if value is not None}
            private(self._file, as_json(kept))
            self._kept = kept  # only what was really saved counts

    def mark_key(self) -> bytes:
        """What the programs that this Open Maker wrote are marked with (designs.py)."""

        file = self.folder / "mark.key"
        if not file.is_file():
            private(file, secrets.token_hex(32))
        return file.read_text(encoding="utf-8").strip().encode("ascii")


def private(path: Path, text: str) -> None:
    beside = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with os.fdopen(os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="") as file:  # as it is: Windows would write its own line ends
            file.write(text)
            file.flush()
            os.fsync(file.fileno())  # or after a power cut the new name could stand for an empty file
        patiently(lambda: os.replace(beside, path))
    except OSError:
        beside.unlink(missing_ok=True)
        raise

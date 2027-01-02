"""The person's yes to one print: a word for one file on one printer, good for two minutes and a single time."""

from __future__ import annotations

import secrets
import threading
import time
from typing import TYPE_CHECKING, NamedTuple

from ..engine.errors import MakerError

if TYPE_CHECKING:
    from collections.abc import Callable

    from .sockets import Printing

SECONDS = 120


class _Confirmation(NamedTuple):
    name: str
    word: str
    until: float


class Starts:
    """One confirmation at a time for this printer. A newer one replaces the earlier one."""

    def __init__(self, printer: Printing, clock: Callable[[], float] = time.monotonic) -> None:
        self._printer, self._clock = printer, clock
        self._waits: _Confirmation | None = None
        self._lock = threading.Lock()

    def confirm(self, name: str) -> str:
        """Called when the person confirms the start of this file."""
        with self._lock:
            word = secrets.token_urlsafe(24)
            self._waits = _Confirmation(name, word, self._clock() + SECONDS)
            return word

    def start(self, name: str, word: object) -> None:
        with self._lock:
            waits = self._waits
            if waits is not None and self._clock() >= waits.until:
                waits = self._waits = None
            if waits is None or name != waits.name or not isinstance(word, str) or not word.isascii() or not secrets.compare_digest(waits.word, word):
                raise MakerError(403, "confirm_print", "Confirm this print before starting it.")
            self._waits = None  # Even if the answer is lost, this start must never be sent twice.
        self._printer.start(name, word)

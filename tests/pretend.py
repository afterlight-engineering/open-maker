"""A printer that heats for two seconds and prints for eight, without a machine. It can be told to fail in each of the ten ways."""

from __future__ import annotations

import math
import threading
import time
from typing import TYPE_CHECKING, Final

from open_maker.engine.errors import MakerError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from open_maker.printing.sockets import ErrorKind, Fault, Feature, Loaded, PrintState, State

HEATING = 2.0
TOTAL = 10.0
LAYERS = 8
FAULTS: Final[dict[ErrorKind, str]] = {
    "filament_out": "The spool ran out of filament.",
    "filament_stuck": "The filament stopped feeding.",
    "nozzle_clogged": "The nozzle is clogged.",
    "came_loose": "The print came loose from the plate.",
    "temperature": "The temperature moved outside the allowed range.",
    "door_open": "The printer door is open.",
    "plate_wrong": "The wrong plate is on the printer.",
    "storage": "The printer has no card or no space left.",
    "no_answer": "I can't see the printer.",
    "other": "The printer reported a problem.",
}


class PretendPrinter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._state: State = "ready"
        self._since: float | None = None
        self._elapsed = 0.0
        self._fault: Fault | None = None
        self._files: set[str] = set()
        self.lit = False

    def _advance(self) -> float:
        if self._since is None:
            return self._elapsed
        elapsed = min(self._elapsed + self._clock() - self._since, TOTAL)
        if elapsed >= TOTAL:
            self._state, self._elapsed, self._since = "done", TOTAL, None
        elif elapsed >= HEATING:
            self._state = "printing"
        return elapsed

    def state(self) -> PrintState:
        with self._lock:
            elapsed = self._advance()
            if self._state == "unseen":
                return {
                    "state": "unseen", "done": None, "layer": None, "layers": None,
                    "seconds_left": None, "nozzle_c": None, "bed_c": None,
                    "error": self._fault.copy() if self._fault else None,
                }
            done = max(elapsed - HEATING, 0.0) / (TOTAL - HEATING)
            warm = self._state in ("heating", "printing", "paused")
            left = math.ceil(TOTAL - elapsed) if warm or self._state == "done" else None
            return {
                "state": self._state, "done": done, "layer": int(done * LAYERS), "layers": LAYERS,
                "seconds_left": left, "nozzle_c": 219.0 if warm else 22.0, "bed_c": 60.0 if warm else 22.0,
                "error": self._fault.copy() if self._fault else None,
            }

    def loaded(self) -> list[Loaded]:
        return [{"slot": 1, "material": "PLA", "colour": "#e8e4d8"}]

    def can(self) -> set[Feature]:
        return {"pause", "stop", "light"}

    def send(self, file: Path) -> str:
        if not file.is_file():
            raise MakerError(422, "no_print_file", "The file to print is missing.")
        with self._lock:
            if self._state == "unseen":
                raise MakerError(503, "printer_unseen", FAULTS["no_answer"])
            self._files.add(file.name)
        return file.name

    def start(self, name: str, word: str) -> None:
        with self._lock:
            self._advance()
            if not word:
                raise MakerError(403, "confirm_print", "Confirm this print before starting it.")
            if self._state not in ("ready", "done"):
                raise MakerError(409, "printer_not_ready", "The printer isn't ready to start another print.")
            if name not in self._files:
                raise MakerError(422, "no_print_file", "Send the file before starting the print.")
            self._state, self._elapsed, self._since = "heating", 0.0, self._clock()

    def pause(self) -> None:
        with self._lock:
            elapsed = self._advance()
            if self._state != "printing":
                raise MakerError(409, "not_printing", "The printer isn't printing now.")
            self._state, self._elapsed, self._since = "paused", elapsed, None

    def go_on(self) -> None:
        with self._lock:
            if self._state != "paused":
                raise MakerError(409, "not_paused", "The printer isn't paused.")
            self._state, self._since = "printing", self._clock()

    def stop(self) -> None:
        with self._lock:
            self._advance()
            if self._state not in ("heating", "printing", "paused"):
                raise MakerError(409, "not_printing", "There is no print to stop.")
            self._state, self._elapsed, self._since = "ready", 0.0, None

    def light(self, on: bool) -> None:
        with self._lock:
            self.lit = on

    def fail(self, kind: ErrorKind) -> None:
        """Put the pretend printer into one of the ten failure cases from the print watch."""
        with self._lock:
            self._elapsed, self._since = self._advance(), None
            self._state = "unseen" if kind == "no_answer" else "failed"
            self._fault = {"kind": kind, "code": f"pretend_{kind}", "says": FAULTS[kind]}

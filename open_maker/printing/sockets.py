"""What Open Maker asks a printer or slicer plugin to do."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, Protocol, TypedDict

if TYPE_CHECKING:
    from pathlib import Path

    from ..printers.printer import Printer as PrinterChoice

State = Literal["ready", "heating", "printing", "paused", "done", "failed", "unseen"]
Feature = Literal["pause", "stop", "light", "camera"]
Use = Literal["looks", "every_day", "strong"]
ErrorKind = Literal[
    "filament_out", "filament_stuck", "nozzle_clogged", "came_loose", "temperature",
    "door_open", "plate_wrong", "storage", "no_answer", "other",
]


class Fault(TypedDict):
    kind: ErrorKind
    code: str
    says: str


class PrintState(TypedDict):
    state: State
    done: float | None
    layer: int | None
    layers: int | None
    seconds_left: int | None
    nozzle_c: float | None
    bed_c: float | None
    error: Fault | None


class Loaded(TypedDict):
    slot: int
    material: str
    colour: str


class SlicerHere(TypedDict):
    name: str
    version: str


class Slice(TypedDict):
    file: Path
    seconds: int
    layers: int
    grams: float
    supports_seconds: int
    warnings: list[str]


class Printer(Protocol):
    def state(self) -> PrintState: ...
    def loaded(self) -> list[Loaded]: ...
    def picture(self) -> bytes | None: ...
    def can(self) -> set[Feature]: ...
    def send(self, file: Path) -> str: ...
    def start(self, name: str, word: str) -> None: ...
    def pause(self) -> None: ...
    def go_on(self) -> None: ...
    def stop(self) -> None: ...
    def light(self, on: bool) -> None: ...


class Slicer(Protocol):
    def here(self) -> SlicerHere | None: ...
    def settings(self, printer: PrinterChoice, material: str, use: Use) -> str: ...
    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> Slice: ...

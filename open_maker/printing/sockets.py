"""The operations shared by local engines and the plugins for slicers and printers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, NotRequired, Protocol, TypedDict, runtime_checkable

from ..engine.errors import MakerError

if TYPE_CHECKING:
    from pathlib import Path

    from ..printers.printer import Printer

Use = Literal["looks", "every_day", "strong"]


class Unseen(MakerError):
    def __init__(self, what: str = "slicer") -> None:
        super().__init__(503, f"{what}_unseen", f"I can't see the {what}. Try opening it again.")


def bad_answer() -> MakerError:
    return MakerError(502, "printing_plugin_answer", "The slicer or printer didn't give the expected answer.")


class Slice(TypedDict):
    profile: NotRequired[dict[str, str]]
    version: NotRequired[str]
    file: Path
    seconds: int
    layers: int
    grams: float
    supports_seconds: int
    warnings: list[str]


class Slicer(Protocol):
    def here(self) -> dict[str, Any] | None: ...
    def settings(self, printer: Printer, material: str, use: Use, *, process: dict[str, Any]) -> str: ...
    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict[str, Any]: ...
    def close(self) -> None: ...


State = Literal["ready", "heating", "printing", "paused", "done", "failed", "unseen"]
Feature = Literal["pause", "stop", "light"]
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


class Printing(Protocol):
    """A printer that does something. ``Printer`` above is only which one it is, and how large."""

    def state(self) -> PrintState: ...
    def loaded(self) -> list[Loaded]: ...
    def can(self) -> set[Feature]: ...
    def send(self, file: Path) -> str: ...
    def start(self, name: str, word: str) -> None: ...
    def pause(self) -> None: ...
    def go_on(self) -> None: ...
    def stop(self) -> None: ...
    def light(self, on: bool) -> None: ...


@runtime_checkable
class Profiled(Protocol):
    """Extra operations for an adapter with an installed profile library."""

    def configure(self, *, filament_profile: str | None, plate_type: str | None, colour: str | None, arranged: bool) -> None: ...
    def filaments(self, model: str) -> list[dict[str, Any]]: ...
    def revision(self, model: str, material: str) -> str: ...
    def nozzle(self, model: str) -> float: ...
    def volume(self, model: str) -> list[float]: ...
    def exclusions(self, model: str) -> list[tuple[float, float, float, float]]: ...

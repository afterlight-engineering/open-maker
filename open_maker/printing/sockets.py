"""The operations shared by local engines and slicer plugins."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, Protocol, TypedDict

from ..engine.errors import MakerError

if TYPE_CHECKING:
    from pathlib import Path

    from ..printers.printer import Printer

Use = Literal["looks", "every_day", "strong"]


class Unseen(MakerError):
    def __init__(self) -> None:
        super().__init__(503, "slicer_unseen", "I can't see the slicer. Try opening it again.")


def bad_answer() -> MakerError:
    return MakerError(502, "printing_plugin_answer", "The slicer didn't give the expected answer.")


class Slice(TypedDict):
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

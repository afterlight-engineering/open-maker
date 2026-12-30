"""Draws a design. This file is all that the rest of Open Maker knows about how that is done.

An engine takes a program and its sizes, and gives back a :class:`Drawing`, or raises a ``MakerError`` in words that a
person and an AI can act on. It knows nothing of AIs, pages or folders, and nobody who asks it for a drawing knows which
engine it is. There is one so far, :mod:`native`: build123d in a box that macOS locks.

Whatever an engine runs, it runs inside a locked box. One that has no box on this computer says so in ``why_not`` and
draws nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol

from .stl import Triangle

if TYPE_CHECKING:
    from ..edits import Edit
    from ..parts.named import Part


MEMORY_BYTES = 2 * 1024**3


class Drawing(NamedTuple):
    program: str
    schema: dict[str, dict[str, float | str]]  # the sizes that a person may change: value, min, max, step, label, optional kind
    sizes: dict[str, float]  # the values it was drawn with
    triangles: list[Triangle]  # one closed solid, or several parts one after the other, in millimetres, Z up
    stl: bytes
    notes: tuple[str, ...]  # what the engine did differently from what was asked
    parts: tuple[Part, ...] = ()  # only when the program names several. Each is a closed solid of its own
    edits: tuple[Edit, ...] = ()  # what was changed by hand after the program (`open_maker/edits`). It is in the shape already
    peak_bytes: int = 0  # largest worker sample, zero if unavailable. Never part of the saved design.


class Rough(NamedTuple):
    """What is on the screen while somebody moves a slider."""

    triangles: list[Triangle]
    parts: list[dict[str, Any]] = []  # noqa: RUF012 - nobody changes it. What the program says of its parts, as ``parts/named.py`` reads it


def never() -> bool:
    return False


class Engine(Protocol):
    id: str

    @property
    def at_work(self) -> bool: ...

    def why_not(self) -> str | None:
        """Why it can't draw on this computer, or ``None`` when it can."""

    def draw(self, program: Any, sizes: Any = None, stopped: Callable[[], bool] = never, edits: Sequence[Edit] = ()) -> Drawing:
        """``sizes``: only those that differ from the program's own. ``stopped`` is asked again and again while it draws.
        ``edits``: what was changed by hand, and comes after the program."""
        ...

    def step(self, program: Any, sizes: Any, name: str, edits: Sequence[Edit] = ()) -> bytes:
        """The same shape once more, as a STEP file. ``name`` stands in it, in plain letters."""
        ...

    def rough(self, program: Any, sizes: dict[str, Any], newer: Callable[[], bool] = never, edits: Sequence[Edit] = ()) -> Rough | None:
        """The same shape sooner and less finely, while somebody moves a slider. It is looked at and never kept.

        ``newer``: whether other sizes are wanted by now. Then it may give up, and says so with ``None``.
        """

    def next_size(self, drawing: Drawing) -> None:
        """After a slider release, prepare imports for another size without sharing the drawing."""
        ...

    def soon(self) -> None:
        """Somebody is about to draw. A chance to get ready; it may do nothing."""

    def close(self) -> None:
        """End whatever is still running."""

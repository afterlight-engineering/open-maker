"""Draws a design. This file is all that the rest of Open Maker knows about how that is done.

An engine takes a program and its sizes, and gives back a :class:`Drawing`, or raises a ``MakerError`` in words that a
person and an AI can act on. It knows nothing of AIs, pages or folders, and nobody who asks it for a drawing knows which
engine it is. There is one so far, :mod:`native`: build123d in a box that macOS locks.

Whatever an engine runs, it runs inside a locked box. One that has no box on this computer says so in ``why_not`` and
draws nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol

from .stl import Triangle

if TYPE_CHECKING:
    from ..parts.named import Part


class Drawing(NamedTuple):
    program: str
    schema: dict[str, dict[str, float | str]]  # the sizes that a person may change: value, min, max, step, label
    sizes: dict[str, float]  # the values it was drawn with
    triangles: list[Triangle]  # one closed solid, or several parts one after the other, in millimetres, Z up
    stl: bytes
    notes: tuple[str, ...]  # what the engine did differently from what was asked
    parts: tuple[Part, ...] = ()  # only when the program names several. Each is a closed solid of its own
    bought: tuple[Part, ...] = ()  # what one buys and puts in, where it goes. Shown with it, and in nothing that is printed, checked or measured


class Rough(NamedTuple):
    """What is on the screen while somebody moves a slider."""

    triangles: list[Triangle]
    parts: list[dict[str, Any]] = []  # noqa: RUF012 - nobody changes it. What the program says of its parts, as ``parts/named.py`` reads it


def never() -> bool:
    return False


class Engine(Protocol):
    id: str
    # How bright one of My lithophanes is in a panel's window, set by whoever keeps them (``Native.photos``)
    photos: Callable[[str, Any], Any] | None

    @property
    def at_work(self) -> bool: ...

    def why_not(self) -> str | None:
        """Why it can't draw on this computer, or ``None`` when it can."""

    def draw(self, program: Any, sizes: Any = None, stopped: Callable[[], bool] = never) -> Drawing:
        """``sizes``: only those that differ from the program's own. ``stopped`` is asked again and again while it draws."""

    def step(self, program: Any, sizes: Any, name: str) -> bytes:
        """The same shape once more, as a STEP file. ``name`` stands in it, in plain letters."""

    def rough(self, program: Any, sizes: dict[str, Any], newer: Callable[[], bool] = never) -> Rough | None:
        """The same shape sooner and less finely, while somebody moves a slider. It is looked at and never kept.

        ``newer``: whether other sizes are wanted by now. Then it may give up, and says so with ``None``.
        """

    def picture_of_choice(self, program: Any, sizes: Any, choice: str, at: int, colours: dict[str, str] | None = None) -> bytes | None:
        """A small PNG of the parts that choice ``at`` of the picker ``choice`` brings, from the drawing of all parts, each part in
        its colour: chosen in ``colours`` (by name, as "#8b97a3", and "" for the rest of the design), or as its program says. Without ``colours`` all is clay. ``None`` when it brings none."""

    def soon(self) -> None:
        """Somebody is about to draw. A chance to get ready; it may do nothing."""

    def close(self) -> None:
        """End whatever is still running."""

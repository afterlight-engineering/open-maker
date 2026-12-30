"""A spot on the design that somebody pressed or drew a box around, and what a picture is on its way to an AI."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

from .engine import picture
from .engine.errors import MakerError
from .engine.geometry import is_number
from .engine.stl import Triangle

FACINGS = {"top": "+Z", "bottom": "-Z", "right": "+X", "left": "-X", "back": "+Y", "front": "-Y"}
MAX_WHAT = 240  # letters


@dataclass(frozen=True)
class Picture:
    media_type: str
    data: str  # base64, and only the picture: where and when it was taken is gone


@dataclass(frozen=True)
class Spot:
    low: tuple[float, float, float]
    high: tuple[float, float, float]
    facing: str
    what: str = ""  # the edge, the hole or the face that was pressed, as the page found it in the mesh

    def in_words(self, larger: float = 1.0) -> str:
        """``larger``: how much Size makes of what the program draws."""

        spans = ", ".join(f"{axis} from {a / larger:g} to {b / larger:g}" for axis, a, b in zip("xyz", self.low, self.high, strict=True))
        looks = f" Its surface faces {self.facing}." if self.facing in FACINGS else ""
        did = f"They pressed one part of the design, and it is this one: {self.what}. It lies in {spans}" if self.what else f"They drew a box around one spot of the design: {spans}"
        return f"{did} (mm, in the program's own coordinates).{looks} Their message is about this spot."

    def shown_on(self, triangles: list[Triangle]) -> Picture:
        return Picture("image/png", base64.b64encode(picture.marked_png(triangles, self.low, self.high, self.facing)).decode("ascii"))


def spot(raw: Any) -> Spot | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise _odd("The spot did not arrive whole. Draw the box again.")
    low, high = _corner(raw.get("min")), _corner(raw.get("max"))
    if any(a > b for a, b in zip(low, high, strict=True)):
        raise _odd("The spot did not arrive whole. Draw the box again.")
    facing, what = raw.get("facing"), raw.get("what")
    return Spot(low, high, facing if isinstance(facing, str) and facing in FACINGS else "mixed", " ".join(what.split())[:MAX_WHAT] if isinstance(what, str) else "")


def _corner(raw: Any) -> tuple[float, float, float]:
    if not isinstance(raw, list) or len(raw) != 3 or not all(is_number(value) and abs(value) < 10_000 for value in raw):
        raise _odd("The spot did not arrive whole. Draw the box again.")
    return float(raw[0]), float(raw[1]), float(raw[2])


def _odd(message: str) -> MakerError:
    return MakerError(422, "bad_message", message)

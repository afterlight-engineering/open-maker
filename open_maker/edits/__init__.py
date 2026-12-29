"""What somebody changed by hand on a finished design, after its program and its sizes, and without asking an AI.

So far that is one thing: all of it larger or smaller, by the slider called *Size*. ``version.json`` holds it as plain data, in a
list that has no entry while the design is as its program draws it:

    {"id": 1, "kind": "scale", "part": "", "at": [0, 0, 0], "normal": [0, 0, 1], "face": [], "numbers": {"percent": 150}, "word": ""}

Here it is held against its limits, whether it comes from the page or from a file. It never becomes code. Our own function
(:mod:`shape`) carries it out, in the locked box, after ``build(p)``. So whatever is made of a version afterwards has that size:
its files, its picture, its checks and its joints.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from ..engine.errors import MakerError
from ..engine.geometry import is_number

if TYPE_CHECKING:
    from ..designs import Version

# Goes into the box as text, together with the edits: nothing of Open Maker's own files can be read in there.
SHAPE = Path(__file__).with_name("shape.py")


class Limit(NamedTuple):
    low: float
    high: float
    says: str


# The page knows the same numbers from web/src/byhand/limits.json. A test compares the two.
LIMITS: dict[str, dict[str, Limit]] = {"scale": {"percent": Limit(5, 2000, "The size")}}


@dataclass(frozen=True)
class Edit:
    id: int
    kind: str
    numbers: dict[str, float]

    def as_data(self) -> dict[str, Any]:
        """All of it has no place and no part, so those are always the same."""

        return {"id": self.id, "kind": self.kind, "part": "", "at": [0.0, 0.0, 0.0], "normal": [0.0, 0.0, 1.0], "face": [], "numbers": self.numbers, "word": ""}


# From the page and from files


def edit(raw: Any, number: int) -> Edit:
    """One edit as the page sends it, or a refusal in plain words."""

    kind = raw.get("kind") if isinstance(raw, dict) else None
    if not isinstance(kind, str) or kind not in LIMITS:
        raise _odd("Open Maker knows no such change.")
    numbers = raw.get("numbers")
    if not isinstance(numbers, dict) or set(numbers) != set(LIMITS[kind]):
        raise _odd("Give every number that belongs to it.")
    for name, limit in LIMITS[kind].items():
        if not is_number(numbers[name]) or not limit.low <= numbers[name] <= limit.high:
            raise _odd(f"{limit.says} goes from {limit.low:g} to {limit.high:g} %.")
    return Edit(number, kind, {name: round(float(numbers[name]), 6) for name in LIMITS[kind]})


def kept(raw: Any) -> list[Edit]:
    """From the file of a version. An older one has none, and what is not an edit is left out."""

    for one in raw if isinstance(raw, list) else []:
        try:
            return listed([one])
        except MakerError:
            continue
    return []


def listed(raw: Any) -> list[Edit]:
    """The whole list as the page sends it. There nothing is left out without a word."""

    if not isinstance(raw, list) or len(raw) > 1 or not all(isinstance(one, dict) and type(one.get("id")) is int and one["id"] > 0 for one in raw):
        raise _odd("Open Maker knows no such change.")
    return [one for one in (edit(one, one["id"]) for one in raw) if one.numbers["percent"] != 100]


def wanted(before: Version, given: dict[str, Any]) -> list[Edit]:
    """The list as it shall be. Who says nothing about it leaves it as it is."""

    return listed(given["edits"]) if "edits" in given else list(before.edits)


def data(edits: Iterable[Edit]) -> list[dict[str, Any]]:
    return [one.as_data() for one in edits]


def job(edits: Sequence[Edit]) -> dict[str, Any]:
    """What goes into the box for them."""

    return {"edits": data(edits), "by_hand": SHAPE.read_text(encoding="utf-8")} if edits else {}


def percent(edits: Iterable[Edit]) -> float:
    return next((one.numbers["percent"] for one in edits if one.kind == "scale"), 100.0)


# What it is called


def why(before: Sequence[Edit], after: Sequence[Edit]) -> list[str]:
    """For the list of versions."""

    return [f"Size {percent(before):g} to {percent(after):g} %"] if percent(before) != percent(after) else []


def for_the_ai(edits: Sequence[Edit]) -> str:
    """So that it doesn't make larger what somebody made larger already."""

    if percent(edits) == 100:
        return ""
    by = f"{percent(edits) / 100:g}"
    return f"Size is at {percent(edits):g} %: the person set that, and Open Maker does it after your program. All that you draw comes out {by} times as large, and size_mm is measured after that. Never draw it larger or smaller for that. To make something a certain size in the hand, such as a hole for a phone, divide it by {by}."


def _odd(message: str) -> MakerError:
    return MakerError(422, "bad_edit", message)

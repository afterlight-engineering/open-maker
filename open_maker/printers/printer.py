"""One printer is its name and how wide, deep and high it prints. Only names on our list are used, and any other one is “your printer”."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from ..engine.errors import MakerError
from ..words import understood

if TYPE_CHECKING:
    from ..designs import Design
    from ..settings import Settings

Printer = dict[str, Any]
Size = tuple[float, float, float]
LIST = Path(__file__).with_name("printers.json")
SMALLEST, LARGEST = 20, 3000  # mm, for each side


class Room(NamedTuple):
    """What a design is measured against, and how to name it in a sentence."""

    size: Size
    says: str


def in_mm(size: Any) -> str:
    return " × ".join(f"{side:g}" for side in size) + " mm"


USUAL = Room((256.0, 256.0, 256.0), "a printer of 256 × 256 × 256 mm")  # as long as nobody has chosen one


def room(one: Printer | None) -> Room:
    if one is None:
        return USUAL
    name = one["name"]
    called = f"{'an' if name[0] in 'AEIOU' else 'a'} {name}" if name else "your printer"
    return Room(tuple(map(float, one["size"])), f"{called} with room for {in_mm(one['size'])}")  # type: ignore[arg-type]


def for_the_ai(one: Printer) -> str:
    return f"(Their printer has room for {in_mm(one['size'])}, wide, deep and high. No part may be larger.)"


@lru_cache(maxsize=1)
def listed() -> dict[str, Printer]:
    """All that are on the list, by maker and name, each also with the page that its size is from. Read when somebody first asks."""

    makers = understood(LIST.read_text(encoding="utf-8"))["makers"]
    return {name: {"name": name, "size": one["size"], "from": one["from"]} for maker in makers for one in maker["printers"] if (name := f"{maker['name']} {one['name']}")}


def sound(value: Any) -> Printer | None:
    """What stands in a file may have been written by anybody. This is what can be used of it, or nothing.

    A name counts only when it is on our list, because the AI reads it, too. And then no side is larger than the maker says.
    """

    size = value.get("size") if isinstance(value, dict) else None
    if not isinstance(size, list) or len(size) != 3 or not all(type(side) in (int, float) and SMALLEST <= side <= LARGEST for side in size):
        return None
    name = value.get("name")
    known = listed().get(name) if isinstance(name, str) else None
    size = [round(side, 1) for side in size]
    return {"name": known["name"], "size": [min(sides) for sides in zip(size, known["size"], strict=True)]} if known else {"name": "", "size": size}


# Which one somebody chose. It stands in the settings, also that of a single design: the folder of a design may come from a stranger.


def about(settings: Settings) -> dict[str, Any]:
    """For the page: the one for all designs, and those of designs that have another one, by their ids."""

    return {"printer": sound(settings.get("printer")), "own_printers": _own(settings.get("own_printers"))}


def _own(kept: Any) -> dict[str, Printer]:
    return {design: one for design, given in kept.items() if (one := sound(given))} if isinstance(kept, dict) else {}


def chosen(settings: Settings, design: Design | None = None) -> Printer | None:
    known = about(settings)
    return (known["own_printers"].get(design.id) if design else None) or known["printer"]


def choose(settings: Settings, one: Printer | None, design: Design | None = None) -> None:
    if design is None:
        return settings.set(printer=one)
    return settings.change("own_printers", lambda kept: {id_: its for id_, its in {**_own(kept), design.id: one}.items() if its} or None)


def wanted(given: dict[str, Any]) -> Printer | None:
    """What somebody chose on the page: one from the list by its ``name``, another one by its ``size``, or ``none``."""

    if given.get("none") is True:
        return None
    if given.get("size") is None:
        one = sound(listed().get(given["name"])) if isinstance(given.get("name"), str) else None
        if one is None:
            raise MakerError(404, "unknown_printer", "This printer is not on the list. Give its three sizes instead.")
        return one
    if (own := sound(given)) is None:
        raise MakerError(422, "bad_size", f"Give three sizes in millimetres, each from {SMALLEST} to {LARGEST}: how wide, how deep and how high it prints.")
    return own

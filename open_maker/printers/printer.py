"""A printer has a name, a build volume and a kind: filament or resin."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

from .. import hosted
from ..engine.errors import MakerError
from ..words import understood

if TYPE_CHECKING:
    from ..designs import Design
    from ..printing.slicers.bambu import InstalledSlicer
    from ..settings import Settings

Printer = dict[str, Any]
Profiles = dict[str, dict[str, Printer]]
Size = tuple[float, float, float]
Kind = Literal["filament", "resin"]
LIST = Path(__file__).with_name("printers.json")
SMALLEST, LARGEST = 20, 3000  # mm, for each side


class Room(NamedTuple):
    """What a design is measured against, and how to name it in a sentence."""

    size: Size
    says: str
    kind: Kind = "filament"


def in_mm(size: Any) -> str:
    return " × ".join(f"{side:g}" for side in size) + " mm"


USUAL = Room((256.0, 256.0, 256.0), "a printer of 256 × 256 × 256 mm")  # as long as nobody has chosen one


def _kind(value: object) -> Kind:
    return "resin" if value == "resin" else "filament"


def room(one: Printer | None) -> Room:
    if one is None:
        return USUAL
    name = one["name"] if one["name"] in listed() else ""  # Only shipped names can reach the AI.
    called = f"{'an' if name[0] in 'AEIOU' else 'a'} {name}" if name else "your printer"
    size = tuple(map(float, one["size"]))
    return Room(size, f"{called} with room for {in_mm(size)}", _kind(one.get("kind")))  # type: ignore[arg-type]


def for_the_ai(one: Printer) -> str:
    return f"(Their printer has room for {in_mm(one['size'])}, wide, deep and high. No part may be larger.)"


@lru_cache(maxsize=1)
def listed() -> dict[str, Printer]:
    """All that are on the list, by maker and name, each also with the page that its size is from. Read when somebody first asks."""

    makers = understood(LIST.read_text(encoding="utf-8"))["makers"]
    return {
        name: {"name": name, "size": one["size"], "kind": _kind(one.get("kind")), "from": one["from"]}
        for maker in makers for one in maker["printers"] if (name := f"{maker['name']} {one['name']}")
    }


def native(source: str) -> tuple[InstalledSlicer | None, list[Printer]]:
    """The page supplies only an engine name. Its installation supplies both profiles and pictures."""

    if hosted.on() or source not in ("OrcaSlicer", "Bambu Studio"):
        return None, []
    # Slicer discovery itself imports the printer settings reader.
    from ..printing import slicers
    from ..printing.slicers import catalog

    try:
        engine = slicers.installed().get(source)
        if engine:
            return engine, catalog.rows(engine)
    except MakerError as exc:
        # Treat an unverified installation like an unavailable one. Other
        # printers and the person's saved choices must remain usable.
        if exc.code != "slicer_signature":
            raise
    except OSError:
        pass
    return None, []


def sound(value: Any, profiles: Profiles | None = None) -> Printer | None:
    """What stands in a file may have been written by anybody. This is what can be used of it, or nothing.

    The shipped list gives a maximum size. A native choice must match its slicer exactly.
    """

    size = value.get("size") if isinstance(value, dict) else None
    if not isinstance(size, list) or len(size) != 3 or not all(type(side) in (int, float) and SMALLEST <= side <= LARGEST for side in size):
        return None
    name = value.get("name")
    if "slicer" in value:
        # Settings can be edited elsewhere. Trust only an exact installed profile, never a saved label or size alone.
        source = value["slicer"]
        if not isinstance(source, str) or not isinstance(name, str) or value.get("kind") != "filament":
            return None
        if profiles is None:
            profiles = {}
        if source not in profiles:
            _, rows = native(source)
            profiles[source] = {row["name"]: row for row in rows if not row.get("unavailable")}
        row = profiles[source].get(name)
        if row and row["size"] == value["size"]:
            return {"size": list(row["size"]), "name": row["name"], "kind": "filament", "slicer": source}
        return None
    known = listed().get(name) if isinstance(name, str) else None
    if known is None:
        return {"name": "", "size": [round(side, 1) for side in size], "kind": _kind(value.get("kind"))}
    # The catalogue gives the kind and the largest size. Keep the Saturn's two decimal places.
    size = [min(round(side, 2), most) for side, most in zip(size, known["size"], strict=True)]
    return {"name": known["name"], "size": size, "kind": known["kind"]}


# Which one somebody chose. It stands in the settings, also that of a single design: the folder of a design may come from a stranger.


def about(settings: Settings) -> dict[str, Any]:
    """For the page: the one for all designs, and those of designs that have another one, by their ids."""

    settings.again()
    profiles: Profiles = {}  # One lookup per slicer, however many designs use it.
    return {"printer": sound(settings.get("printer"), profiles), "own_printers": _own(settings.get("own_printers"), profiles)}


def _own(kept: Any, profiles: Profiles) -> dict[str, Printer]:
    return {design: one for design, given in kept.items() if (one := sound(given, profiles))} if isinstance(kept, dict) else {}


def chosen(settings: Settings, design: Design | None = None, *, for_slice: bool = False) -> Printer | None:
    settings.again()
    overrides = settings.get("own_printers")
    if design and isinstance(overrides, dict) and design.id in overrides:
        own = sound(overrides[design.id])
        # A missing profile must never redirect a slice or its downloads to the workshop printer.
        if own or for_slice:
            return own
    return sound(settings.get("printer"))


def choose(settings: Settings, one: Printer | None, design: Design | None = None) -> None:
    if design is None:
        return settings.set(printer=one)

    def update(kept: Any) -> dict[str, Any] | None:
        # A missing slicer hides its profiles until it returns. Keep other designs' choices intact.
        overrides = dict(kept) if isinstance(kept, dict) else {}
        if one is None:
            overrides.pop(design.id, None)
        else:
            overrides[design.id] = one
        return overrides or None

    settings.change("own_printers", update)


def wanted(given: dict[str, Any]) -> Printer | None:
    """What somebody chose on the page: one from the list by its ``name``, another one by its ``size``, or ``none``."""

    if given.get("none") is True:
        return None
    if "slicer" in given:
        if (one := sound(given)) is None:
            raise MakerError(404, "unknown_printer", "Choose a printer from this slicer’s list.")
        return one
    if given.get("size") is None:
        one = sound(listed().get(given["name"])) if isinstance(given.get("name"), str) else None
        if one is None:
            raise MakerError(404, "unknown_printer", "This printer is not on the list. Give its three sizes instead.")
        return one
    if (own := sound(given)) is None:
        raise MakerError(422, "bad_size", f"Give three sizes in millimetres, each from {SMALLEST} to {LARGEST}: how wide, how deep and how high it prints.")
    return own

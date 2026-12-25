"""What a design says about its parts. It comes out of the locked box or out of a file, so nothing of it is believed unread."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple

import numpy as np

from .. import relief
from ..engine.errors import MakerError
from ..engine.geometry import is_number, size_mm, viewer_mesh
from ..engine.stl import Triangle
from ..filaments.filament import COLOURS
from . import printing

MOST = 12
# What a program may draw at once when choices pick which of its parts are shown. A lamp with a holder or a stand of five kinds on
# each side has a dozen parts that are never shown together. Of those that are shown, there may be MOST.
ALL = 32
LONGEST_NAME = 40
LONGEST_BOUGHT = 80
_SIX_DIGITS = re.compile(r"#?[0-9a-fA-F]{6}\Z")
FARTHEST_MM = 1000.0
# A side of a part, and the way out of there. An AI may write either word.
WAYS: dict[str, tuple[int, int, int]] = {"up": (0, 0, 1), "down": (0, 0, -1), "left": (-1, 0, 0), "right": (1, 0, 0), "front": (0, -1, 0), "back": (0, 1, 0)}
# A fit that is meant otherwise than a lid: pressed in, or slid in without play. The air on every side that each means (parts/fit.py).
FITS = ("press", "slide")
SIDES = {"bottom": "down", "top": "up", "left": "left", "right": "right", "front": "front", "back": "back"}
# A way may also slant, as a peg that goes into the side of a curved lamp: ``{"along": [0.95, 0.31, 0], "by": 40}``. Then it is
# kept as three numbers of length 1. One that is no slant at all is the word for it, so that x, y and z stay as they were.
Way = str | tuple[float, float, float]


class Part(NamedTuple):
    name: str
    triangles: list[Triangle]  # where it sits when everything is put together
    lies_on: str = "bottom"  # the side of it that lies on the bed: one of SIDES
    opens: dict[str, Any] | None = None  # {"to": "up", "by": 40.0}, {"along": [x, y, z], "by": 40.0} or {"turn": 110.0, "round": [[x, y, z], [x, y, z]]}
    on: str | None = None  # the part that carries it: when that one moves, this one goes along
    bends: dict[str, Any] | None = None  # {"label": "Arm", "round": [[x, y, z], [x, y, z]], "from": -30.0, "to": 80.0, "at": 10.0}, in degrees from how it is drawn
    printing: dict[str, Any] | None = None  # how it is printed, where that differs from the design's PRINT: {"walls": 8, "infill": 100} (printing.py)
    group: str | None = None  # where it stands in the list of parts, like "Left side". Only the list knows it
    fit: str | None = None  # how it is meant to sit in the part that carries it: one of FITS, or the usual 0.2 to 0.4 mm
    bought: str | None = None  # what one buys, like "Battery LED puck light, 71 mm". It is shown, and never printed
    colour: dict[str, str] | None = None  # {"name": "White", "hex": "#f3f1ea"}: what the program would print it in, when the person hasn't chosen
    relief: dict[str, Any] | None = None  # where a photo's panel stands, when a photo may go into it (relief.py)
    seam: int = 0  # its first triangles, where a slicer puts its seam: the end of a lithophane that goes into the slot (relief.py)
    locked: str | None = None  # why its colour is the one the program gives, whatever the person chooses: "Light comes through white only"
    label: str | None = None  # a shorter name for the list, like "MagSafe stand" in the group "Left side". The name stays the one everything else knows


def read(said: Any, triangles: int, most: int = MOST) -> list[dict[str, Any]]:
    """The names of the parts, how many of the triangles belong to each, on which side it lies and how it opens."""

    if not isinstance(said, list) or not 1 <= len(said) <= most or not all(isinstance(one, dict) for one in said):
        raise _odd(f"A design has 1 to {most} parts.")
    found: list[dict[str, Any]] = []
    for one in said:
        name, count = one.get("name"), one.get("triangles")
        name = _word(name)
        if not 1 <= len(name) <= LONGEST_NAME:
            raise _odd(f"Each part needs a name of 1 to {LONGEST_NAME} letters.")
        if any(name.casefold() == other["name"].casefold() for other in found):
            raise _odd(f"Two parts are called “{name}”. Give each its own name.")
        if type(count) is not int or count < 1:
            raise _odd(f"The part “{name}” is empty.")
        found.append({"name": name, "triangles": count, "lies_on": _side(name, one.get("lies_on")), "opens": _opens(name, one.get("opens")), "on": one.get("on"), "bends": _bends(name, one.get("bends")), "when": _when(name, one.get("when")), "group": _group(name, one.get("group")), "label": _label(name, one.get("label")), "fit": _fit(name, one.get("fit")), "bought": _bought(name, one.get("bought")), "colour": _colour(name, one.get("colour")), "relief": _relief(name, one.get("relief")), "seam": _seam(name, one.get("seam"), count), "printing": printing.read(one.get("print", one.get("printing")), f"“{name}”: print"), "locked": _locked(name, one.get("locked"))})
        if found[-1]["opens"] and found[-1]["bends"]:
            raise _odd(f"“{name}” either opens or bends. Say only one of both.")
        if found[-1]["bought"] and (found[-1]["bends"] or found[-1]["fit"]):
            raise _odd(f"“{name}” is bought, so it neither bends nor has a fit. Say those of the printed part that holds it.")
        if found[-1]["bought"] and found[-1]["opens"] and "turn" in found[-1]["opens"]:
            raise _odd(f"“{name}” is bought, so it goes in along a direction, like {{\"up\": 40}}, and doesn't turn.")
        if found[-1]["bought"] and found[-1]["relief"]:
            raise _odd(f"“{name}” is bought, so no photo goes into it. Say relief of the printed panel.")
        if found[-1]["bought"] and found[-1]["printing"]:
            raise _odd(f"“{name}” is bought, so it isn't printed. Say print of the printed parts.")
        if found[-1]["locked"] and not found[-1]["colour"]:
            raise _odd(f"“{name}”: locked keeps the colour that the program gives it, so it needs a colour, too.")
        if found[-1]["bought"] and found[-1]["locked"]:
            raise _odd(f"“{name}” is bought, so it has no filament to keep. Its colour only shows what it looks like.")
    _carried(found)
    if sum(one["triangles"] for one in found) != triangles:
        raise _odd("The parts don't add up to the whole design.")
    return found


def _carried(found: list[dict[str, Any]]) -> None:
    """Each ``on`` is the name of another part, and nothing carries itself in the end."""

    names = {one["name"].casefold(): one["name"] for one in found}
    for one in found:
        if one["on"] is not None:
            one["on"], own = names.get(_word(one["on"]).casefold()), one["name"]
            if one["on"] in (None, own):
                raise _odd(f"“{own}”: on has to be the name of another part, the one that carries it.")
    under = {one["name"]: one["on"] for one in found}
    for name in under:
        at: str | None = name
        for _ in under:
            at = under[at] if at else None
        if at:
            raise _odd(f"“{name}” is carried by a part that it carries itself.")


def _side(name: str, said: Any) -> str:
    if said is None:
        return "bottom"
    side = {"up": "top", "down": "bottom"}.get(said, said) if isinstance(said, str) else None
    if side not in SIDES:
        raise _odd(f"“{name}”: lies_on has to be one of {', '.join(SIDES)}.")
    return side


def _opens(name: str, said: Any) -> dict[str, Any] | None:
    if said is None:
        return None
    if isinstance(said, dict) and set(said) == {"to", "by"}:  # as it is kept
        said = {said["to"]: said["by"]} if isinstance(said["to"], str) else None
    if isinstance(said, dict) and set(said) == {"turn", "round"}:
        turn = said["turn"]
        if not is_number(turn) or not 1 <= abs(turn) <= 270:
            raise _odd(f"“{name}”: turn is how far it opens, in degrees from 1 to 270.")
        return {"turn": abs(float(turn)), "round": _edge(name, said["round"])}
    found = way_of(said)
    if found and found[1] > 0:
        return toward(*found, "to")
    raise _odd(f"“{name}”: opens has to be a direction with millimetres, like {{\"up\": 40}} or {{\"along\": [0.95, 0.31, 0], \"by\": 40}}, or {{\"turn\": 110, \"round\": [(x, y, z), (x, y, z)]}} with two points on the edge that it turns on. The directions are {', '.join(WAYS)}.")


def way_of(said: Any) -> tuple[Way, float] | None:
    """``{"up": 40}`` or ``{"along": [x, y, z], "by": 40}``: a way and how many millimetres, or ``None`` if it is neither."""

    if isinstance(said, dict) and set(said) == {"along", "by"}:
        along, by = said["along"], said["by"]
        if isinstance(along, (list, tuple)) and len(along) == 3 and all(is_number(at) and abs(at) <= 1e6 for at in along) and is_number(by) and 0 <= by <= FARTHEST_MM:
            length = sum(float(at) ** 2 for at in along) ** 0.5
            if length > 1e-6:
                unit = tuple(round(float(at) / length, 6) + 0.0 for at in along)
                plain = next((word for word, step in WAYS.items() if step == unit), None)
                return plain or unit, float(by)  # type: ignore[return-value]
        return None
    if isinstance(said, dict) and len(said) == 1:
        way, by = next(iter(said.items()))
        way = SIDES.get(way, way) if isinstance(way, str) else None
        if way in WAYS and is_number(by) and 0 <= by <= FARTHEST_MM:
            return way, float(by)
    return None


def toward(way: Way, by: float, word: str | None = None) -> dict[str, Any]:
    """How a way is written down: ``{"up": 40.0}``, or with ``word`` ``{"to": "up", "by": 40.0}``. A slant is ``{"along": [x, y, z], "by": 40.0}``."""

    if not isinstance(way, str):
        return {"along": list(way), "by": by}
    return {"to": way, "by": by} if word else {way: by}


def vector(way: Way) -> tuple[float, float, float]:
    return WAYS[way] if isinstance(way, str) else way  # type: ignore[return-value]


def said_as(way: Way) -> str:
    """A way in words, for a sentence."""

    return way if isinstance(way, str) else "along ({:g}, {:g}, {:g})".format(*way)


def towards(said: Mapping[str, Any]) -> tuple[Way, float]:
    """The way and the millimetres of a ``from`` or an ``opens`` as :func:`toward` wrote it."""

    if "along" in said:
        return tuple(said["along"]), float(said["by"])  # type: ignore[return-value]
    if "to" in said:
        return said["to"], float(said["by"])
    (way, by), *_ = said.items()
    return way, float(by)


def _edge(name: str, said: Any) -> list[list[float]]:
    if not isinstance(said, list) or len(said) != 2 or not all(isinstance(end, list) and len(end) == 3 and all(is_number(at) and abs(at) < 10 * FARTHEST_MM for at in end) for end in said) or said[0] == said[1]:
        raise _odd(f"“{name}”: round is the edge it turns on, as two different points (x, y, z) on it.")
    return [[float(at) for at in end] for end in said]


def _bends(name: str, said: Any) -> dict[str, Any] | None:
    if said is None:
        return None
    if not isinstance(said, dict) or not {"round", "from", "to"} <= set(said) <= {"round", "from", "to", "at", "label"}:
        raise _odd(f"“{name}”: bends has to be {{\"round\": [(x, y, z), (x, y, z)], \"from\": -30, \"to\": 80}}: two points on the axis of the joint, and how far it goes both ways in degrees. \"at\" says how it stands at first, and \"label\" what one calls this joint.")
    low, high, at, label = said["from"], said["to"], said.get("at", 0), _word(said.get("label", name))
    if not all(map(is_number, (low, high, at))) or not -180 <= low <= 0 <= high <= 180 or high - low < 1 or not low <= at <= high:
        raise _odd(f"“{name}”: a joint bends from -180 to 180 degrees at most. 0 is how it is drawn, so 0 has to lie between from and to, and “at” as well.")
    if not 1 <= len(label) <= LONGEST_NAME:
        raise _odd(f"“{name}”: the label of a joint has 1 to {LONGEST_NAME} letters.")
    return {"label": label, "round": _edge(name, said["round"]), "from": float(low), "to": float(high), "at": float(at)}


def _fit(name: str, said: Any) -> str | None:
    if said is None or said in FITS:
        return said
    raise _odd(f"“{name}”: fit is “press” (up to 0.1 mm of air) or “slide” (0.1 to 0.2 mm), for how it sits in the part that carries it.")


def _bought(name: str, said: Any) -> str | None:
    """What one buys instead of printing it, in a few words that one can look for in a shop."""

    if said is None:
        return None
    what = _word(said)
    if not 1 <= len(what) <= LONGEST_BOUGHT:
        raise _odd(f"“{name}”: bought says what one buys, in 1 to {LONGEST_BOUGHT} letters, like \"Battery LED puck light, 71 mm\".")
    return what


def _colour(name: str, said: Any) -> dict[str, str] | None:
    """``"white"``, or six digits like ``"#f3f1ea"``: what the part is printed in until the person chooses. As it is kept, ``{"name": ..., "hex": ...}``."""

    if said is None:
        return None
    if isinstance(said, dict) and set(said) == {"name", "hex"} and isinstance(said["name"], str):  # as it is kept
        kept = _colour(name, said["hex"])
        return kept and {"name": _word(said["name"])[:LONGEST_NAME] or kept["name"], "hex": kept["hex"]}
    word = said.strip() if isinstance(said, str) else ""
    if _SIX_DIGITS.match(word):
        return {"name": f"#{word.removeprefix('#').lower()}", "hex": f"#{word.removeprefix('#').lower()}"}
    named = next((one for one in COLOURS if one.casefold() == word.casefold()), None)
    if named is None:
        raise _odd(f"“{name}”: colour is six digits like \"#f3f1ea\", or one of {', '.join(one.lower() for one in COLOURS)}.")
    return {"name": named, "hex": COLOURS[named]}


def _relief(name: str, said: Any) -> dict[str, Any] | None:
    """Where a photo's panel stands and how big it is, like ``{"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25}``.
    It takes the place of the part's shape when a photo is chosen for it (``"lithophane"`` in PARAMS)."""

    if said is None:
        return None
    try:
        relief.lithophane(said)
    except MakerError as exc:
        raise _odd(f"“{name}”: {exc}") from None
    return dict(said)


def _seam(name: str, said: Any, count: Any) -> int:
    if said is None or said == 0:
        return 0
    if type(said) is not int or not 0 < said <= (count if type(count) is int else 0):
        raise _odd(f"“{name}”: seam is how many of its first triangles are where the seam goes.")
    return said


def _locked(name: str, said: Any) -> str | None:
    """Why the person can't choose another filament for it, in words that the list of parts shows beside its filament."""

    if said is None or said is False:
        return None
    why = _word(said)
    if not 1 <= len(why) <= LONGEST_BOUGHT:
        raise _odd(f"“{name}”: locked says why its colour stays, in 1 to {LONGEST_BOUGHT} letters, like \"Light comes through white only\".")
    return why


def _label(name: str, said: Any) -> str | None:
    """What the list calls it, when its group already says the rest: "MagSafe stand" for "Left: MagSafe stand" in "Left side"."""

    if said is None:
        return None
    label = _word(said)
    if not 1 <= len(label) <= LONGEST_NAME:
        raise _odd(f"“{name}”: a label is a shorter name of 1 to {LONGEST_NAME} letters for the list, like \"MagSafe stand\".")
    return label


def _group(name: str, said: Any) -> str | None:
    if said is None:
        return None
    group = _word(said)
    if not 1 <= len(group) <= LONGEST_NAME:
        raise _odd(f"“{name}”: a group has a name of 1 to {LONGEST_NAME} letters, like \"Left side\".")
    return group


def _when(name: str, said: Any) -> dict[str, list[int]] | None:
    """``{"left": 2}`` or ``{"left": [4, 5], "size": 0}``: the choices that show this part. All of them have to hold."""

    if said is None:
        return None
    if isinstance(said, dict) and said and all(isinstance(key, str) for key in said):
        given = {key: one if isinstance(one, list) else [one] for key, one in said.items()}
        if all(ones and all(type(one) is int for one in ones) for ones in given.values()):
            return given
    raise _odd(f"“{name}”: when names the choices that show it, by their numbers, like {{\"left\": 2}} or {{\"left\": [4, 5]}}.")


def chosen(about: Sequence[dict[str, Any]], schema: Mapping[str, Mapping[str, Any]], sizes: Mapping[str, float]) -> list[bool]:
    """Which of the parts these choices show. A ``when`` may only name choices, and only choices that are there."""

    shown = []
    for one in about:
        for key, ones in (one.get("when") or {}).items():
            if "choices" not in schema.get(key, {}) or not all(0 <= value < len(schema[key]["choices"]) for value in ones):
                raise _odd(f"“{one['name']}”: when names “{key}”, which is not one of the choices in PARAMS, or a choice it doesn't have.")
        shown.append(all(int(sizes[key]) in ones for key, ones in (one.get("when") or {}).items()))
    if not any(shown):
        raise _odd("With these choices no part is shown. Each choice has to show at least one part.")
    if sum(shown) > MOST:
        raise _odd(f"A design has 1 to {MOST} parts." if not any(one.get("when") for one in about) else f"With these choices {sum(shown)} parts are shown. A design shows {MOST} at most.")
    return shown


def _word(said: Any) -> str:
    return " ".join("".join(letter if letter.isprintable() else " " for letter in said).split()) if isinstance(said, str) else ""


def divided(about: Iterable[dict[str, Any]], triangles: Sequence[Triangle]) -> tuple[Part, ...]:
    """The parts themselves. Their triangles stand in the whole design one part after the other."""

    parts, at = [], 0
    for one in about:
        parts.append(Part(one["name"], list(triangles[at : at + one["triangles"]]), one["lies_on"], one["opens"], one["on"], one["bends"], printing=one.get("printing"), group=one.get("group"), fit=one.get("fit"), bought=one.get("bought"), colour=one.get("colour"), relief=one.get("relief"), seam=one.get("seam") or 0, locked=one.get("locked"), label=one.get("label")))
        at += one["triangles"]
    return tuple(parts)


def kept(parts: Iterable[Part]) -> list[dict[str, Any]]:
    """The way ``version.json`` holds them and the page gets them. The triangles themselves are in ``part.stl``."""

    return [{"name": part.name, "triangles": len(part.triangles), "size_mm": size_mm(part.triangles), "lies_on": part.lies_on, "opens": part.opens, "on": part.on, "bends": part.bends, **({"group": part.group} if part.group else {}), **({"fit": part.fit} if part.fit else {}), **({"bought": part.bought} if part.bought else {}), **({"colour": part.colour} if part.colour else {}), **({"relief": part.relief} if part.relief else {}), **({"seam": part.seam} if part.seam else {}), **({"printing": part.printing} if part.printing else {}), **({"locked": part.locked} if part.locked else {}), **({"label": part.label} if part.label else {})} for part in parts]


def mesh(triangles: Sequence[Triangle], about: Sequence[dict[str, Any]]) -> dict[str, list[Any]]:
    """For the page: the whole design, and whose its triangles are. Two parts that touch have no corner in common there."""

    parts = of(about, triangles)
    found: dict[str, list[Any]] = {"vertices": [], "indices": [], "parts": list(about) if parts else []}
    for some in [part.triangles for part in parts] or [list(triangles)]:
        one, before = viewer_mesh(some), len(found["vertices"]) // 3
        found["vertices"].extend(one["vertices"])
        found["indices"].extend(corner + before for corner in one["indices"])
    return found


def with_bought(triangles: Sequence[Triangle], about: Sequence[dict[str, Any]], bought: Sequence[Part], whole: str) -> dict[str, list[Any]]:
    """:func:`mesh`, and what one buys after the printed parts, so that each of these keeps its number. ``whole``: the name of a design in one."""

    if not bought:
        return mesh(triangles, about)
    printed = list(about) if about else [{"name": whole, "triangles": len(triangles), "size_mm": size_mm(triangles), "lies_on": "bottom", "opens": None, "on": None, "bends": None}]
    return mesh([*triangles, *(triangle for part in bought for triangle in part.triangles)], [*printed, *kept(bought)])


def again(about: Any) -> list[dict[str, Any]]:
    """What :func:`kept` wrote into a file. If that is damaged, the design is still there, as a whole."""

    try:
        counts = [one["triangles"] for one in about]
        sizes = [one["size_mm"] for one in about]
        if not all(len(size) == 3 and all(map(is_number, size)) for size in sizes):
            return []
        return [{**one, "size_mm": size} for one, size in zip(read(about, sum(counts)), sizes, strict=True)] if len(about) > 1 or (len(about) == 1 and about[0].get("relief")) else []  # a lithophane alone is kept as a part too
    except (MakerError, KeyError, TypeError, ValueError):
        return []


def bought_again(about: Any, printed: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """What :func:`kept` wrote of the bought parts. ``on`` may name a printed part. Damaged, they are left out: the design is still there."""

    try:
        if not about:
            return []
        found = read([{**one, "on": None} for one in about], sum(one["triangles"] for one in about), ALL)
        names = {one["name"] for one in (*printed, *found)}
        sizes = [one["size_mm"] for one in about]
        if not all(one["bought"] for one in found) or not all(len(size) == 3 and all(map(is_number, size)) for size in sizes):
            return []
        return [{**one, "on": said["on"] if said.get("on") in names else None, "size_mm": size} for one, said, size in zip(found, about, sizes, strict=True)]
    except (MakerError, KeyError, TypeError, ValueError):
        return []


def posed(about: Iterable[dict[str, Any]], bent: Mapping[str, float]) -> list[dict[str, Any]]:
    """The same parts, their joints as somebody left them. ``bent``: the names of those that stand otherwise than the program says."""

    return [{**one, "bends": {**one["bends"], "at": bent[one["name"]]}} if one["bends"] and one["name"] in bent else one for one in about]


def left_so(parts: Iterable[Part], before: Iterable[dict[str, Any]], bent: Mapping[str, float]) -> dict[str, float]:
    """How the joints of a new drawing stand: as they were left before. Where its program says something new about one, that counts."""

    said = {one["name"]: one["bends"]["at"] for one in before if one["bends"]}
    return {
        part.name: min(part.bends["to"], max(part.bends["from"], float(bent[part.name])))
        for part in parts
        if part.bends and part.name in bent and part.bends["at"] == said.get(part.name) != bent[part.name]
    }


def of(about: Sequence[dict[str, Any]], triangles: Sequence[Triangle]) -> tuple[Part, ...]:
    """The parts of a version. None, when it is in one or when they don't fit to its mesh."""

    return divided(about, triangles) if about and sum(one["triangles"] for one in about) == len(triangles) else ()


def _odd(message: str) -> MakerError:
    return MakerError(422, "bad_parts", message)


STAND_IN_ABOVE = 20_000  # triangles: a photo's panel has up to a million, the plain one a few hundred


def measured_as(part: Part) -> Sequence[Triangle] | Any:
    """What stands for a part where it is measured how the parts move and go together: the part itself, or for a photo's
    panel the plain panel at its full thickness (``relief.envelope``). The photo lies inside that, so every way in and every
    fit is the same, and a million triangles are not looked at again and again. Only if the panel is still where it was drawn."""

    if not part.relief or len(part.triangles) <= STAND_IN_ABOVE:
        return part.triangles
    plain = relief.envelope(relief.lithophane(part.relief))
    low, high = plain.reshape(-1, 3).min(axis=0) - 0.5, plain.reshape(-1, 3).max(axis=0) + 0.5
    some = np.asarray(part.triangles[:: max(1, len(part.triangles) // 2000)], dtype=np.float64).reshape(-1, 3)
    return plain if bool(((some >= low) & (some <= high)).all()) else part.triangles

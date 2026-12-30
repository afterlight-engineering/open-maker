"""What a design says about its parts. It comes out of the locked box or out of a file, so nothing of it is believed unread."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple

from ..edits import Edit, percent
from ..engine.errors import MakerError
from ..engine.geometry import indexed_size, is_number, size_mm, viewer_mesh
from ..engine.stl import Triangle

LONGEST_NAME = 40
FARTHEST_MM = 1000.0
# A side of a part, and the way out of there. An AI may write either word.
WAYS: dict[str, tuple[int, int, int]] = {"up": (0, 0, 1), "down": (0, 0, -1), "left": (-1, 0, 0), "right": (1, 0, 0), "front": (0, -1, 0), "back": (0, 1, 0)}
SIDES = {"bottom": "down", "top": "up", "left": "left", "right": "right", "front": "front", "back": "back"}


class Part(NamedTuple):
    name: str
    triangles: list[Triangle]  # where it sits when everything is put together
    lies_on: str = "bottom"  # the side of it that lies on the bed: one of SIDES
    opens: dict[str, Any] | None = None  # {"to": "up", "by": 40.0} or {"turn": 110.0, "round": [[x, y, z], [x, y, z]]}
    on: str | None = None  # the part that carries it: when that one moves, this one goes along
    bends: dict[str, Any] | None = None  # {"label": "Arm", "round": [[x, y, z], [x, y, z]], "from": -30.0, "to": 80.0, "at": 10.0}, in degrees from how it is drawn


def read(said: Any, triangles: int, edits: Sequence[Edit] = ()) -> list[dict[str, Any]]:
    """The names of the parts, how many of the triangles belong to each, on which side it lies and how it opens."""

    if not isinstance(said, list) or not said or not all(isinstance(one, dict) for one in said):
        raise _odd("A design needs at least one part.")
    if len(said) > triangles:
        raise _odd("The parts don't add up to the whole design.")
    # The box and a saved version both give us the scaled distance. Check it
    # against the same original travel limit, using the validated Size edit.
    travel = FARTHEST_MM * (percent(edits) / 100)
    found: list[dict[str, Any]] = []
    names: dict[str, str] = {}
    for one in said:
        name, count = one.get("name"), one.get("triangles")
        name = _word(name)
        if not 1 <= len(name) <= LONGEST_NAME:
            raise _odd(f"Each part needs a name of 1 to {LONGEST_NAME} letters.")
        if name.casefold() in names:
            raise _odd(f"Two parts are called “{name}”. Give each its own name.")
        names[name.casefold()] = name
        if type(count) is not int or count < 1:
            raise _odd(f"The part “{name}” is empty.")
        found.append({"name": name, "triangles": count, "lies_on": _side(name, one.get("lies_on")), "opens": _opens(name, one.get("opens"), travel), "on": one.get("on"), "bends": _bends(name, one.get("bends"))})
        if found[-1]["opens"] and found[-1]["bends"]:
            raise _odd(f"“{name}” either opens or bends. Say only one of both.")
    _carried(found, names)
    if sum(one["triangles"] for one in found) != triangles:
        raise _odd("The parts don't add up to the whole design.")
    return found


def _carried(found: list[dict[str, Any]], names: dict[str, str]) -> None:
    """Each ``on`` is the name of another part, and nothing carries itself in the end."""

    for one in found:
        if one["on"] is not None:
            one["on"], own = names.get(_word(one["on"]).casefold()), one["name"]
            if one["on"] in (None, own):
                raise _odd(f"“{own}”: on has to be the name of another part, the one that carries it.")
    under = {one["name"]: one["on"] for one in found}
    checked: set[str] = set()
    for name in under:
        path: set[str] = set()
        at: str | None = name
        while at is not None and at not in checked:
            if at in path:
                raise _odd(f"“{at}” is carried by a part that it carries itself.")
            path.add(at)
            at = under[at]
        checked.update(path)


def _side(name: str, said: Any) -> str:
    if said is None:
        return "bottom"
    side = {"up": "top", "down": "bottom"}.get(said, said) if isinstance(said, str) else None
    if side not in SIDES:
        raise _odd(f"“{name}”: lies_on has to be one of {', '.join(SIDES)}.")
    return side


def _opens(name: str, said: Any, travel: float) -> dict[str, Any] | None:
    if said is None:
        return None
    if isinstance(said, dict) and set(said) == {"to", "by"}:  # as it is kept
        said = {said["to"]: said["by"]} if isinstance(said["to"], str) else None
    if isinstance(said, dict) and set(said) == {"turn", "round"}:
        turn = said["turn"]
        if not is_number(turn) or not 1 <= abs(turn) <= 270:
            raise _odd(f"“{name}”: turn is how far it opens, in degrees from 1 to 270.")
        return {"turn": abs(float(turn)), "round": _edge(name, said["round"])}
    if isinstance(said, dict) and len(said) == 1:
        way, by = next(iter(said.items()))
        way = SIDES.get(way, way)
        if way in WAYS and is_number(by) and 0 < by <= travel:
            return {"to": way, "by": float(by)}
    raise _odd(f"“{name}”: opens has to be a direction with millimetres, like {{\"up\": 40}}, or {{\"turn\": 110, \"round\": [(x, y, z), (x, y, z)]}} with two points on the edge that it turns on. The directions are {', '.join(WAYS)}.")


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


def _word(said: Any) -> str:
    return " ".join("".join(letter if letter.isprintable() else " " for letter in said).split()) if isinstance(said, str) else ""


def divided(about: Iterable[dict[str, Any]], triangles: Sequence[Triangle]) -> tuple[Part, ...]:
    """The parts themselves. Their triangles stand in the whole design one part after the other."""

    parts, at = [], 0
    for one in about:
        parts.append(Part(one["name"], list(triangles[at : at + one["triangles"]]), one["lies_on"], one["opens"], one["on"], one["bends"]))
        at += one["triangles"]
    return tuple(parts)


def kept(parts: Iterable[Part]) -> list[dict[str, Any]]:
    """The way ``version.json`` holds them and the page gets them. The triangles themselves are in ``part.stl``."""

    return [_metadata(part, size_mm(part.triangles)) for part in parts]


def _metadata(part: Part, size: list[float]) -> dict[str, Any]:
    return {"name": part.name, "triangles": len(part.triangles), "size_mm": size, "lies_on": part.lies_on, "opens": part.opens, "on": part.on, "bends": part.bends}


def drawn_mesh(triangles: list[Triangle], parts: Sequence[Part]) -> dict[str, list[Any]]:
    """A fresh drawing already has each piece. Measure its indexed points once."""

    if not parts:
        return mesh(triangles, [])
    if sum(len(p.triangles) for p in parts) != len(triangles):
        return mesh(triangles, kept(parts))
    at = 0
    found: dict[str, list[Any]] = {"vertices": [], "indices": [], "parts": []}
    for part in parts:
        end = at + len(part.triangles)
        if triangles[at:end] != part.triangles:
            return mesh(triangles, kept(parts))
        at = end
        one = viewer_mesh(part.triangles, offset=len(found["vertices"]) // 3)
        vertices = one["vertices"]
        found["parts"].append(_metadata(part, indexed_size(vertices)))
        found["vertices"].extend(vertices)
        found["indices"].extend(one["indices"])
    return found


def mesh(triangles: Sequence[Triangle], about: Sequence[dict[str, Any]]) -> dict[str, list[Any]]:
    """For the page: the whole design, and whose its triangles are. Two parts that touch have no corner in common there."""

    parts = of(about, triangles)
    if not parts:
        return {**viewer_mesh(triangles), "parts": []}
    found: dict[str, list[Any]] = {"vertices": [], "indices": [], "parts": list(about)}
    for part in parts:
        one = viewer_mesh(part.triangles, offset=len(found["vertices"]) // 3)
        found["vertices"].extend(one["vertices"])
        found["indices"].extend(one["indices"])
    return found


def again(about: Any, edits: Sequence[Edit] = ()) -> list[dict[str, Any]]:
    """What :func:`kept` wrote into a file. If that is damaged, the design is still there, as a whole."""

    try:
        counts = [one["triangles"] for one in about]
        sizes = [one["size_mm"] for one in about]
        if not all(len(size) == 3 and all(map(is_number, size)) for size in sizes):
            return []
        return [{**one, "size_mm": size} for one, size in zip(read(about, sum(counts), edits), sizes, strict=True)] if len(about) > 1 else []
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

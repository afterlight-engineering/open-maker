"""What a scene is, said by an AI: numbers and words from short lists, and no program.

The person asks in the chat ("Make it breathe fire when the jaw opens"), the AI fills in this one tool, and here it is held to
what there is: numbers within their limits, names of parts and sizes that the design has. What doesn't fit is left out, and the AI
hears of it. The page plays what is left (``web/src/inuse``). So nothing that an AI wrote ever runs in the page.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from itertools import pairwise
from typing import Any

from ..designs import Design, Designs, Version, inside
from ..edits import percent
from ..engine.errors import MakerError
from ..words import understood
from .sizes import goes_round, movers

FILE = Designs.SCENE
FORMAT = 1
LONGEST = 30.0
MOST_EFFECTS = 6
MOST_POINTS = 24
PLACES = {"desk": "a wooden desk with a lamp", "sill": "a deep window sill with a garden outside, for plants and what likes the light", "floor": "the floor by a wall, beside a stool, for what is larger than 420 mm"}
BESIDE = ("mug", "books", "glasses", "phone", "tumbler", "notebook", "pencil", "keys", "plant", "succulent")
MOST_BESIDE = 4

_POINT = {"type": "object", "additionalProperties": False, "required": ["x", "y", "z"], "properties": {one: {"type": "number"} for one in "xyz"}}


def _over_time(says: str) -> dict[str, Any]:
    return {
        "type": "array", "maxItems": MOST_POINTS, "description": says,
        "items": {"type": "object", "additionalProperties": False, "required": ["at", "is"], "properties": {"at": {"type": "number", "description": "Second."}, "is": {"type": "number"}}},
    }  # fmt: skip


KINDS = {"fire": "blows from a place", "smoke": "rises", "steam": "rises, white", "sparks": "fly out", "water": "squirts out and falls", "glow": "the whole part shines", "lights": "small bulbs", "snow": "falls all around, needs no place"}

TOOL: dict[str, Any] = {
    "name": "in_use",
    "description": "Show the design in use, in the person's window: where one would really put it, at its true size, moving by itself. It should look like an ordinary room and never like an advertisement: no effect, no camera move and no night that they didn't ask for. Use it when they want to see it in use, moving, or with something special (“Put it on my desk”, “Make it breathe fire when the jaw opens”, “Let it snow”, “Fly it apart”). It changes nothing in the design, so draw first if a part or a size is missing. Give the whole scene each time: what you leave out is as usual. It is a picture and no test, so never say that it proves anything.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["says"],
        "properties": {
            "says": {"type": "string", "description": "What one sees, in ten words or fewer."},
            "light": {"enum": ["night", "day"], "description": "Usually day, with the sun through the window. Night only if they ask for it."},
            "place": {"enum": list(PLACES), "description": "Where one would really put it. " + "; ".join(f"{place}: {what}" for place, what in PLACES.items()) + "."},
            "beside": {"type": "array", "maxItems": MOST_BESIDE, "items": {"enum": list(BESIDE)}, "description": "What stands there too, at its true size, so that one sees how large the design is. Usually a mug, books and glasses. Take what suits the thing."},
            "room_lamp": {"type": "boolean", "description": "The desk has a lamp of its own. false when the design is a lamp itself, so that there aren't two."},
            "seconds": {"type": "number", "description": f"How long the scene is before it begins again, 6 to {LONGEST:g}. Usually 20."},
            "moved_by": {"type": "string", "description": "The size in PARAMS that moves it, such as a crank from 0 to 360. Leave it out for the likeliest."},
            "speed": _over_time("How many rounds that size makes in a second. One entry for the whole scene, usually 0.15, as calm as a hand turns a crank. More only if they ask for it."),
            "one_round": _over_time("Only when it must not turn evenly, because something snaps or falls: the value of the size at the seconds of one round, from its least to its greatest, such as 0 s: 0, 3 s: 170, 3.5 s: 170, 3.7 s: 190, 6.7 s: 360 for a spring that stops half a second and then snaps back. It is done again and again, instead of `speed`."),
            "also": {
                "type": "object", "additionalProperties": False, "required": ["size", "over"],
                "description": "A second size that moves too, such as one that pulls the design apart.",
                "properties": {"size": {"type": "string"}, "over": _over_time("Its value at some seconds, in its own unit. Give the first and the last second the same value.")},
            },
            "camera": {
                "type": "object", "additionalProperties": False,
                "description": "Leave it out: then it stands still, as if one sat at the desk, and the person turns it by hand. Only if they ask to see it from another side or to go around it.",
                "properties": {
                    "around": _over_time("Degrees around the design: 0 from the front, 90 from its right side. A whole circle ends 360 further on."),
                    "height": _over_time("Degrees above the ground, 0 to 60. Usually 8 to 15."),
                    "distance": _over_time("1 is as usual, 0.5 is twice as near."),
                },
            },
            "effects": {
                "type": "array", "maxItems": MOST_EFFECTS,
                "items": {
                    "type": "object", "additionalProperties": False, "required": ["kind"],
                    "properties": {
                        "kind": {"enum": list(KINDS), "description": "; ".join(f"{kind}: {what}" for kind, what in KINDS.items()) + "."},
                        "part": {"type": "string", "description": "The part it is on, by its name. It goes along with that part."},
                        "at": {"type": "array", "maxItems": MOST_POINTS, "items": _POINT, "description": "Where it comes out, in the design's own millimetres as the program draws it, with every joint straight: what is on a part is bent along with it. Work it out from the program: for fire the middle of the open mouth. Several places only for lights, smoke and steam."},
                        "towards": {**_POINT, "description": "Which way it flies, such as x 1, y 0, z -0.2. Up if you leave it out."},
                        "size": {"type": "number", "description": "In mm: how long the flame, the jet or the plume is, or how thick a bulb is. A flame about half as long as the design is high."},
                        "strength": {"type": "number", "description": "0.1 to 3, usually 1."},
                        "colours": {"type": "array", "maxItems": 8, "items": {"type": "string"}, "description": "For glow and lights, each such as #ffb347."},
                        "twinkles": {"type": "boolean", "description": "Lights and glow get weaker and stronger."},
                        "during": _over_time("When it is there: 1 is all of it, 0 is nothing. Leave it out for always."),
                        "while_open": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}, "description": "Instead of `during`: only while these two parts are open to each other, such as a jaw and the head it hangs on."},
                    },
                },
            },
        },
    },
}  # fmt: skip


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= 1e9  # so neither NaN nor endless


class _Held:
    """Takes what fits, and remembers what didn't."""

    def __init__(self) -> None:
        self.left_out: list[str] = []

    def number(self, value: Any, low: float, high: float, usual: float) -> float:
        if not _is_number(value):
            return usual
        return round(min(high, max(low, float(value))), 4)

    def track(self, value: Any, seconds: float, low: float, high: float) -> list[list[float]] | None:
        if _is_number(value):
            value = [{"at": 0, "is": value}]
        points: dict[float, float] = {}
        for one in value[:MOST_POINTS] if isinstance(value, list) else []:
            at, is_ = (one.get("at"), one.get("is")) if isinstance(one, dict) else one if isinstance(one, list) and len(one) == 2 else (None, None)
            if _is_number(at) and _is_number(is_):
                points[self.number(at, 0, seconds, 0)] = self.number(is_, low, high, low)
        return [[at, points[at]] for at in sorted(points)] or None

    def name(self, value: Any, known: list[str], what: str) -> str | None:
        if value is None:
            return None
        found = next((one for one in known if one.casefold() == str(value).strip().casefold()), None)
        if found is None:
            self.left_out.append(f"there is no {what} “{str(value)[:60]}”, only {', '.join(known) or 'none at all'}")
        return found

    def point(self, value: Any) -> list[float] | None:
        if isinstance(value, dict):
            value = [value.get(one) for one in "xyz"]
        if not isinstance(value, list) or len(value) != 3 or not all(map(_is_number, value)):
            return None
        return [self.number(one, -5000, 5000, 0) for one in value]


def held(given: dict[str, Any], version: Version) -> tuple[dict[str, Any], list[str]]:
    """The scene as the page may have it, and in words what was left out of it. What it gives back can be given to it again."""

    take = _Held()
    seconds = take.number(given.get("seconds"), 6, LONGEST, 20)
    moving, parts = movers(version.schema), [part["name"] for part in version.parts]
    continuous = [name for name, size in version.schema.items() if size.get("kind") != "count"]
    by = take.name(given.get("moved_by"), continuous, "continuous size") or (moving[0] if moving else None)
    if by and version.schema[by]["max"] == version.schema[by]["min"]:
        by = None
    scene: dict[str, Any] = {
        "format": FORMAT, "says": " ".join(str(given.get("says") or "").split())[:120], "light": given.get("light") if given.get("light") in ("night", "day") else None,
        "seconds": seconds, "moved_by": by, "speed": take.track(given.get("speed"), seconds, 0, 4) or ([[0.0, 0.2]] if by else None),
    }  # fmt: skip
    if isinstance(place := given.get("place"), str) and place in PLACES:
        scene["place"] = place
    beside = [one for one in given.get("beside") or [] if one in BESIDE] if isinstance(given.get("beside"), list) else []
    if beside:
        scene["beside"] = list(dict.fromkeys(beside))[:MOST_BESIDE]
    if given.get("room_lamp") is False:
        scene["room_lamp"] = False
    if by and (one_round := _round(given.get("one_round"), take, version.schema[by])):
        scene["one_round"] = one_round
    also = given.get("also")
    if isinstance(also, dict):
        size = take.name(also.get("size"), [name for name in continuous if name != by], "other continuous size")
        about = version.schema.get(size or "")
        over = take.track(also.get("over"), seconds, float(about["min"]), float(about["max"])) if about else None
        if size and over and by:
            scene["also"] = {"size": size, "over": over}
        elif size and not by:
            scene["moved_by"], scene["speed"] = size, [[0.0, 0.1]]
    camera = given.get("camera") if isinstance(given.get("camera"), dict) else {}
    limits = {"around": (-1440.0, 1440.0), "height": (-5.0, 80.0), "distance": (0.2, 3.0)}
    scene["camera"] = {name: track for name, (low, high) in limits.items() if (track := take.track(camera.get(name), seconds, low, high))}
    effects = given.get("effects") if isinstance(given.get("effects"), list) else []
    scene["effects"] = [one for effect in effects[:MOST_EFFECTS] if (one := _effect(effect, take, parts, seconds, max(version.size_mm or [100]) * 100 / percent(version.edits)))]
    if scene["effects"] and not by and any("open" in one for one in scene["effects"]):
        take.left_out.append("nothing in it moves, so nothing opens")
    return scene, take.left_out


def _round(value: Any, take: _Held, size: dict[str, Any]) -> list[list[float]] | None:
    """One round from the least value to the greatest, and never back."""

    low, high = float(size["min"]), float(size["max"])
    points = take.track(value, LONGEST, low, high)
    if not points:
        return None
    if not goes_round(size) or points[0] != [0, low] or points[-1][1] != high or points[-1][0] < 1 or any(b[1] < a[1] for a, b in pairwise(points)):
        take.left_out.append(f"`one_round` has to begin at second 0 with {low:g}, never go back and end with {high:g}, and it is only for a size that goes round")
        return None
    return points


def _effect(given: Any, take: _Held, parts: list[str], seconds: float, large: float) -> dict[str, Any] | None:
    kind = given.get("kind") if isinstance(given, dict) else None
    if not isinstance(kind, str) or kind not in KINDS:
        take.left_out.append(f"there is no effect “{str(kind)[:40]}”, only {', '.join(KINDS)}")
        return None
    one: dict[str, Any] = {"kind": kind, "strength": take.number(given.get("strength"), 0.1, 3, 1)}
    if kind == "snow":
        return one
    part = take.name(given.get("part"), parts, "part") if parts else None
    raw = given.get("at")
    at = [point for value in ([raw] if isinstance(raw, dict) else raw if isinstance(raw, list) else [])[:MOST_POINTS] if (point := take.point(value))]
    if kind == "glow" and parts and not part:
        take.left_out.append("a glow needs the name of a part")
        return None
    if not at and not part and parts:
        take.left_out.append(f"{kind} needs a place (`at`) or a part")
        return None
    usual = {"lights": large * 0.03, "smoke": large * 0.5, "steam": large * 0.5}.get(kind, large * 0.45)
    one |= {"part": part, "at": at, "size": take.number(given.get("size"), 0.5, 2000, round(usual, 1))}
    if (towards := take.point(given.get("towards"))) and any(towards):
        one["towards"] = towards
    colours = [str(colour).lower() for colour in given.get("colours") or [] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(colour))] if isinstance(given.get("colours"), list) else []
    if colours:
        one["colours"] = colours[:8]
    if given.get("twinkles") is True:
        one["twinkles"] = True
    opens = given.get("while_open", given.get("open"))
    if isinstance(opens, list) and len(opens) == 2:
        both = [take.name(name, parts, "part") for name in opens]
        if all(both) and both[0] != both[1]:
            one["open"] = both
    if "open" not in one and (during := take.track(given.get("during"), seconds, 0, 1)):
        one["during"] = during
    return one


def kept(designs: Designs, design: Design) -> dict[str, Any] | None:
    """Held to what there is once more: the file may be damaged or come from somebody else, and a newer version may have other parts and sizes."""

    try:
        scene = understood(inside(design.folder, FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(scene, dict) or scene.get("format") != FORMAT or not design.shown:
        return None
    version = designs.version(design, design.shown)
    scene, larger = held(scene, version)[0], percent(version.edits) / 100
    for one in scene["effects"]:  # they were said in the program's own millimetres
        one |= {"at": [[along * larger for along in point] for point in one["at"]], "size": one["size"] * larger} if "at" in one else {}
    return scene


def use(designs: Designs, design: Design, version: Version, given: dict[str, Any], line: Callable[[str], None]) -> str:
    """What the AI is told once the person sees the scene."""

    scene, left_out = held(given, version)
    if not any(scene.get(what) for what in ("moved_by", "effects", "camera", "place")):
        raise MakerError(422, "empty_scene", "This design has no size that moves it, and the scene has no place, no effect and no camera. " + " ".join(f"Also: {one}." for one in left_out))
    designs.keep_scene(design, scene)
    line(f"In use: {scene['says'] or 'a new scene'}")
    says = "The person sees the scene in their window now."
    if scene["moved_by"] and not version.ours:
        says += " But it stands still there: its program was not written in this Open Maker, so it is not run to find out how it moves. Tell them that, too."
    elif scene["moved_by"]:
        says += f" “{version.schema[scene['moved_by']]['label']}” moves it. The first time it takes about a minute until everything moves exactly."
    if left_out:
        says += " Left out: " + "; ".join(left_out) + "."
    return says + " Tell them in one sentence what they see. It is a scene and no test. If they want a film of it, they press “Save as a film” in the bar under it."

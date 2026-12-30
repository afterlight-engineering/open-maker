"""Small English grammar for local edits. Every clause must have a single interpretation."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    feature: str
    mode: str
    value: float | None = None  # millimetres, signed for "by". A bore value is a diameter.
    direction: int = 0  # a target introduced by e.g. "widen to" must increase the dimension


_HOLE = r"(?:(?:centre|center|central) )?(?:hole|bore|opening)"
_PART = r"(?:vase|tray|box|case|enclosure|base|bracket|plate|part|design)"
_NAMES = {
    "reach": r"(?:arm )?reach|length of the arm|arm length",
    "bore": rf"{_HOLE}(?: diameter)?|diameter of (?:the )?{_HOLE}",
    "pitch": r"(?:(?:mounting|mount|board mount|mounting hole|mount hole) )?(?:spacing|pitch)",
    "gap": r"(?:lid )?(?:gap|clearance)",
    "port": r"port(?: position| location| x position| offset)?",
}
_LENGTH = r"(-?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})) *(mm|cm|millimet(?:er|re)s?|centimet(?:er|re)s?|in|inch|inches)"
_BODY = rf"(?:(?:the )?(?:it|{_PART}) )?"
_ASK = "Which feature and exact size do you want? Give each change in mm, cm or inches."


def _feature(name: str, keep: bool = False) -> str:
    name = name.removeprefix("the ")
    if item := re.fullmatch(rf"(?:{_PART} )?(width|depth|height)", name):
        return item[1]
    if keep and name in ("board mounts", "mounts", "mounting holes", "board mount positions"):
        return "pitch"
    for feature, pattern in _NAMES.items():
        if re.fullmatch(pattern, name):
            return feature
    raise ValueError("Which single dimension should change or stay fixed? Name the feature explicitly.")


def _mm(number: str, unit: str) -> float:
    factor = 25.4 if unit.startswith("in") else 10 if unit.startswith("c") else 1
    return round(float(number) * factor, 7)


def _change(clause: str) -> Action:
    move = re.fullmatch(
        rf"(?:move|shift) (?:the )?port (?:(?:to the )?(left|right) )?(?:by )?{_LENGTH}(?: (?:to the )?(left|right))?", clause
    )
    if move:
        before, number, unit, after = move.groups()
        if bool(before) == bool(after):
            raise ValueError("Should the port move left or right?")
        side = before or after
        value = _mm(number, unit)
        if value <= 0:
            raise ValueError("How far should the port move? Give a positive distance and a direction.")
        return Action("port", "by", -value if side == "left" else value)

    size = re.fullmatch(rf"make {_BODY}{_LENGTH} (tall|high|wide|deep|taller|wider|shorter|narrower|deeper)", clause)
    hole = re.fullmatch(rf"make (?:the )?{_HOLE} {_LENGTH} in diameter", clause)
    if hole:
        number, unit = hole.groups()
        feature, relation, verb = "bore", "to", "make"
    elif size:
        number, unit, word = size.groups()
        feature = "width" if word.startswith(("wid", "narrow")) else "depth" if word.startswith("deep") else "height"
        relation = "by" if word.endswith("er") else "to"
        verb = word
    else:
        match = re.fullmatch(
            rf"(?:(set|make|change|increase|decrease|reduce|enlarge|shrink|move|shift|widen|narrow|extend|shorten) )?"
            rf"([a-z ]{{1,64}}? )?(to|by) (x *= *|x )?{_LENGTH}",
            clause,
        )
        if not match:
            raise ValueError(_ASK)
        verb, name, relation, axis, number, unit = match.groups()
        name = (name or "").strip()
        if verb in ("widen", "narrow") and re.fullmatch(_BODY, name + " " if name else ""):
            feature = "width"
        elif verb in ("extend", "shorten") and name in ("arm", "the arm"):
            feature = "reach"
        else:
            feature = _feature(name)
        if (verb in ("move", "shift") and feature != "port") or (verb in ("extend", "shorten") and feature != "reach"):
            raise ValueError(_ASK)
        if verb in ("narrow", "widen") and feature != "width":
            raise ValueError(_ASK)
        if feature == "port" and (
            verb in ("enlarge", "shrink", "increase", "reduce", "decrease") or (not axis and name.removeprefix("the ") == "port")
        ):
            raise ValueError("Which way should the port move? Give its X position or a distance left or right.")
        if axis and (feature != "port" or relation != "to"):
            raise ValueError(_ASK)

    if verb in ("increase", "enlarge", "extend", "widen", "wider", "taller", "deeper"):
        direction = 1
    elif verb in ("decrease", "reduce", "shrink", "shorten", "narrow", "shorter", "narrower"):
        direction = -1
    else:
        direction = 0
    value = _mm(number, unit)
    if relation == "by":
        if not direction:
            raise ValueError("Should this size increase or decrease? Give a distance and direction.")
        if value <= 0:
            raise ValueError("How much should the size change? Give a positive distance.")
        return Action(feature, "by", direction * value)
    if feature != "port" and value <= 0:
        raise ValueError("What positive size should the feature have?")
    return Action(feature, "set", value, direction)


def extract(text: str) -> tuple[Action, ...]:
    """Parse the whole request or ask for clarification before any design is touched."""
    if not isinstance(text, str) or len(text) > 512 or not text.isascii():
        raise ValueError(_ASK)
    words = " ".join(text.lower().split()).removeprefix("please ").removesuffix(".")
    clauses = re.split(r",? (?:and|while|then) |, *|\. |; *", words)
    actions: dict[str, Action] = {}
    keeping = False
    for clause in clauses:
        keep = re.fullmatch(r"(?:keep|keeping|preserve|preserving|leave) (.+)", clause)
        if keep:
            keeping = True
            clause = keep[1]
        if keeping and (keep or not re.search(r"[0-9]", clause)):
            name = clause.removesuffix(" unchanged").removesuffix(" the same")
            action = Action(_feature(name, keep=True), "keep")
        else:
            if keeping and not re.match(r"(?:set|make|increase|decrease|move|shift|widen|extend) ", clause):
                raise ValueError(_ASK)
            keeping = False
            action = _change(clause)
        if action.feature in actions:
            raise ValueError(f"You mentioned {action.feature} twice. What single change or limit should apply?")
        actions[action.feature] = action
    if all(action.mode == "keep" for action in actions.values()):
        raise ValueError("Which feature would you like to change?")
    return tuple(actions.values())

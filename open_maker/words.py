"""Words from elsewhere: read with care, shown to somebody who has to decide, and without halves of letters."""

from __future__ import annotations

import json
import math
from typing import Any

LONGEST = 20_000
DEEPEST = 60


def seen(text: str) -> str:
    """Every letter of it. What can't be seen, or turns the order of the others around, is named by its number."""

    return "".join(one if one.isprintable() or one == "\n" else f"\\u{ord(one):04x}" for one in text)


def whole(text: str) -> str:
    """All of it, or else a first line that says it isn't."""

    said = seen(text)
    return said if len(said) <= LONGEST else f"This is only the beginning. {len(said) - LONGEST} more letters are not shown here.\n{said[:LONGEST]}"


def line_by_line(given: Any) -> str:
    """What a program is about to be given. A value never begins a line of its own, so none can look like another one."""

    if not isinstance(given, dict):
        return "" if given in (None, "", []) else json.dumps(given, ensure_ascii=False, default=str)
    return "\n".join(f"{key}: {value if isinstance(value, str) and value.isprintable() else json.dumps(value, ensure_ascii=False, default=str)}" for key, value in given.items())


def understood(text: str | bytes) -> Any:
    """JSON from a file or a program that may be from anybody: the one way in which Open Maker reads it. Whatever is wrong with it is a
    ``ValueError``, and what comes back can be counted with, compared and written into a file again."""

    try:
        return without_halves(json.loads(text))
    except RecursionError as exc:
        raise ValueError("There is too much inside of each other") from exc


def without_halves(value: Any, deep: int = 0) -> Any:
    """A page may cut a text in the middle of a smiley. Half of one can't be written into a file, and the whole answer was lost with it.
    A number without an end, and one that is none, become nothing: whoever reads them looks for a number anyway, and the rest stays readable."""

    if isinstance(value, str):
        return value if value.isascii() else value.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if deep > DEEPEST:
        raise ValueError("There is too much inside of each other")
    if isinstance(value, list):
        return [without_halves(one, deep + 1) for one in value]
    return {without_halves(key): without_halves(one, deep + 1) for key, one in value.items()} if isinstance(value, dict) else value

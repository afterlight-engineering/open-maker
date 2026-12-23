"""Themes: what a page may look like, as a small file that holds colours and nothing else.

    {"name": "Garden", "by": "Afterlight Engineering",
     "light": {"ground": "#e4ebda", "paper": "#f9fcf3", "text": "#1e2a22", "accent": "#2a6a45", "light": "#f5b82e", "grid": "#bccbad"},
     "dark": {…the same six…}}

There is no CSS in it and no code, and no address of anything. The page works out all its other colours from these six, and moves
one that could not be read: `web/src/themes/work-out.ts`. It reads a file that somebody brings along by the same rules: `theme.ts`.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .engine.errors import MakerError

MAX_THEME_BYTES = 4096
MAX_NAME = 40
LOOKS = ("light", "dark")
COLOURS = ("ground", "paper", "text", "accent", "light", "grid")
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
# Tags, their escaped form, and signs that nobody sees but that turn a line around.
_MARKUP = re.compile(r"[<>\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]|&#?\w+;")


def read_theme(content: bytes) -> dict[str, Any]:
    """The theme that stands in a file. Raises a `MakerError` that says what is wrong with it."""

    if len(content) > MAX_THEME_BYTES:
        raise _wrong("It is larger than 4 kB, and a theme is only a few colours.")
    try:
        given = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_each_once)
    except (ValueError, RecursionError) as exc:
        raise _wrong("It is not readable as JSON.") from exc
    _only(given, ("name", "by", *LOOKS), "The file")
    return {
        "name": _words(given["name"], "name", least=1),
        "by": _words(given["by"], "by", least=0),
        **{look: _colours(given[look], look) for look in LOOKS},
    }


def _colours(given: Any, look: str) -> dict[str, str]:
    _only(given, COLOURS, f"“{look}”")
    for name, colour in given.items():
        if not isinstance(colour, str) or not _COLOUR.fullmatch(colour):
            raise _wrong(f"“{name}” in “{look}” is not a colour like #1f3d2e.")
    return {name: given[name].lower() for name in COLOURS}


def _words(given: Any, field: str, least: int) -> str:
    words = given.strip() if isinstance(given, str) else None
    if words is None or not least <= len(words) <= MAX_NAME:
        raise _wrong(f"“{field}” has to be a text of up to {MAX_NAME} letters.")
    if _MARKUP.search(words):
        raise _wrong(f"“{field}” may only hold plain words.")
    return words


def _only(given: Any, fields: tuple[str, ...], where: str) -> None:
    """Exactly these fields: with one more, somebody expects something that would not happen."""

    if not isinstance(given, dict):
        raise _wrong(f"{where} has to hold {', '.join(fields)}.")
    for name in fields:
        if name not in given:
            raise _wrong(f"{where} has no “{name}”.")
    if len(given) > len(fields):
        raise _wrong(f"{where} may hold only {', '.join(fields)}.")


def _each_once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a field stands there twice")
    return found


def _wrong(why: str) -> MakerError:
    return MakerError(422, "bad_theme", f"This is not a theme that Open Maker can use. {why}")

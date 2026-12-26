"""The steps as somebody says them. They come from an AI or out of a file, so nothing of them is believed unread."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..engine.errors import MakerError
from ..parts.named import WAYS, toward, way_of

# What a hand does. With the last one no part moves: something bought holds those that are there already.
DOES = ("put", "slide", "press", "screw", "glue", "fasten")
MOST, MOST_NEEDS, MOST_OF_ONE = 40, 8, 500
SENTENCE, WORDS = 160, 40  # letters

Step = dict[str, Any]  # {"do", "parts": names, "from": {"up": 40.0}, {"along": [x, y, z], "by": 40.0} or None, "says", "careful", "needs": [{"what", "size", "number", "tool"}]}


def read(said: Any, names: Sequence[str], bought: Sequence[str] = ()) -> list[Step]:
    """Every part comes in exactly one step. The first step only stands there, so it comes from nowhere. ``bought``: what is bought. It may come
    in a step of its own, at most once, and where it doesn't, it goes in where its shape says."""

    if not isinstance(said, list) or not 1 <= len(said) <= MOST or not all(isinstance(one, dict) for one in said):
        raise _odd(f"Give 1 to {MOST} steps.")
    known, there, found = {name.casefold(): name for name in [*names, *bought]}, set[str](), []
    printed = {name.casefold() for name in names}
    for number, one in enumerate(said, 1):
        does = one.get("do")
        if does not in DOES:
            raise _odd(f"Step {number}: do has to be one of {', '.join(DOES)}.")
        parts = _parts(number, one.get("parts", one.get("part")), known)
        if not there and not {name.casefold() for name in parts} <= printed:
            raise _odd(f"Step {number}: the first step is what the rest is built on, so it is something printed, and not what is bought.")
        for name in parts:
            if does == "fasten" and name.casefold() not in printed:
                raise _odd(f"Step {number}: “{name}” is bought. To fix parts with it, fasten them and name it in needs.")
            if does == "fasten" and name not in there:
                raise _odd(f"Step {number} fastens “{name}”, which is not there yet.")
            if does != "fasten" and name in there:
                raise _odd(f"Step {number}: “{name}” is there already. Each part comes once. To fix it with something bought, say do: fasten.")
        comes = _from(number, one.get("from")) if there and does != "fasten" else None
        there.update(parts)
        says = _words(one.get("says"))
        if not says:
            raise _odd(f"Step {number}: says is missing.")
        step = {"do": does, "parts": parts, "from": comes, "says": says, "careful": _words(one.get("careful")), "needs": _needs(number, one.get("needs"))}
        if max(len(step["says"]), len(step["careful"])) > SENTENCE:
            raise _odd(f"Step {number}: a sentence has {SENTENCE} letters at most. Say it shorter.")
        found.append(step)
    if left := [name for name in names if name not in there]:
        raise _odd(f"No step says where these come in: {', '.join(left)}.")
    return found


def _parts(number: int, said: Any, known: dict[str, str]) -> list[str]:
    some = [_words(one) for one in ([said] if isinstance(said, str) else said if isinstance(said, list) else [])]
    if not some or len({one.casefold() for one in some}) != len(some):
        raise _odd(f"Step {number}: say in parts which part it is about, each once.")
    if (wrong := next((one for one in some if one.casefold() not in known), None)) is not None:  # it may be an empty word
        raise _odd(f"Step {number}: there is no part “{wrong}”. The parts are {', '.join(known.values())}.")
    return [known[one.casefold()] for one in some]


def _from(number: int, said: Any) -> dict[str, Any] | None:
    if said is None:
        return None
    if found := way_of(said):
        return toward(*found)
    raise _odd(f"Step {number}: from has to be where it comes from, with millimetres, like {{\"up\": 40}}, or slanted like {{\"along\": [0.95, 0.31, 0], \"by\": 40}}. The directions are {', '.join(WAYS)}.")


def _needs(number: int, said: Any) -> list[dict[str, Any]]:
    if said is None:
        return []
    if not isinstance(said, list) or len(said) > MOST_NEEDS or not all(isinstance(one, dict) for one in said):
        raise _odd(f"Step {number}: needs is a list of {MOST_NEEDS} things at most.")
    found = []
    for one in said:
        need = {"what": _words(one.get("what")), "size": _words(one.get("size")), "number": one.get("number", 1), "tool": one.get("tool") is True}
        if not need["what"] or max(len(need["what"]), len(need["size"])) > WORDS:
            raise _odd(f"Step {number}: each thing that it needs has what it is, and maybe its size, in {WORDS} letters at most.")
        if type(need["number"]) is not int or not 1 <= need["number"] <= MOST_OF_ONE:
            raise _odd(f"Step {number}: the number of “{need['what']}” goes from 1 to {MOST_OF_ONE}.")
        found.append(need)
    return found


def _words(said: Any) -> str:
    return " ".join("".join(letter if letter.isprintable() else " " for letter in said).split()) if isinstance(said, str) else ""


def _odd(message: str) -> MakerError:
    return MakerError(422, "bad_steps", message)

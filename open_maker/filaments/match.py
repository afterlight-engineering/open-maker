"""From a colour that an AI has in mind to a filament that somebody can buy.

The AI says what the thing looks like in the world, "lemon yellow, #f2d43a". Which filament comes nearest is worked out here,
so that it never has to know the list, and never picks silk or PETG because it likes them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from .eye import apart
from .filament import Filament, sound
from .shelf import everything, fold

FIRST = ("Numakers", "Bambu Lab")
# Up to here the first maker's nearest is taken, although another one may have a nearer one. Forty things lay side by side with
# their filament: up to 7.3 one would say that it is the same colour, and from 7.7 on not any more. There a cactus turned
# emerald, a whale bright blue, and further off the sky silver and an aubergine dark blue.
LIMIT = 7.5
LIMIT_FOR_ITS_NAME = 13.5  # a filament that is called just what the person said may lie further off, since nobody means one exact green by “forest green”
_HEX = re.compile(r"#?([0-9a-fA-F]{6})\Z")
_LOOKS = {  # what people say for a surface. `see through` is two words
    "matte": "matte", "matt": "matte", "silk": "silk", "silky": "silk", "shiny": "silk", "glossy": "silk", "clear": "clear", "transparent": "clear", "translucent": "clear", "through": "clear",
    "glitter": "glitter", "sparkle": "glitter", "sparkling": "glitter", "glittering": "glitter", "marble": "marble", "glow": "glow", "glowing": "glow",
}  # fmt: skip
_MATERIALS = {"pla": "PLA", "pla+": "PLA", "petg": "PETG", "abs": "ABS", "asa": "ASA", "tpu": "TPU", "flexible": "TPU", "nylon": "PA", "pc": "PC"}
_NOTHING = {"a", "an", "the", "in", "of", "from", "by", "with", "s", "see", "colour", "color", "filament", "plain", "like", "and", "lab", "make", "it", "please"}
# In a plain line, and yet nothing plain: one sees it in the name alone.
_NOT_PLAIN = re.compile(r"fluo|neon|\buv\b|glow|lumin|\bglass|pearl|metal|chrom|glitter|sparkl|galax|silk|satin|marble|transpar|transluc|transl\.|\bclear\b|\bnatur|\bwood|\bstone|\bcork|carbon|rainbow|magic|mystery|recycl", re.I)


@dataclass(frozen=True)
class Wish:
    name: str
    hex: str
    asked: str = ""  # the person's own words, when they named a colour
    bends: bool = False  # it has to bend like rubber, which PLA doesn't


@dataclass(frozen=True)
class Match:
    filament: Filament
    apart: float
    nearer: Filament | None = None  # when the person's own words led to one that looks clearly different
    without: str = ""  # what they asked for as well, and this maker doesn't have


def wish(given: Any) -> Wish | None:
    """What an AI said about the colour. Nothing that can't be used holds a drawing up."""

    if not isinstance(given, dict) or not isinstance(given.get("hex"), str) or not (value := _HEX.match(given["hex"].strip())):
        return None
    name, asked = (" ".join(given[key].split())[:80] if isinstance(given.get(key), str) else "" for key in ("name", "asked"))
    return Wish(name or f"#{value[1].lower()}", f"#{value[1].lower()}", asked, given.get("material") == "TPU")


def said(words: str, message: str) -> bool:
    """Whether the person really said it, in this message. In any language: only whole words count, not their case."""

    wanted, there = (re.findall(r"\w+", text.casefold()) for text in (words, message))
    return bool(wanted) and any(there[at : at + len(wanted)] == wanted for at in range(len(there)))


def plain(one: Wish) -> Filament:
    """The colour alone, for somebody who has the filaments switched off."""

    return sound({"name": one.name[:1].upper() + one.name[1:], "hexes": [one.hex]}) or {}


def nearest(one: Wish) -> Match:
    """Plain PLA, from Numakers if it comes near enough, then from Bambu Lab, then from whoever has it."""

    if one.asked:
        named = _named(one)
        if named:
            return named
    pool = _plain("TPU" if one.bends else "PLA")
    for maker in FIRST:
        found = _closest(one.hex, (row for row in pool if row["maker"] == maker))
        if found and found.apart <= LIMIT:
            return found
    return _closest(one.hex, pool)  # type: ignore[return-value] - there is always one


def _named(one: Wish) -> Match | None:
    """The person named a maker, a material, a look, or the filament's own name."""

    words = fold(f"{one.name} {one.asked}")
    maker = next((name for name, its in _makers().items() if its <= set(words)), None)
    look = next((_LOOKS[word] for word in words if word in _LOOKS), None)
    material = next((_MATERIALS[word] for word in words if word in _MATERIALS), "TPU" if one.bends else None)
    rest = {word for word in words if word not in _LOOKS and word not in _MATERIALS and word not in _NOTHING and word not in (_makers().get(maker or "") or ())}
    pool: list[Filament] = _plain("PLA") if not (look or material or maker) else []
    without = ""
    # What they named, as much of it as there is: first the look goes, then the material, and the maker last.
    for of, like, lacks in ((material or "PLA", look, ""), (material, look, ""), (material or "PLA", None, look), (None, look, material), (None, None, f"{material or ''} {look or ''}")):
        if not pool:
            without = lacks or ""
            pool = [
                row for row in everything()[1].values()
                if (not maker or row["maker"] == maker) and (not of or re.match(rf"{of}\+?\Z|{of}-\d", row["material"])) and _looks(row, like)
            ]  # fmt: skip
    found = _by_name(one, rest, pool, maker)
    if not found and not (maker or look or material):
        return None
    for first in () if maker else FIRST:
        near = _closest(one.hex, (row for row in pool if row["maker"] == first))
        found = found or (near if near and near.apart <= LIMIT else None)
    found = found or _closest(one.hex, pool)
    if not found:
        return None
    if found.apart > (LIMIT_FOR_ITS_NAME if set(fold(found.filament["name"])) == rest else LIMIT):
        better = nearest(Wish(one.name, one.hex))
        found = replace(found, nearer=better.filament if better.apart < found.apart else None)
    return replace(found, without=" and ".join(without.split()))


def _by_name(one: Wish, rest: set[str], pool: list[Filament], maker: str | None) -> Match | None:
    """Its own name counts, as long as it looks like it: some makers sell an orange as lemon yellow."""

    for of in (maker,) if maker else FIRST:
        its = [(set(fold(row["name"])), row) for row in pool if rest and row["maker"] == of]
        found = _closest(one.hex, (row for name, row in its if name == rest))
        if found and (maker or found.apart <= LIMIT_FOR_ITS_NAME):
            return found
        found = _closest(one.hex, (row for name, row in its if rest < name))
        if found and found.apart <= LIMIT:
            return found
    return None


def _looks(row: Filament, like: str | None) -> bool:
    return row["finish"] in ("", "glossy") and not row["fill"] and len(row["hexes"]) == 1 if like is None else row["finish"] == like or (like == "silk" and row["finish"] == "glossy")


def _closest(value: str, rows: Iterable[Filament]) -> Match | None:
    found = min(((apart(value, row["hexes"][0]), at, row) for at, row in enumerate(rows)), default=None, key=lambda each: each[:2])
    return Match(found[2], found[0]) if found else None


@lru_cache(maxsize=4)
def _plain(material: str) -> list[Filament]:
    """One colour, no finish, nothing mixed in, from the line that a maker calls by the material alone."""

    lines = {material, f"{material}+", f"{material} Basic", f"{material}+ Basic"}
    return [
        row for row in everything()[1].values()
        if (row["line"] in lines or material == "TPU" and row["material"].startswith("TPU")) and _looks(row, None) and row["finish"] == "" and not _NOT_PLAIN.search(row["name"])
    ]  # fmt: skip


@lru_cache(maxsize=1)
def _makers() -> dict[str, set[str]]:
    """The words that name a maker. “Polar” alone is a white, and only “Polar Filament” the maker."""

    kept, _, known = everything()
    colours = {word for name, _, _ in known.values() for word in name}
    found = {}
    for maker in kept["makers"]:
        words = set(fold(maker["name"]))
        short = words - {"lab", "tech", "filament", "3d", "inc", "by"}
        found[maker["name"]] = short if short and not short <= colours and max(map(len, short)) > 3 else words
    return found

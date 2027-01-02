"""All filaments that there are, finding one, and *My filaments*: a plain file beside the designs."""

from __future__ import annotations

import colorsys
import json
import os
import re
import secrets
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine.errors import MakerError
from ..system import patiently, words_in
from ..words import understood
from .filament import Filament, sound

if TYPE_CHECKING:
    from ..designs import Design, Designs
    from ..settings import Settings

LIST = Path(__file__).with_name("filaments.json")
COMPARED = {"name": "Open Filament Database", "by": "SimplyPrint and everybody who added to it", "link": "https://openfilamentdatabase.org"}
CARD = {  # on the page with the plugins, where it can be switched off
    "name": "filament-colours", "title": "Filament colours", "kind": "check", "path": "open_maker/filaments",
    "description": "Your colours as real filaments, from 92 makers.", "sign": "drop",
}  # fmt: skip
AT_ONCE = 240  # colours in one answer
MAX_MINE = 500
YELLOW = 43  # the hue where people stop to say orange
_GREYS = {"gray", "silver", "black", "white"}
_KINDS_OF = {"light", "dark", "solid", "pure", "cool", "warm", "deep", "matte"}
_ONE_BY_ONE = threading.Lock()  # two stars pressed at once would both begin with the same file
_PLAIN = re.compile(r"#[0-9a-f]{6}\Z")
_ALSO = {  # other words that people use for the same
    "clear": "see through transparent translucent clear", "silk": "silk shiny", "glossy": "glossy shiny", "glitter": "glitter sparkle glittering", "glow": "glow dark", "marble": "marble stone", "matte": "matte matt",
}  # fmt: skip
_SURFACES = {word for words in _ALSO.values() for word in words.split()}
_SAYS_NOTHING = {"filament", "filaments", "colour", "colours", "color", "colors", "coloured", "colored", "in", "the", "a", "an", "of", "with", "and", "from", "by"}


def fold(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss")).encode("ascii", "ignore").decode("ascii")
    return re.findall(r"[a-z0-9]+\+?", re.sub(r"\bgrey", "gray", plain))


def slug(text: str) -> str:
    return "-".join(word.replace("+", "-plus") for word in fold(text))


def hue(hexes: list[str]) -> tuple[float, float, float]:
    """Its hue, how much colour is in it, and how light it is."""

    red, green, blue = (int(hexes[0][at : at + 2], 16) / 255 for at in (1, 3, 5))
    turn, light, _ = colorsys.rgb_to_hls(red, green, blue)
    return turn * 360, max(red, green, blue) - min(red, green, blue), light


def believable(name: str, hexes: list[str]) -> bool:
    """A few that are called grey are blue in the data, and one silver is pink: somebody took them from a photo. Such a one is not offered."""

    words = set(fold(name)) - _KINDS_OF
    return not (len(hexes) == 1 and words and words <= _GREYS and hue(hexes)[1] > 0.165)


def in_a_row(one: Filament) -> tuple[Any, ...]:
    """White to black first, then around the circle of colours, each from light to dark. What has several comes last."""

    turn, much, light = hue(one["hexes"])
    gray = much < 0.09
    return (len(one["hexes"]) > 1, not gray, 0 if gray else int(((turn + 12) % 360) // 24), -light)


def looks(one: Filament) -> str:
    """The plain word for a colour, so that “green” finds an olive as well."""

    said = []
    for value in one["hexes"][:3]:
        turn, much, light = hue([value])
        if light > 0.93 or (light > 0.86 and much < 0.09):
            said.append("white")
        elif light < 0.1:
            said.append("black")
        elif much < 0.09:
            said.append("gray")
        elif turn < YELLOW or turn >= 340:
            if (turn >= 340 or turn < 12) and light > 0.68:
                said.append("pink")
            elif light < 0.36 and 12 <= turn < YELLOW:
                said.append("brown")
            elif much < 0.35 and light > 0.6:
                said.append("beige")
            else:
                said.append("orange" if 12 <= turn < YELLOW else "red")
        else:
            said.append(next(word for to, word in ((68, "yellow"), (165, "green"), (195, "turquoise"), (258, "blue"), (296, "purple"), (340, "pink")) if turn < to))
    return " ".join(said)


@lru_cache(maxsize=1)
def everything() -> tuple[dict[str, Any], dict[str, Filament], dict[str, tuple[set[str], set[str], set[str]]]]:
    """The file as it is, each filament by its id, and the words it is found by. Read when somebody first asks."""

    kept = json.loads(LIST.read_text(encoding="utf-8"))
    every: dict[str, Filament] = {}
    words = {}
    for maker in kept["makers"]:
        for line in maker["lines"]:
            for name, hexes, *finish in line["colours"]:
                if not believable(name, [f"#{value}" for value in hexes.split()]):
                    continue
                id_ = f"{slug(maker['name'])}/{slug(line['line'])}/{slug(name)}"
                if id_ in every:
                    id_ += "-" + hexes.replace(" ", "-")
                one = sound({**line, "id": id_, "maker": maker["name"], "name": name, "hexes": [f"#{value}" for value in hexes.split()], "finish": finish[0] if finish else line.get("finish", "")})
                if one is None:
                    raise ValueError(f"{maker['name']}, {line['line']}, {name}: this can't be right")
                every[id_] = one
                several = "two colours multicolour multicolor gradient dual" if len(one["hexes"]) > 1 else ""
                words[id_] = (set(fold(name)), set(fold(f"{maker['name']} {line['line']} {one['material']} {one['fill']} {_ALSO.get(one['finish'], '')} {several}")), set(looks(one).split()))
    return kept, every, words


class Filaments:
    def __init__(self, settings: Settings, designs: Designs) -> None:
        self.settings, self.designs = settings, designs

    # The switch on the Plugins page

    @property
    def on(self) -> bool:
        return self.settings.get("filaments") is not False

    def switch(self, on: Any) -> None:
        self.settings.set(filaments=None if on is True else False)

    # What the page asks for

    def about(self) -> dict[str, Any]:
        if not self.on:
            return {"on": False, "makers": [], "mine": [], "sources": []}
        kept = everything()[0]
        makers = [{"name": maker["name"], "lines": [{"line": line["line"], "colours": len(line["colours"]), "material": line["material"]} for line in maker["lines"]]} for maker in kept["makers"]]
        return {"on": True, "makers": makers, "mine": self.mine(), "sources": [{key: kept["source"][key] for key in ("name", "by", "link")}, COMPARED]}

    def post(self, path: str, given: dict[str, Any]) -> dict[str, Any]:
        if path == "/find":
            groups, more, exact = self.find(given.get("words"), given.get("maker"), given.get("line"), material=given.get("material"), offset=given.get("offset"))
            return {"groups": groups, "more": more, "exact": exact}
        if path == "/mine":
            self.star(given.get("id"), given.get("yes"))
            return {"mine": self.mine()}
        if path == "/paint":
            design = self.designs.open(given.get("design"))
            self.paint(design, given)
            return {"design": design.describe()}
        raise MakerError(404, "not_found", "Open Maker has no such address.")

    # Finding

    def one(self, id_: Any) -> Filament:
        """From the list, or from *My filaments*, where it may have outlived the list."""

        found = everything()[1].get(id_) if isinstance(id_, str) else None
        found = found or next((one for one in self.mine() if one["id"] == id_), None)
        if found is None:
            raise MakerError(404, "unknown_filament", "This filament is not on the list. Search for it again.")
        return found

    def search(self, words: Any, maker: Any = None, material: Any = None) -> tuple[list[Filament], bool]:
        """All that fit, the best first, and whether they fit with every word. Yours come first, then Bambu Lab and Numakers."""

        _, every, known = everything()
        wanted = [word for word in fold(words if isinstance(words, str) else "")[:12] if word not in _SAYS_NOTHING]
        who, what = (fold(given) if isinstance(given, str) else [] for given in (maker, material))
        mine = {one["id"] for one in self.mine()}
        rows = []
        for at, (id_, one) in enumerate(every.items()):
            if who and not _all_in(who, fold(one["maker"])) or what and not _all_in(what, fold(f"{one['line']} {one['material']}")):
                continue
            named, about, seen = known[id_]
            by_name = sum(_in(word, named) for word in wanted)
            hits = sum(_in(word, named) or _in(word, about) or word in seen for word in wanted)
            whole = by_name > 0 and named <= set(wanted)  # “grass green” is Grass Green before it is Light Grass Green
            rows.append((hits, (id_ not in mine, one["maker"] not in _first(), -by_name, not whole, at), one))
        best = max((hits for hits, _, _ in rows), default=0)
        if wanted and best == 0:
            return [], False
        return [one for hits, _, one in sorted((row for row in rows if row[0] == best), key=lambda row: row[1])], best == len(wanted)

    def find(self, words: Any, maker: Any = None, line: Any = None, *, material: Any = None, offset: Any = None) -> tuple[list[dict[str, Any]], int, bool]:
        """For the page: in groups of one line each, sorted by hue."""

        if isinstance(words, str) and words.strip():
            found, exact = self.search(words)
        else:
            key, value = ("material", material) if material else ("line", line)
            found, exact = [one for one in everything()[1].values() if one["maker"] == maker and one[key] == value], True
        groups: dict[tuple[str, str], list[Filament]] = {}
        start = offset if type(offset) is int and offset > 0 else 0
        for one in found[start:start + AT_ONCE]:
            groups.setdefault((one["maker"], one["line"]), []).append(one)
        return [{"maker": who, "line": what, "colours": sorted(ones, key=in_a_row)} for (who, what), ones in groups.items()], max(0, len(found) - start - AT_ONCE), exact

    # Mine

    @property
    def _file(self) -> Path:
        return self.designs.folder / self.designs.FILAMENTS

    def mine(self) -> list[Filament]:
        try:
            return self._kept()
        except (OSError, ValueError):
            return []

    def _kept(self) -> list[Filament]:
        kept = understood(words_in(self._file))
        if not isinstance(kept, dict) or not isinstance(kept.get("filaments"), list):
            raise ValueError("no list of filaments")
        return [one for one in map(sound, kept["filaments"]) if one and one["id"]][:MAX_MINE]

    def _before(self) -> list[Filament]:
        """Those that a star is added to. What can't be read is never written over: only a file that isn't there is an empty one."""

        try:
            return self._kept()
        except FileNotFoundError:
            return []
        except ValueError:
            aside = self._file.with_name(f"my-filaments.damaged-{secrets.token_hex(3)}.json")
            patiently(lambda: os.replace(self._file, aside))
            return []
        except OSError as exc:
            raise MakerError(409, "not_saved", "My filaments can't be read right now. Try it again in a moment.") from exc

    def star(self, id_: Any, yes: Any) -> None:
        from ..designs import as_json

        with _ONE_BY_ONE:
            others = [one for one in self._before() if one["id"] != id_]
            if yes is True and len(others) >= MAX_MINE:
                raise MakerError(422, "too_many", f"My filaments holds {MAX_MINE} at most. Take one out first.")
            self.designs.put_beside(self.designs.FILAMENTS, as_json({"format": 1, "filaments": [*others, self.one(id_)] if yes is True else others}))

    # What a design is shown in

    def paint(self, design: Design, given: dict[str, Any]) -> Filament:
        """In a filament by its ``id``, or in a colour that is no filament, by ``name`` and ``hex``. All of it, or only one ``part``."""

        if "swatch" in given:
            # A local slicer colour can outlive its installation. Keep its appearance only.
            row = given["swatch"]
            fields = ("id", "name", "maker", "line", "material", "profile", "hexes", "finish")
            swatch = sound({key: row.get(key) for key in fields}) if isinstance(row, dict) else None
            if swatch is None:
                raise MakerError(422, "bad_colour", "Choose a colour again.")
            chosen = swatch
        elif given.get("id") is not None:
            chosen = self.one(given["id"])
        else:
            value = str(given.get("hex")).lower()
            plain = sound({"id": "", "name": given.get("name"), "hexes": [value]}) if _PLAIN.match(value) else None
            if plain is None:
                raise MakerError(422, "bad_colour", "Give the colour a name and six digits, such as #7fb8ad.")
            chosen = plain
        if given.get("keep_parts") is True and given.get("part") is None:
            self.designs.paint(design, chosen, by_hand=True)
        else:
            self.put_on(design, chosen, given.get("part"))
        return chosen

    def put_on(self, design: Design, chosen: Filament, part: Any = None) -> None:
        """The person wants it so."""

        if part is None:
            return self.designs.paint(design, chosen, by_hand=True, all_of_it=True)
        names = [one["name"] for one in self.designs.version(design, design.shown).parts]
        name = next((name for name in names if isinstance(part, str) and name.casefold() == part.strip().casefold()), None)
        if name is None:
            raise MakerError(404, "unknown_part", f"The design has no such part. Its parts are: {', '.join(names)}." if names else "This design is in one piece.")
        self.designs.dress(design, {name: {**chosen, "by_hand": True}})


def _first() -> tuple[str, ...]:
    return tuple(maker["name"] for maker in everything()[0]["makers"][:2])


def _in(word: str, words: set[str] | list[str]) -> bool:
    """The beginning of a word is enough, so that it is found while somebody types. But “matte” is not the maker Matter3D."""

    return word in words if word in _SURFACES else any(one.startswith(word) for one in words)


def _all_in(wanted: list[str], words: list[str]) -> bool:
    return all(_in(word, words) for word in wanted)

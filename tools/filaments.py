"""Fetch the colours of real filaments, and write them into one file that belongs to Open Maker:

    python3 tools/filaments.py            fetches SpoolmanDB at the commit below and writes `open_maker/filaments/filaments.json`

Open Maker itself never fetches it. For newer colours, change the commit here, run this, look at what git says is different,
and compare a few with their makers' own pages, as `docs/filaments.md` does.

It needs Python and the internet, and nothing else.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Any

COMMIT = "cda62b99cfb0879a21124ab6219365f3e8677879"  # of 21 December 2026
FROM = f"https://codeload.github.com/Donkie/SpoolmanDB/tar.gz/{COMMIT}"
INTO = Path(__file__).resolve().parents[1] / "open_maker" / "filaments"
SOURCE = {"name": "SpoolmanDB", "by": "Donkie and everybody who added to it", "link": "https://github.com/Donkie/SpoolmanDB", "licence": "MIT", "commit": COMMIT}
FIRST = ("Bambu Lab", "Numakers")  # there from the start. All others follow by their names
MAX_BYTES = 20_000_000

# What a maker calls a line that has no name of its own in the data.
CALLED = {("Bambu Lab", "PLA", False): "PLA Basic", ("Bambu Lab", "PLA", True): "PLA Basic Gradient"}
# A colour of eight digits says how much light comes through. Most write that at the end, this maker writes it at the beginning.
LIGHT_FIRST = {"AmazonBasics"}
FINISHES = (  # what the data says about a surface, or what the maker's own words for it say
    ("clear", re.compile(r"\b(?:translucent|semi-translucent|extra-translucent|transparent|transluzent|clear)\b|\btransl\.", re.I)),
    ("glow", re.compile(r"\bglow\b", re.I)),
    ("matte", re.compile(r"\bmatt?e?\b", re.I)),
    ("glitter", re.compile(r"\b(?:glitter|sparkle|galaxy|starlight)\b", re.I)),
    ("marble", re.compile(r"\bmarble\b", re.I)),
    ("silk", re.compile(r"\bsilk\b", re.I)),
)


def main() -> None:
    with urllib.request.urlopen(urllib.request.Request(FROM, headers={"User-Agent": "open-maker"}), timeout=50) as answer:
        packed = answer.read(MAX_BYTES)
    makers, licence = [], ""
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:  # read in memory, nothing is unpacked
        for member in archive:
            path = member.name.split("/", 1)[-1]
            if member.isfile() and re.fullmatch(r"filaments/[^/]+\.json", path):
                makers.append(maker(json.load(archive.extractfile(member))))
            elif path == "LICENSE":
                licence = archive.extractfile(member).read().decode("utf-8")
    if len(makers) < 50 or "Permission is hereby granted" not in licence:
        raise SystemExit("That was not the whole of SpoolmanDB, or its licence is another one now. Nothing was written.")
    makers.sort(key=lambda one: (FIRST.index(one["name"]) if one["name"] in FIRST else len(FIRST), one["name"].lower()))
    INTO.mkdir(exist_ok=True)
    (INTO / "filaments.json").write_text(as_text(makers), encoding="utf-8")
    (INTO / "LICENCE-SpoolmanDB.txt").write_text(licence, encoding="utf-8")
    lines = [line for one in makers for line in one["lines"]]
    print(f"{len(makers)} makers, {len(lines)} lines, {sum(len(line['colours']) for line in lines)} colours, {(INTO / 'filaments.json').stat().st_size // 1000} kB")


def as_text(makers: list[dict[str, Any]]) -> str:
    """One line of text for each line of filaments, so that git shows what is different the next time."""

    def small(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    each = ",\n".join(f'{{"name":{small(one["name"])},"lines":[\n' + ",\n".join(small(line) for line in one["lines"]) + "\n]}" for one in makers)
    return f'{{"format":1,"source":{small(SOURCE)},"makers":[\n{each}\n]}}\n'


def maker(given: dict[str, Any]) -> dict[str, Any]:
    name = " ".join(given["manufacturer"].split())
    lines: dict[str, dict[str, Any]] = {}
    for one in given["filaments"]:
        for colour in one["colors"]:
            line, kept = read(name, one, colour)
            if re.search(r"\bsupport\b", line["line"], re.I):
                continue  # nobody prints a design from it
            line = lines.setdefault(json.dumps(line), {**line, "colours": []})
            if kept not in line["colours"]:  # refills, and spools with a chip, have the same colours once more
                line["colours"].append(kept)
    told_apart(list(lines.values()))
    return {"name": name, "lines": sorted(lines.values(), key=plain_first)}


def read(name: str, one: dict[str, Any], colour: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Its line, and the colour itself: its name, ``61993b`` or several with a space between, and its finish when the line has another."""

    several = "hexes" in colour
    words = re.sub(r"\{color_name\}|\((?:NFC|RFID)\)|\bRefill\b|[™®]", " ", one["name"])
    words = " ".join(quiet(word) for word in words.split() if word != "-")
    called = " ".join(quiet(word) for word in colour["name"].split())
    called = called[:1].upper() + called[1:] if called.islower() else called
    hexes = [solid(name, value) for value in colour.get("hexes") or [colour["hex"]]]
    material = one["material"]
    finish = finish_of(one, f"{material} {words}")
    its_own = finish_of({**one, **colour}, f"{material} {words} {called}", any(light for _, light in hexes))
    title = f"{material} {words or in_words(finish)}" if words or finish and in_words(finish).upper() not in material else CALLED.get((name, material, several), material)
    about: dict[str, Any] = {"line": title, "material": material}
    for key, value in (("finish", finish), ("fill", one.get("fill")), ("density", one.get("density")), ("nozzle", temperatures(one, "extruder")), ("bed", temperatures(one, "bed"))):
        if value:  # what the data doesn't say isn't here either
            about[key] = value
    return about, [called, " ".join(value for value, _ in hexes), *([its_own] if its_own != finish else [])]


def quiet(word: str) -> str:
    """RED is no better a red than Red. Short ones like CF, HS and ABS stay."""

    return word.capitalize() if word.isalpha() and word.isupper() and (len(word) > 4 or word in {"SILK", "RED", "BLUE", "GOLD", "PINK", "GREY", "GRAY", "ARMY", "NAVY", "DARK", "TEAL", "SKY", "LIME", "MINT", "SKIN", "WOOD"}) else word


def solid(name: str, value: str) -> tuple[str, bool]:
    """Six digits, and whether light comes through."""

    value = value.lower()
    if len(value) == 6:
        return value, False
    first = name in LIGHT_FIRST or value == "00ffffff"
    colour, light = (value[2:], value[:2]) if first else (value[:6], value[6:])
    return colour, light != "ff"


def finish_of(says: dict[str, Any], words: str, light: bool = False) -> str:
    if light or says.get("translucent"):
        return "clear"
    if says.get("glow"):
        return "glow"
    if says.get("finish") == "matte":
        return "matte"
    if says.get("pattern"):
        return {"sparkle": "glitter", "marble": "marble"}[says["pattern"]]
    found = next((finish for finish, word in FINISHES if word.search(words) and not (finish == "clear" and says.get("translucent") is False)), "")
    return found or ("glossy" if says.get("finish") == "glossy" else "")


def in_words(finish: str) -> str:
    return "See-through" if finish == "clear" else finish.capitalize()


def temperatures(one: dict[str, Any], what: str) -> list[int]:
    """From and to, in °C, or one number, or nothing."""

    between = one.get(f"{what}_temp_range")
    return sorted(set(between)) if between else [one[f"{what}_temp"]] if one.get(f"{what}_temp") else []


def told_apart(lines: list[dict[str, Any]]) -> None:
    """Where a maker has two lines of one name, what is different goes into the name."""

    def number(key: str, unit: str) -> Any:
        return lambda line: f"{'–'.join(map(str, line[key])) if isinstance(line[key], list) else line[key]} {unit}" if key in line else ""

    ways = (lambda line: in_words(line.get("finish", "")), lambda line: "" if len(line["colours"][0][1]) == 6 else "Multicolour", lambda line: str(line.get("fill", "")), number("nozzle", "°C"), number("density", "g/cm³"), lambda line: number("bed", "°C")(line) and f"bed {number('bed', '°C')(line)}")
    for says in ways:
        names: dict[str, list[dict[str, Any]]] = {}
        for line in lines:
            names.setdefault(line["line"], []).append(line)
        for same in names.values():
            if len({says(line) for line in same}) > 1:
                for line in same:
                    if says(line) and says(line).lower() not in line["line"].lower():
                        line["line"] += f" {says(line)}"


def plain_first(line: dict[str, Any]) -> tuple[Any, ...]:
    """Basic PLA first, then the other PLA, then PETG and what is rarer."""

    material = line["material"]
    family = next((at for at, one in enumerate((r"PLA\+?\Z", "PLA", "PETG", "ABS", "ASA", "TPU")) if re.match(one, material)), 9)
    several = any(" " in colour[1] for colour in line["colours"])
    plain = line["line"] in (material, f"{material} Basic")
    return (family, not plain, several, line["line"].lower())


if __name__ == "__main__":
    sys.exit(main())

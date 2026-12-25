"""What an AI has for the colour of a design: one more field when it draws, and one tool for whoever wants a certain filament."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any

from ..designs import Design
from .eye import apart
from .filament import Filament, name_of, values
from .match import LIMIT, Match, nearest, plain, said, wish
from .shelf import Filaments

ROWS = 20

COLOUR: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["name", "hex"],
    "description": "What colour the thing is, so that the person sees it in the nearest real filament. If it has one in the world, that one: a lemon is lemon yellow, a flower pot terracotta. If it has several, the main one. If it has none, such as a hook or a pen holder, one that suits what it is for and where it stands: calm, and not the same each time.",
    "properties": {
        "name": {"type": "string", "description": "Such as lemon yellow. If they named a colour or a filament, everything they said about it: Bambu matte lilac."},
        "hex": {"type": "string", "description": "How it looks, in six digits, such as #f2d43a."},
        "asked": {"type": "string", "description": "Only if they named a colour or a filament for it in this message: their exact words, copied. Otherwise leave it out."},
        "material": {"enum": ["TPU"], "description": "Leave it out: then it is plain PLA. TPU only if the thing has to bend like rubber."},
    },
}
PART = {"type": "string", "description": "The name of the part, as the program gives it."}
PARTS: dict[str, Any] = {
    "type": "array",
    "maxItems": 12,
    "description": "If the thing has several named parts and they aren't all of one colour in the world: the colour of each part that differs from `colour`, which is then the one of the main part. The leaves green and the star yellow. Parts that belong together get the same one. Take as few colours as the thing needs. A part that has a colour of its own already keeps it when `colour` changes, until you give it another one here.",
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["part", "name", "hex"],
        "properties": {
            "part": PART, **COLOUR["properties"],
            "asked": {"type": "string", "description": "Only if they asked in this message for a colour of this part, or for several colours: their exact words, copied. Otherwise leave it out."},
        },
    },
}  # fmt: skip
TOOL: dict[str, Any] = {
    "name": "filaments",
    "description": "Another colour for the design, or for one `part` of it, when the person asks for one and for nothing else: give it as `colour`, and nothing has to be drawn. For several parts, call it once for each. Or find real filaments by maker, material and words, and choose one with `choose`. Not needed after `draw`, which takes the colour itself. Take temperatures and other values of a material only from its answer.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "colour": {**COLOUR, "description": "The colour they want. The nearest real filament is chosen."},
            "maker": {"type": "string", "description": "To search: such as Numakers or Bambu Lab. Leave it out for all."},
            "material": {"type": "string", "description": "To search: such as PLA, PETG or TPU."},
            "words": {"type": "string", "description": "To search: the colour and the look, such as grass green, or matte red."},
            "choose": {"type": "string", "description": "The id of the one to choose, as a search gave it."},
            "part": {**PART, "description": "With `colour` or `choose`: only this part gets it, by its name. Without it the whole design does, with all of its parts."},
        },
    },
}


def use(filaments: Filaments, design: Design, given: dict[str, Any]) -> tuple[str, Filament | None]:
    """What the AI is told, and the filament if it chose one. The person asked for it, so it stays."""

    what = "that part" if given.get("part") else "the design"
    if given.get("choose"):
        chosen = filaments.paint(design, {"id": given["choose"], "part": given.get("part")})
        return f"Chosen, and the person sees {what} in it: {about(chosen)}", chosen
    wanted = wish(given.get("colour"))
    if wanted:
        found = nearest(type(wanted)(wanted.name, wanted.hex, wanted.asked or wanted.name, wanted.bends))
        filaments.put_on(design, found.filament, given.get("part"))
        return f"The person sees {what} in {_told(found)}. {about(found.filament)}", found.filament
    found_ones, exact = filaments.search(given.get("words"), given.get("maker"), given.get("material"))
    if not found_ones:
        return "Nothing fits. Try other words, or leave out the maker or the material.", None
    rows = [{"id": one["id"], "name": name_of(one), "hex": " ".join(one["hexes"]), "values": values(one)} for one in found_ones[:ROWS]]
    says = "" if exact else "None has all of these words. These are the nearest. Tell the person that theirs is not on the list.\n"
    more = f"\nAnd {len(found_ones) - ROWS} more. Say more exactly what you look for." if len(found_ones) > ROWS else ""
    return f"{says}{json.dumps(rows, ensure_ascii=False)}{more}", None


def with_the_drawing(filaments: Filaments, design: Design, given: dict[str | None, Any], heard: Callable[[str | None], str | None], new: bool, there: Sequence[str] = ()) -> str:
    """The colours that came along with a drawing: for ``None`` the one of the design, and for the names of parts their own. What the AI should know of them, or nothing.

    ``heard`` is what the person wrote just now, as far as it may still count for this one, or ``None`` when that can't be known. ``new``: this message began the design.
    ``there`` are all parts of it: the AI gave the design a colour, and may think that they all have it now.
    """

    says: list[str] = []
    parts: dict[str, Filament] = {}
    # They chose one for all of it, and no part has another one but those they chose themselves or that the program locks
    all_theirs = design.painted and all(one.get("by_hand") or one.get("locked") for one in design.dressed.values())
    for part, colour in given.items():
        now, theirs = (design.filament, design.painted) if part is None else (design.dressed.get(part), all_theirs or design.dressed.get(part, {}).get("by_hand", False))
        fits = _fitting(filaments, now, colour, heard(part), theirs or not (new or design.filament))  # a design from before there were colours stays as it is, too
        if not fits:
            continue
        chosen, asked, told = fits
        if part is None:
            filaments.designs.paint(design, chosen, by_hand=asked)
        else:
            parts[part] = {**chosen, **({"by_hand": True} if asked else {})}
        says += [f"{f'“{part}” is shown' if part else 'Shown'} in {told}."] if told else []
    if parts:
        filaments.designs.dress(design, parts)
    kept = [(part, one) for part in there if part not in parts and (one := design.dressed.get(part)) and (one.get("by_hand") or part not in given)]
    if kept:
        named = "; ".join(f"“{part}” in {name_of(one)}{', which the person chose' if one.get('by_hand') else ''}" for part, one in kept)
        says.append(f"Not in the colour of the design, but still in one of their own: {named}. If one of them should change, give it its colour in `part_colours`, or use `filaments` with `part`. Without `part`, all of it gets one colour.")
    return " ".join(says)


def as_the_program_says(filaments: Filaments, design: Design, parts: Sequence[dict[str, Any]]) -> None:
    """The colours that the program gives its parts, as the nearest real filaments, for those that have none of their own yet.

    So a part that the person or the AI dressed keeps that, and all of it keeps the colour that the person chose for all of it.
    """

    locked(filaments, design, parts)
    given: dict[str | None, Any] = {name: colour for name, colour in by_the_program(parts).items() if name not in design.dressed}
    if given:
        with_the_drawing(filaments, design, given, lambda _part: "", True)


def locked(filaments: Filaments, design: Design, parts: Sequence[dict[str, Any]]) -> None:
    """The parts that the program locks are in its colour, whatever was chosen before, and they say why. A part that it locks no
    more keeps its filament, and the person may choose another one again."""

    changed: dict[str, Filament] = {}
    for part in parts:
        wanted = wish(part.get("colour")) if part.get("locked") else None
        if wanted:
            found = nearest(wanted) if filaments.on else None
            one = {**(found.filament if found else plain(wanted)), "locked": part["locked"]}
            changed |= {part["name"]: one} if design.dressed.get(part["name"]) != one else {}
    there = {part["name"] for part in parts if part.get("locked")}
    changed |= {name: {key: value for key, value in one.items() if key != "locked"} for name, one in design.dressed.items() if one.get("locked") and name not in there}
    if changed:
        filaments.designs.lock(design, changed)


def by_the_program(parts: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {part["name"]: part["colour"] for part in parts if part.get("colour") and not part.get("bought")}  # a bought part's colour only shows what it looks like


def _fitting(filaments: Filaments, now: Filament | None, given: Any, message: str | None, stays: bool) -> tuple[Filament, bool, str] | None:
    """The filament for what the AI has in mind, whether the person asked for it, and how to tell it. Nothing when all stays as it is."""

    wanted = wish(given)
    if not wanted:
        return None
    asked = bool(wanted.asked) and (message is None or said(wanted.asked, message))
    if not asked:
        wanted = type(wanted)(wanted.name, wanted.hex, "", wanted.bends)
        if stays:
            return None
        if now and now["maker"] and filaments.on and apart(now["hexes"][0], wanted.hex) <= LIMIT and now["material"].startswith("TPU") == wanted.bends:
            return None  # it is still that colour, and need not jump to its neighbour
    found = nearest(wanted) if filaments.on else None
    return found.filament if found else plain(wanted), asked, _told(found) if found else ""


def _told(found: Match) -> str:
    says = name_of(found.filament)
    if found.without:
        says += f". There is none with {found.without} there, so tell them"
    if found.nearer:
        says += f". It looks clearly different from what they described. Nearer is {name_of(found.nearer)}: tell them, and let them choose"
    return says


def about(one: Filament) -> str:
    """For the AI: walls and room between parts depend on the material, but only what is in the data is known of it."""

    return f"{name_of(one)}: {values(one)}. Choose walls and clearances that suit this material, and keep to these values: the data says nothing about its strength or how much it shrinks."

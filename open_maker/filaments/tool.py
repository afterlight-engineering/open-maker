"""What an AI has for the colour of a design: one more field when it draws, and one tool for whoever wants a certain filament."""

from __future__ import annotations

import json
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
TOOL: dict[str, Any] = {
    "name": "filaments",
    "description": "Another colour for the design, when the person asks for one and for nothing else: give it as `colour`, and nothing has to be drawn. Or find real filaments by maker, material and words, and choose one with `choose`. Not needed after `draw`, which takes the colour itself. Take temperatures and other values of a material only from its answer.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "colour": {**COLOUR, "description": "The colour they want. The nearest real filament is chosen."},
            "maker": {"type": "string", "description": "To search: such as Numakers or Bambu Lab. Leave it out for all."},
            "material": {"type": "string", "description": "To search: such as PLA, PETG or TPU."},
            "words": {"type": "string", "description": "To search: the colour and the look, such as grass green, or matte red."},
            "choose": {"type": "string", "description": "The id of the one to choose, as a search gave it."},
        },
    },
}


def use(filaments: Filaments, design: Design, given: dict[str, Any]) -> tuple[str, Filament | None]:
    """What the AI is told, and the filament if it chose one. The person asked for it, so it stays."""

    if given.get("choose"):
        chosen = filaments.paint(design, {"id": given["choose"]})
        return f"Chosen, and the person sees the design in it: {about(chosen)}", chosen
    wanted = wish(given.get("colour"))
    if wanted:
        found = nearest(type(wanted)(wanted.name, wanted.hex, wanted.asked or wanted.name, wanted.bends))
        filaments.designs.paint(design, found.filament, by_hand=True)
        return f"The person sees the design in {_told(found)}. {about(found.filament)}", found.filament
    found_ones, exact = filaments.search(given.get("words"), given.get("maker"), given.get("material"))
    if not found_ones:
        return "Nothing fits. Try other words, or leave out the maker or the material.", None
    rows = [{"id": one["id"], "name": name_of(one), "hex": " ".join(one["hexes"]), "values": values(one)} for one in found_ones[:ROWS]]
    says = "" if exact else "None has all of these words. These are the nearest. Tell the person that theirs is not on the list.\n"
    more = f"\nAnd {len(found_ones) - ROWS} more. Say more exactly what you look for." if len(found_ones) > ROWS else ""
    return f"{says}{json.dumps(rows, ensure_ascii=False)}{more}", None


def with_the_drawing(filaments: Filaments, design: Design, given: Any, message: str | None, new: bool) -> str:
    """The colour that came along with a drawing. What the AI should know of it, or nothing.

    ``message`` is what the person wrote just now, or ``None`` when that can't be known. ``new``: this message began the design.
    """

    wanted = wish(given)
    if not wanted:
        return ""
    asked = bool(wanted.asked) and (message is None or said(wanted.asked, message))
    if not asked:
        wanted = type(wanted)(wanted.name, wanted.hex, "", wanted.bends)
        if design.painted or not (new or design.filament):  # theirs stays, and so does a design from before there were colours
            return ""
        now = design.filament
        if now and now["maker"] and filaments.on and apart(now["hexes"][0], wanted.hex) <= LIMIT and now["material"].startswith("TPU") == wanted.bends:
            return ""  # it is still that colour, and need not jump to its neighbour
    found = nearest(wanted) if filaments.on else None
    filaments.designs.paint(design, found.filament if found else plain(wanted), by_hand=asked)
    return f"Shown in {_told(found)}." if found else ""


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

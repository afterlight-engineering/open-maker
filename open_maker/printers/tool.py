"""Look up the model the person named in the factory profiles on this computer."""

from typing import Any

from ..engine.errors import MakerError
from . import printer

SLICERS = ("OrcaSlicer", "Bambu Studio")
TOOL = {
    "name": "printer",
    "description": "Look up a model in installed slicers. Set choose=true to select a printer or switch slicers for this design without resizing. Never slices or sends a print.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "model": {"type": "string", "description": "Full printer name or model number. Omit to switch slicers for the current printer."},
            "slicer": {"type": "string", "enum": list(SLICERS), "description": "Only if the person specified a slicer."},
            "choose": {"type": "boolean", "description": "Set only when asked to use this printer or slicer. Otherwise just look it up."},
        },
    },
}


def find(given: dict[str, Any], current: printer.Printer | None) -> printer.Printer:
    model, slicer = given.get("model"), given.get("slicer")
    if "model" not in given and slicer and current:
        model = current["name"]
    if (not isinstance(model, str) or not model.strip() or len(model) > 160 or given.keys() - {"model", "slicer", "choose"}
            or not isinstance(given.get("choose", False), bool) or "slicer" in given and slicer not in SLICERS):
        raise MakerError(422, "bad_printer", "Give a printer model and, if requested, OrcaSlicer or Bambu Studio.")
    query = model.strip().casefold()
    rows = [row for source in SLICERS if not slicer or slicer == source for row in printer.native(source)[1]]
    matches = [row for row in rows if row["name"].casefold() == query]
    if not matches and "model" in given and any(letter.isdigit() for letter in query):
        matches = [row for row in rows if row["name"].casefold().endswith(" " + query)]
    if not matches:
        where = slicer or "the installed slicers"
        raise MakerError(404, "unknown_printer", f"No matching printer profile found in {where}. Check the model name.")
    if len({row["name"] for row in matches}) > 1:
        raise MakerError(422, "ambiguous_printer", "Several printers match. Ask for the full make and model.")
    usable = [row for row in matches if not row.get("unavailable")]
    if not usable:
        raise MakerError(422, "unsupported_printer", "The slicer lists this model, but Open Maker can’t use its profile.")
    preferred = next((row for row in usable if current and row["slicer"] == current.get("slicer")), None)
    if not preferred and any(row["size"] != usable[0]["size"] for row in usable):
        raise MakerError(422, "ambiguous_slicer", "The slicers give different build volumes. Ask which slicer to use.")
    # As in the picker, recheck the installed profile and keep only its name, slicer, kind and measurements.
    if not (profile := printer.sound(preferred or usable[0])):
        raise MakerError(409, "printer_changed", "The profile changed. Look it up again.")
    return profile

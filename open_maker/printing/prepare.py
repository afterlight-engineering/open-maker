"""A chat edit goes through the same Prepare controls as an edit by hand."""

from typing import Any

from ..engine.errors import MakerError
from ..engine.geometry import is_number
from . import process


def _control(field: dict[str, Any]) -> dict[str, Any]:
    if choices := field.get("choices"):
        return {"type": "string", "enum": list(choices)}
    return {"type": "integer" if field["step"] == 1 else "number", "minimum": field["min"], "maximum": field["max"],
            "description": f"{field['label']} {field['unit']}, step {field['step']}"}


_LAYOUT = {
    "action": {"type": "string", "enum": ["add", "duplicate", "move"]},
    "object": {"type": "string", "description": "Part name. Omit for the selected object."},
    "copy": {"type": "integer", "minimum": 1, "maximum": 64, "description": "Which occurrence of this object, counting from one."},
    "plate": {"type": "integer", "minimum": 1, "maximum": 64, "description": "Destination plate."},
    "x": {"type": "number"},
    "y": {"type": "number"},
}
TOOL = {
    "name": "prepare",
    "description": (
        "Request one change to the shown design in Prepare, for review. Choose a nozzle first in a separate call. "
        "Use layout to add an empty plate, duplicate or move an object. Optional x and y are its centre in mm from the lower left. "
        "Or set process values, supports and brim. The page checks against the chosen profile. Only when explicitly asked to slice, send slice=selected or slice=all as a separate final call. Never prints."
    ),
    "input_schema": {
        "type": "object", "additionalProperties": False,
        "properties": {
            "slice": {"type": "string", "enum": ["selected", "all"]},
            "layout": {"type": "object", "required": ["action"], "properties": _LAYOUT, "additionalProperties": False},
            "nozzle": {"type": "number", "description": "Nozzle diameter in millimetres."},
            "process": {"type": "object", "properties": {key: _control(field) for key, field in process.FIELDS.items()}, "additionalProperties": False},
            "supports": {"type": "boolean"},
            "brim": {"type": "boolean"},
        },
    },
}


def _placement(layout: Any) -> bool:
    if not isinstance(layout, dict) or layout.keys() - _LAYOUT.keys():
        return False
    action = layout.get("action")
    if action == "add":
        return len(layout) == 1
    if action not in ("move", "duplicate") or action == "move" and not ("plate" in layout or "x" in layout):
        return False
    name = layout.get("object")
    if "object" in layout and (not isinstance(name, str) or not name.strip() or len(name) > 160 or not name.isprintable()):
        return False
    if any(type(layout[key]) is not int or not 1 <= layout[key] <= 64 for key in ("plate", "copy") if key in layout):
        return False
    return ("x" in layout) == ("y" in layout) and all(is_number(layout[key]) and 0 <= layout[key] <= 10000 for key in ("x", "y") if key in layout)


def validate(given: dict[str, Any]) -> str:
    if given.keys() == {"slice"} and given["slice"] in ("selected", "all"):
        return "Slice all plates" if given["slice"] == "all" else "Slice the selected plate"
    if "layout" in given and len(given) == 1 and _placement(given["layout"]):
        return {"add": "Add a plate", "move": "Move an object", "duplicate": "Duplicate an object"}[given["layout"]["action"]]
    if "nozzle" in given and len(given) == 1 and is_number(given["nozzle"]) and 0 < given["nozzle"] <= 10:
        return f"Use a {given['nozzle']:g} mm nozzle"
    if (given and not given.keys() - {"process", "supports", "brim"}
            and all(type(given[key]) is bool for key in ("supports", "brim") if key in given)
            and ("process" not in given or process.validate(given["process"], [{"key": key} for key in process.FIELDS]))):
        return "Change slice settings"
    raise MakerError(422, "prepare_edit", "Request one plate edit, a nozzle diameter or supported slice settings.")

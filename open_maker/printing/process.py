"""The process values a slicer may expose to the Print panel."""

import math
from typing import Any

from ..engine.errors import MakerError
from ..engine.geometry import is_number


def _choices(label: str, group: str, **values: str) -> dict[str, Any]:
    return {"label": label, "group": group, "choices": values}


def _number(label: str, group: str, minimum: float, maximum: float, step: float, unit: str = "") -> dict[str, Any]:
    return {"label": label, "group": group, "min": minimum, "max": maximum, "step": step, "unit": unit}


FIELDS = {
    "layer_height": _number("Layer height", "Quality", 0.08, 0.28, 0.01, "mm"),
    "wall_loops": _number("Walls", "Walls and infill", 1, 8, 1),
    "sparse_infill_density": _number("Infill", "Walls and infill", 0, 100, 1, "%"),
    "fuzzy_skin": _choices("Fuzzy skin", "Surface", none="Off", external="Outer contour", all="Contour and holes", allwalls="All walls"),
    "fuzzy_skin_thickness": _number("Fuzzy skin thickness", "Surface", 0.01, 1, 0.01, "mm"),
    "fuzzy_skin_point_distance": _number("Fuzzy skin point distance", "Surface", 0.1, 2, 0.05, "mm"),
    "seam_position": _choices("Seam position", "Surface", aligned="Aligned", nearest="Nearest", back="Back", random="Random"),
    "ironing_type": _choices("Ironing", "Surface", **{"no ironing": "Off", "top": "Top surfaces", "topmost": "Topmost surface", "solid": "All solid layers"}),
    "wall_generator": _choices("Wall generator", "Walls and infill", classic="Classic", arachne="Arachne"),
    "top_shell_layers": _number("Top shell layers", "Walls and infill", 0, 20, 1),
    "bottom_shell_layers": _number("Bottom shell layers", "Walls and infill", 0, 20, 1),
    "sparse_infill_pattern": _choices("Infill pattern", "Walls and infill", grid="Grid", gyroid="Gyroid", honeycomb="Honeycomb", lightning="Lightning"),
    "outer_wall_speed": _number("Outer wall speed", "Speed", 5, 500, 1, "mm/s"),
    "inner_wall_speed": _number("Inner wall speed", "Speed", 5, 500, 1, "mm/s"),
    "sparse_infill_speed": _number("Infill speed", "Speed", 5, 500, 1, "mm/s"),
    "top_surface_speed": _number("Top surface speed", "Speed", 5, 500, 1, "mm/s"),
    "bridge_speed": _number("Bridge speed", "Speed", 5, 300, 1, "mm/s"),
    "internal_solid_infill_speed": _number("Solid infill speed", "Speed", 5, 500, 1, "mm/s"),
    "initial_layer_speed": _number("First layer speed", "Speed", 5, 150, 1, "mm/s"),
    "support_threshold_angle": _number("Support threshold angle", "Supports and adhesion", 0, 90, 1, "°"),
    "support_interface_top_layers": _number("Top interface layers", "Supports and adhesion", 0, 10, 1),
    "support_interface_bottom_layers": _number("Bottom interface layers", "Supports and adhesion", 0, 10, 1),
    "support_top_z_distance": _number("Support top gap", "Supports and adhesion", 0, 1, 0.01, "mm"),
    "support_bottom_z_distance": _number("Support bottom gap", "Supports and adhesion", 0, 1, 0.01, "mm"),
    "brim_width": _number("Brim width", "Supports and adhesion", 0, 30, 0.1, "mm"),
}


def capabilities(here: dict[str, Any]) -> dict[str, Any]:
    """Without a declaration the plugin takes a model 3MF and a preset, as in the original contract."""
    offered = here.get("capabilities", {"schema": 1})
    error = MakerError(502, "slicer_schema", "This slicer uses an unsupported settings format.")
    if not isinstance(offered, dict) or type(offered.get("schema")) is not int or offered["schema"] != 1:
        raise error
    kind, names = offered.get("input", "3mf"), offered.get("options", [])
    if kind not in ("stl", "3mf") or not isinstance(names, list) or len(names) > 512 or not all(isinstance(name, str) for name in names):
        raise error
    return {"schema": 1, "input": kind, "options": [{"key": key, **field} for key, field in FIELDS.items() if key in names]}


def validate(given: Any, options: list[dict[str, Any]]) -> dict[str, Any]:
    """An AI recommendation and a manual edit pass exactly the same checks."""
    allowed = {field["key"] for field in options}
    if not isinstance(given, dict) or any(key not in allowed or not _valid(value, FIELDS[key]) for key, value in given.items()):
        raise MakerError(422, "slice_process", "Choose settings supported by the selected slicer.")
    return dict(given)


def _valid(value: Any, field: dict[str, Any]) -> bool:
    if choices := field.get("choices"):
        return isinstance(value, str) and value in choices
    if not is_number(value) or not field["min"] <= value <= field["max"]:
        return False
    if field["step"] == 1:
        return type(value) is int
    steps = (value - field["min"]) / field["step"]
    return math.isclose(steps, round(steps), abs_tol=1e-9, rel_tol=0)


def defaults(profile: dict[str, Any]) -> dict[str, Any]:
    """Only report controls with a single inherited value we can represent."""
    result: dict[str, Any] = {}
    for key, field in FIELDS.items():
        if key in ("layer_height", "wall_loops", "sparse_infill_density"):
            continue  # supplied by the selected preset
        value = profile.get(key)
        if isinstance(value, list) and value and all(one == value[0] for one in value):
            value = value[0]
        if not isinstance(value, str):
            continue
        if "choices" not in field:
            try:
                value = float(value)
            except ValueError:
                continue
            if value.is_integer():
                value = int(value)
        if _valid(value, field):
            result[key] = value
    # Both adapters apply this width when turning on the brim.
    result["brim_width"] = 5
    return result

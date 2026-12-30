"""What an external agent may plan for a saved design. No files, plugin commands or AI advice."""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, Any

from ..designs import _ID
from ..engine.errors import MakerError
from ..parts import turn as parts
from ..printers import printer
from . import slicers
from .slicers.settings import USES, _name
from .sockets import Profiled

if TYPE_CHECKING:
    from ..designs import Design, Designs, Version
    from .registry import Session

FIELDS = {"design", "number", "expected_printer", "slicer", "nozzle", "material", "filament_profile", "plate_type", "use", "supports", "brim"}


def validate(given: dict[str, Any]) -> None:
    """Only accept a machine name to match. An agent cannot change it here."""
    design = given.get("design")
    error = MakerError(422, "slice_settings", "Check the design and slice settings.")
    if given.keys() - FIELDS or not isinstance(design, str) or len(design) > 80 or not _ID.fullmatch(design):
        raise error
    if "number" in given and (type(given["number"]) is not int or given["number"] < 1):
        raise error
    if "nozzle" in given and (type(given["nozzle"]) not in (int, float) or not 0 < given["nozzle"] <= 10):
        raise error
    if any(key in given and type(given[key]) is not bool for key in ("supports", "brim")):
        raise error
    if any(key in given and not _name(given[key]) for key in ("expected_printer", "filament_profile", "material", "plate_type")):
        raise error
    if ("slicer" in given and given["slicer"] not in tuple(slicers.bambu.SLICERS)) or given.get("use", "every_day") not in tuple(USES):
        raise error


def changed() -> MakerError:
    return MakerError(409, "slicing_changed", "The design, printer or settings changed. Plan the slice again.")


def checks(designs: Designs, design: Design, version: Version, chosen: printer.Printer) -> dict[str, Any]:
    rows = parts.rows(designs, design, version, printer.room(chosen))
    issues = [row for row in rows if row["status"] != "good"]
    # Match Prepare. A fit between parts (fit-1-2) is not a printer size check (fits-1).
    blockers = [row for row in issues if re.fullmatch(r"(solid|fits)(-\d+)?", row["id"])]
    issues.sort(key=lambda row: row not in blockers)
    result: dict[str, Any] = {"checks": issues[:24], "checks_omitted": max(0, len(issues) - 24)}
    if not rows or blockers:
        result.update(state="blocked", code="print_checks" if rows else "checks_unavailable")
    return result


def resolve(session: Session, given: dict[str, Any], design: Design, version: Version, chosen: printer.Printer) -> dict[str, Any]:
    """Fill in this plan's private settings from one factory session. Return only display facts."""
    adapter = session.adapter
    if not isinstance(adapter, Profiled):
        raise MakerError(422, "slicing_profile", "Choose an installed slicer in Prepare.")
    model = chosen["name"]
    nozzle = adapter.nozzle(model)
    if given.get("nozzle", nozzle) != nozzle:
        return {"state": "needs_input", "code": "slicing_nozzle", "nozzles": [nozzle]}

    # Each object may have a saved filament. Never turn two materials into one batch.
    filaments = [design.dressed.get(part["name"], design.filament) for part in version.parts] or [design.filament]
    materials = {one["material"] for one in filaments if one and one.get("material")}
    profiles = {one["profile"] for one in filaments if one and one.get("profile")}
    if len(materials) > 1 or len(profiles) > 1:
        return {"state": "blocked", "code": "mixed_filaments"}
    if materials and "material" in given and given["material"] not in materials:
        return {"state": "needs_input", "code": "slicing_material", "materials": [name for name in materials if _name(name)]}

    choices = [row for row in adapter.filaments(model) if row.get("plates") != []]
    profile = given.get("filament_profile") or next(iter(profiles), None)
    material = given.get("material") or next(iter(materials), None)
    if not material and not profile:
        material = "PLA"
    selected = next((row for row in choices if (not material or material == row["material"])
                     and (not profile or profile == row["name"])), None)
    if not selected:
        return {"state": "needs_input", "code": "slicing_material",
                "filaments": [{"material": row["material"], "name": row["name"]} for row in choices[:12]],
                "filaments_omitted": max(0, len(choices) - 12)}
    surfaces = selected.get("plates", [])
    if "plate_type" in given and given["plate_type"] not in surfaces:
        return {"state": "needs_input", "code": "slicing_plate", "plate_types": surfaces}
    assumptions = ["Using the saved design and automatic placement. Check the physical spool and colour before printing."]
    defaults = [name for name in ("nozzle", "material", "filament_profile", "plate_type", "use") if name not in given]
    if surfaces:
        given.setdefault("plate_type", surfaces[0])
    else:
        assumptions.append("The surface is set by the slicer. Check it in the completed file.")
    if defaults:
        assumptions.append("Using defaults for " + ", ".join(name.replace("_", " ") for name in defaults) + ".")
    colours = {one["hexes"][0] for one in filaments if one and one.get("hexes")}
    if len(colours) == 1:
        given["colour"] = colours.pop()
    elif colours:
        assumptions.append("The saved colours differ. The same filament profile will be used on every plate.")
    given.update(nozzle=nozzle, material=selected["material"], filament_profile=selected["name"])
    preset = USES[given.setdefault("use", "every_day")]
    height = float(preset["layer_height"])
    if isinstance(adapter, slicers.Native):
        limits = adapter.layer_height(model)
        height = max(limits["min"], min(limits["max"], height))
        if height != float(preset["layer_height"]):
            assumptions.append(f"Adjusted layer height to {height:g} mm for this nozzle.")
    values = {"layer_height": height, "wall_loops": int(preset["wall_loops"]),
              "sparse_infill_density": int(preset.get("sparse_infill_density", "15%").rstrip("%"))}
    given["process"] = {field["key"]: values[field["key"]] for field in session.info["options"] if field["key"] in values}
    return {"assumptions": assumptions, "automatic": [key for key in ("supports", "brim") if key not in given]}


def stamp(*inputs: object) -> str:
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def capture(given: dict[str, Any], layout: dict[str, Any], folder: str, state: str, revision: str, engine: str) -> dict[str, Any]:
    setup = {key: value for key, value in given.items() if key not in ("plate", "all_plates", "background")}
    rows = [{**row, "objects": len(row["parts"]) or 1, "supports": setup.get("supports", row["supports"]),
             "brim": setup.get("brim", row["brim"])} for row in layout["plates"]]
    return {"setup": setup, "arrangement": layout["arrangement"], "plates": rows,
            "source": stamp(folder, state), "stamp": stamp(revision, engine, setup, layout)}

"""The installed desktop slicers use the same Print controls as a slicer plugin."""

import hashlib
import json
import re
import secrets
from dataclasses import asdict, replace
from io import BytesIO
from pathlib import Path
from typing import Any

from ...engine.errors import MakerError
from .. import process as controls
from ..sockets import Use
from . import bambu, catalog, colours
from .settings import PLATE_FIELDS, PLATES, USES, Presets, _name, compatible, layer_limits


def installed() -> dict[str, bambu.InstalledSlicer]:
    return {name: engine for name in bambu.SLICERS if (engine := bambu.available(name))}


def _single(value: Any) -> str:
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    return value if _name(value) else ""


def _temperature(value: Any) -> str:
    number = _single(value)
    return number if number.isascii() and number.isdigit() and int(number) > 0 else ""


def _bed_warning(engine: str, project: dict[str, Any], profile: str) -> str:
    """Report only the setpoints exported by the slicer for this surface."""
    plate = project.get("curr_bed_type")
    field = next((key for key, name in PLATES.items() if name == plate), None)
    if not field:
        return f"High bed temperature. {engine} flagged the bed setting for {profile}."
    first = _temperature(project.get(field + "_initial_layer"))
    other = _temperature(project.get(field))
    if first and first == other:
        setting = f"{first} °C"
    elif first:
        setting = f"{first} °C on the first layer"
        if other:
            setting += f" and {other} °C after that"
    elif other:
        setting = f"{other} °C after the first layer"
    else:
        return f"High bed temperature. {engine} flagged the {plate} setting for {profile}."
    return f"High bed temperature. {engine} set the {plate} to {setting} for {profile}."


def _plates(presets: Presets, filament: dict[str, Any]) -> list[str] | None:
    if not any(key in filament for key in PLATE_FIELDS):
        return None

    choices = [name for key, name in PLATES.items() if _temperature(filament.get(key))
               and _temperature(filament.get(key + "_initial_layer", filament[key]))]
    preferred = presets.process.get("curr_bed_type") or presets.machine.get("default_bed_type")
    return sorted(choices, key=lambda name: name != preferred)


def _material(presets: Presets, material: str, profile: str | None = None) -> Presets:
    for filament in presets.filaments:
        if (profile is None or filament["name"] == profile) and _single(filament.get("filament_type")) == material:
            return replace(presets, filaments=(filament,))
    raise MakerError(422, "slicing_material", "This printer profile has no matching filament. Choose another material or slicer.")


class Native:
    def __init__(self, engine: bambu.InstalledSlicer) -> None:
        self.engine = engine
        self.running = bambu.Running()
        self._version = ""
        self.reviewed = b""
        self.configure()

    def here(self) -> dict[str, Any]:
        self._version = self.engine.version(self.running)
        return {"name": self.engine.name, "version": self._version,
                "capabilities": {"schema": 1, "input": "3mf", "options": list(controls.FIELDS)}}

    def close(self) -> None:
        self.running.close()

    def configure(self, *, filament_profile: str | None = None, plate_type: str | None = None,
                  colour: str | None = None, arranged: bool = False) -> None:
        self._token = ""
        if colour is not None and (not isinstance(colour, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", colour)):
            raise MakerError(422, "slicing_colour", "Choose a filament colour.")
        self._profile, self._plate = filament_profile, plate_type
        self._colour, self._arranged = colour.upper() if colour else None, arranged

    def nozzle(self, model: str) -> float:
        return self.engine.model(model).row["nozzles"][0]

    def layer_height(self, model: str) -> dict[str, float]:
        low, high = layer_limits(self.engine.model(model).presets(""))
        field = controls.FIELDS["layer_height"]
        return {"min": max(low, field["min"]), "max": min(high, field["max"])}

    def volume(self, model: str) -> list[float]:
        return list(self.engine.model(model).row["size"])

    def exclusions(self, model: str) -> list[tuple[float, float, float, float]]:
        return catalog.exclusions(self.engine.model(model).machine)

    def revision(self, model: str, material: str) -> str:
        presets = self.base(model, material)
        versions = []
        for file in (Path(self.engine.command[0]), *presets.bundles):
            stat = file.stat()
            versions.append((str(file), stat.st_size, stat.st_mtime_ns))
        return hashlib.sha256(json.dumps([self.engine.name, versions, asdict(presets)], default=str, sort_keys=True).encode()).hexdigest()

    def filaments(self, model: str) -> list[dict[str, Any]]:
        """Only send compatible display metadata. Paths and slicer configuration stay local."""
        factory = self.engine.model(model)
        presets = factory.presets("")
        palette = colours.palette(self.engine.profiles)
        choices: dict[str, dict[str, Any]] = {}
        for page in presets.filaments:
            name = page["name"]
            material = _single(page.get("filament_type"))
            if material and name not in choices:
                choices[name] = {"name": name, "material": material}
                if (plates := _plates(presets, page)) is not None:
                    choices[name]["plates"] = plates
                if vendor := _single(page.get("filament_vendor")):
                    choices[name]["vendor"] = vendor
                    if vendor == "Bambu Lab" and (swatches := colours.swatches(page, factory, palette)):
                        choices[name]["colours"] = [{**one, "material": material} for one in swatches]
        return list(choices.values())

    def check_profile(self, model: str, material: str) -> None:
        """Check the same installed profiles as slice without launching a process."""
        self.base(model, material)

    def base(self, model: str, material: str) -> Presets:
        presets = self.engine.presets(model, None, False, False, material)
        presets = _material(presets, material, self._profile)
        plates = _plates(presets, presets.filaments[0])
        if plates == [] or (self._plate is not None and (not plates or self._plate not in plates)):
            raise MakerError(422, "slicing_plate", "Choose a build plate that supports this filament.")
        if plates:
            presets.process["curr_bed_type"] = self._plate or plates[0]
        return replace(presets, colour=self._colour, arranged=self._arranged)

    def check_infill(self, model: str, material: str, edits: dict[str, Any]) -> None:
        if self.engine.name == "Bambu Studio" and edits.get("sparse_infill_density") == 100:
            pattern = edits.get("sparse_infill_pattern") or self.base(model, material).process.get("sparse_infill_pattern")
            if pattern not in ("rectilinear", "monotonic", "monotonicline", "concentric"):
                raise MakerError(422, "slicing_infill", "This Bambu Studio infill pattern needs a density below 100%. Choose 99% or less.")

    def settings(self, printer: dict[str, Any], material: str, use: Use, *, process: dict[str, Any]) -> str:
        self._token = ""
        edits = controls.validate(process, [{"key": key} for key in controls.FIELDS])
        self.check_infill(printer["name"], material, edits)
        presets = self.base(printer["name"], material)
        values = {**USES[use], **{key: value if isinstance(value, str) else f"{value:g}" for key, value in edits.items()}}
        if "sparse_infill_density" in edits:
            values["sparse_infill_density"] += "%"
        if not compatible(presets, values):
            raise MakerError(422, "slicing_incompatible", "Choose a layer height that fits this nozzle.")
        for key, value in values.items():
            default = presets.process.get(key)
            if isinstance(default, list):
                presets.process[key] = [value] * len(default)
            elif default is None and key.endswith("_speed"):
                presets.process[key] = [value]
            else:
                presets.process[key] = value
        self._setup = (printer["name"], material, presets, values)
        self._token = secrets.token_hex(16)
        return self._token

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict[str, Any]:
        if not self._token or settings != self._token:
            raise MakerError(409, "slicing_changed", "The settings changed. Check them and slice again.")
        mesh, = files
        model, material, presets, values = self._setup
        process = dict(presets.process, enable_support="1" if supports else "0", brim_type="outer_only" if brim else "no_brim")
        if brim:
            process["brim_width"] = values.get("brim_width", "5")
        presets = replace(presets, process=process)
        source = mesh.read_bytes()
        self.reviewed = b""
        output, data, result = self.engine.prepare(source, mesh.parent, presets, self.running)
        if not result["version"] or self._version and result["version"] != self._version:
            raise MakerError(409, "slicing_changed", "The exported slicer version doesn’t match. Check the slicer and try again.")
        with BytesIO(data) as export:
            bambu.verify_objects(source, export, result["layers"], self.running.cancelled)
            project = bambu.verify_profile(export, presets, model, material)
        required = [*values, "enable_support", "support_type", "brim_type", "print_sequence", "post_process"]
        if brim:
            required.append("brim_width")
        if any(project.get(key) != process[key] for key in required):
            raise MakerError(422, "slicing_settings", "The sliced file doesn’t match the requested settings. Review the setup and slice again.")
        # Keep the slicer's warnings except the notice about traditional A1 time-lapse.
        warnings = [warning for warning in result["warnings"] if not (model == "Bambu Lab A1" and warning == "not support traditional timelapse")]
        exported = _single(project.get("filament_colour")).upper()
        if presets.colour and re.fullmatch(r"#[0-9A-F]{6}", exported) and exported != presets.colour:
            warnings.append(f"{self.engine.name} kept its own filament colour in the file.")
        high_bed = "bed temperature too high than filament"
        if high_bed in warnings:
            warnings[warnings.index(high_bed)] = _bed_warning(self.engine.name, project, presets.filaments[0]["name"])
        profile = {"printer": project["printer_model"], "filament": presets.filaments[0]["name"],
                   "nozzle": project["nozzle_diameter"][0], "plate": _single(project.get("curr_bed_type"))}
        self.reviewed = data
        return {"file": output.name, "profile": profile, **result, "warnings": warnings, "supports_seconds": 0}

"""Pack the native slicers' reviewed output as one print-only .gcode.3mf."""

from __future__ import annotations

import json
import shutil
import zlib
from io import BytesIO
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from ...engine.errors import MakerError
from ...words import understood
from . import toolpath

if TYPE_CHECKING:
    from ..jobs import Artifact

# Each slicer invocation has one plate. Only copy known assets, never archive paths
# supplied by metadata. In particular the objects in plate one's project are not
# the model for the entire batch.
_ASSETS = ("plate_1.gcode", "plate_1.gcode.md5", "plate_1.json", "plate_1.png", "plate_1_small.png",
           "plate_no_light_1.png", "top_1.png", "pick_1.png")
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_BAMBU = "http://schemas.bambulab.com/package/2021"


def _read(source: ZipFile, name: str) -> str:
    if source.getinfo(name).file_size > 4 * 1024**2:
        raise ValueError
    return source.read(name).decode("utf-8")


def _xml(source: ZipFile, name: str) -> ET.Element:
    text = _read(source, name)
    if "<!" in text:
        raise ValueError
    return ET.fromstring(text)  # noqa: S314 - bounded UTF-8 and no declarations or entities


def _write(output: ZipFile, name: str, root: ET.Element) -> None:
    output.writestr(name, ET.tostring(root, encoding="utf-8", xml_declaration=True))


def _project(source: ZipFile, output: ZipFile) -> None:
    # Like SkipModel in the desktop apps, keep the producer/version and an
    # empty build. Sliced files open in the toolpath viewer, not for reslicing.
    model = ET.Element("model", {"unit": "millimeter", "xmlns": _CORE, "xmlns:BambuStudio": _BAMBU})
    for meta in _xml(source, "3D/3dmodel.model").findall(f"{{{_CORE}}}metadata"):
        meta.tag = "metadata"
        model.append(meta)
    ET.SubElement(model, "resources")
    ET.SubElement(model, "build")
    _write(output, "3D/3dmodel.model", model)
    for name in ("[Content_Types].xml", "_rels/.rels", "Metadata/project_settings.config"):
        output.writestr(name, _read(source, name))


def _index(plate: ET.Element, key: str, number: int) -> None:
    field, = plate.findall(f"metadata[@key='{key}']")
    field.set("value", str(number))


def combine(items: list[Artifact], output: ZipFile) -> None:
    settings = ET.Element("config")
    info = ET.Element("config")
    links = ET.Element("Relationships", xmlns=_REL)
    sequences = {}
    try:
        for number, item in enumerate(items, 1):
            with ZipFile(BytesIO(item.data)) as source:
                toolpath.check_archive(source)
                summary = _xml(source, "Metadata/slice_info.config")
                if number == 1:
                    _project(source, output)
                    info.extend(summary.findall("header"))
                plate, = _xml(source, "Metadata/model_settings.config").findall("plate")
                stats, = summary.findall("plate")
                _index(plate, "plater_id", number)
                _index(stats, "index", number)
                names = {"Metadata/" + name: "Metadata/" + name.replace("_1", f"_{number}") for name in _ASSETS}
                gcode = names[toolpath.GCODE]
                for field in plate.findall("metadata"):
                    value = field.get("value", "")
                    if value in names:
                        field.set("value", names[value])
                if plate.find(f"metadata[@key='gcode_file'][@value='{gcode}']") is None:
                    raise ValueError
                settings.append(plate)
                info.append(stats)
                ET.SubElement(links, "Relationship", Target="/" + gcode, Id=f"rel-{number}", Type=_BAMBU + "/gcode")
                if "Metadata/filament_sequence.json" in source.namelist():
                    sequence = understood(_read(source, "Metadata/filament_sequence.json"))
                    sequences[f"plate_{number}"] = sequence["plate_1"]
                for original, destination in names.items():
                    if original != toolpath.GCODE and original not in source.namelist():
                        continue
                    with source.open(original) as src, output.open(destination, "w") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
        _write(output, "Metadata/model_settings.config", settings)
        _write(output, "Metadata/slice_info.config", info)
        _write(output, "Metadata/_rels/model_settings.config.rels", links)
        if sequences:
            output.writestr("Metadata/filament_sequence.json", json.dumps(sequences, allow_nan=False))
    except (BadZipFile, KeyError, TypeError, ValueError, RuntimeError, ET.ParseError, EOFError, zlib.error) as exc:
        raise MakerError(422, "slice_batch", "Couldn’t combine these plates. Download the individual sliced files.") from exc

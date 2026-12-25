"""What one takes away of a design in several parts: a 3MF with all of them on the bed, or an STL for each."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from typing import Any
from xml.sax.saxutils import escape

from ..checks import BED_MM
from ..engine.geometry import binary_stl, viewer_mesh
from ..filaments.filament import Filament
from ..files import MADE_WITH, file_name, materials_of, pack
from . import printing
from .bed import laid, lying
from .named import Part

BETWEEN_BEDS_MM = 40.0
_MESHES = "/3D/Objects/object_1.model"
_SPACES = (
    'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
    'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"'
)
_RELATED = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Target="{_MESHES}" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
)


def three_mf(parts: Sequence[Part], title: str, bed: tuple[float, float, float] = BED_MM, filament: Filament | None = None, dressed: Mapping[str, Filament] | None = None, settings: Mapping[str, Any] | None = None) -> bytes:
    """Each part is an object with its name, lying as it is printed, in ``filament`` or in its own. No two of them touch.

    A 3MF knows one bed. What doesn't fit on it any more lies beside it, where every slicer shows it.

    It is written as Bambu Studio writes a project, which OrcaSlicer reads as well: each part on the slot of its filament. When
    the design says how it is printed (``settings``: its ``PRINT``, and ``print`` of
    its parts), the printer and the slots come along with those settings (printing.py). Other slicers read the shapes and the
    colours of the materials.
    """

    worn = [(dressed or {}).get(part.name, filament) for part in parts]
    slots = _slots(worn)
    lying = laid(parts, bed).parts
    # what the shape needs and the design doesn't say, then what the part says itself (printing.py)
    chosen = [{key: value for key, value in printing.wanted(triangles).items() if key not in (settings or {})} | (part.printing or {}) for (_, triangles, _), part in zip(lying, parts, strict=True)]
    settled = (bool(settings) or any(chosen)) and printing.fits(slots)
    meshes, objects, items, configured, instances = [], [], [], [], []
    material, painted = materials_of(worn, 2 * len(parts) + 1)
    for at, ((name, triangles, place), own_settings, worn_by) in enumerate(zip(lying, chosen, worn, strict=True)):
        mesh_id, object_id = 2 * at + 1, 2 * at + 2
        mesh = viewer_mesh(triangles)
        points, corners = mesh["vertices"], mesh["indices"]
        half = max(points[2::3]) / 2  # Bambu Studio keeps the middle of an object where its item puts it
        vertices = "".join(f'<vertex x="{points[one]:.5f}" y="{points[one + 1]:.5f}" z="{points[one + 2] - half:.5f}"/>' for one in range(0, len(points), 3))
        faces = "".join(f'<triangle v1="{corners[first]}" v2="{corners[first + 1]}" v3="{corners[first + 2]}"/>' for first in range(0, len(corners), 3))
        meshes.append(f'<object id="{mesh_id}" p:UUID="{_uuid(title, mesh_id)}" type="model"{painted[at]}><mesh><vertices>{vertices}</vertices><triangles>{faces}</triangles></mesh></object>')
        objects.append(f'<object id="{object_id}" p:UUID="{_uuid(title, object_id)}" type="model" name="{_quoted(name)}"><components><component p:path="{_MESHES}" objectid="{mesh_id}" p:UUID="{_uuid(title, -mesh_id)}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/></components></object>')
        items.append(f'<item objectid="{object_id}" p:UUID="{_uuid(title, -object_id)}" transform="1 0 0 0 1 0 0 0 1 {place.x + place.bed * (bed[0] + BETWEEN_BEDS_MM):.3f} {place.y:.3f} {half:.3f}"/>')
        own = "".join(f'<metadata key="{key}" value="{_quoted(value)}"/>' for key, value in printing.slicer(own_settings).items()) if settled else ""
        configured.append(
            f'<object id="{object_id}"><metadata key="name" value="{_quoted(name)}"/><metadata key="extruder" value="{slots.index(worn_by) + 1}"/>{own}'
            f'<part id="{mesh_id}" subtype="normal_part"><metadata key="name" value="{_quoted(name)}"/><metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/></part></object>'
        )
        instances.append(f'<model_instance><metadata key="object_id" value="{object_id}"/><metadata key="instance_id" value="0"/><metadata key="identify_id" value="{100 + object_id}"/></model_instance>')
    model = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {_SPACES}>'
        f'<metadata name="Title">{_quoted(title)}</metadata><metadata name="Application">{printing.APPLICATION}</metadata><metadata name="Description">{MADE_WITH}</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>'
        f"<resources>{''.join(objects)}</resources><build p:UUID=\"{_uuid(title, 0)}\">{''.join(items)}</build></model>"
    )
    plate = '<plate><metadata key="plater_id" value="1"/><metadata key="plater_name" value=""/><metadata key="locked" value="false"/>' + "".join(instances) + "</plate>"
    files = {
        "3D/Objects/object_1.model": f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {_SPACES}><metadata name="BambuStudio:3mfVersion">1</metadata><resources>{material}{"".join(meshes)}</resources><build/></model>',
        "3D/_rels/3dmodel.model.rels": _RELATED,
        "Metadata/model_settings.config": f'<?xml version="1.0" encoding="UTF-8"?>\n<config>{"".join(configured)}{plate}</config>',
    }
    if settled:
        files["Metadata/project_settings.config"] = json.dumps(printing.project(settings, slots), indent=4)
    return pack(model, files)


def _slots(worn: Sequence[Filament | None]) -> list[Filament | None]:
    """Each filament once, the one of most parts first: the slots of the printer."""

    seen: list[Filament | None] = []
    for one in worn:
        seen += [] if one in seen else [one]
    return sorted(seen, key=lambda one: -worn.count(one))  # sorted() keeps the order of those that are as many


def _uuid(title: str, number: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"open-maker:{title}:{number}")  # the same design gives the same file


def _quoted(text: Any) -> str:
    return escape(str(text), {'"': "&quot;"})


def stl(part: Part) -> bytes:
    """The one part, lying as it is printed."""

    return binary_stl(lying(part))


def names(parts: Sequence[Part], title: str, number: int) -> list[str]:
    """ "Round-box-v1-Lid.stl". Names that no file can have get their number instead."""

    found: list[str] = []
    for at, part in enumerate(parts, 1):
        name = file_name(title, number, "stl").removesuffix(".stl")
        its = f"{name}-{file_name(part.name, 0, 'stl').removesuffix('-v0.stl')}"
        found.append(f"{name}-part-{at}.stl" if its == f"{name}-design" or f"{its}.stl".lower() in (one.lower() for one in found) else f"{its}.stl")
    return found


def zipped(parts: Sequence[Part], title: str, number: int) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, part in zip(names(parts, title, number), parts, strict=True):
            archive.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), stl(part), zipfile.ZIP_DEFLATED)
    return packed.getvalue()

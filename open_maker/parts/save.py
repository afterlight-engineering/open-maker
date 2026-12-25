"""What one takes away of a design in several parts: a 3MF with all of them on the bed, or an STL for each."""

from __future__ import annotations

import io
import json
import math
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from typing import Any
from xml.sax.saxutils import escape

from ..checks import BED_MM
from ..engine.geometry import binary_stl, viewer_mesh
from ..filaments.filament import Filament, name_of
from ..files import MADE_WITH, file_name, materials_of, pack
from . import printing
from .bed import laid, lying
from .look import leaning
from .named import Part

APART = 1.2  # Bambu Studio lays its plates out on a grid, each a bed and a fifth from the next
_MESHES = "/3D/Objects/object_1.model"
_SPACES = (
    'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
    'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"'
)
_RELATED = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Target="{_MESHES}" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
)
_SEAM = ' paint_seam="4"'  # where Bambu Studio and OrcaSlicer put the seam: painted, as they write it


def three_mf(parts: Sequence[Part], title: str, bed: tuple[float, float, float] = BED_MM, filament: Filament | None = None, dressed: Mapping[str, Filament] | None = None, settings: Mapping[str, Any] | None = None) -> bytes:
    """Each part is an object with its name, lying as it is printed, in ``filament`` or in its own. No two of them touch.

    Each filament gets plates of its own, so that no printer has to change filament in the middle of a print: the filament of
    most parts first, unless a part keeps its filament (``locked``): its plates come first. What doesn't fit on a plate goes on
    the next one of the same filament. Bambu Studio and OrcaSlicer show
    the plates on their grid, and other slicers see the parts beside each other.

    It is written as Bambu Studio writes a project, which OrcaSlicer reads as well: each part on the slot of its filament, and
    the seam painted where the part says (the end of a lithophane that goes into its slot). When
    the design says how it is printed (``settings``: its ``PRINT``, and ``print`` of
    its parts), the printer and the slots come along with those settings (printing.py). Other slicers read the shapes and the
    colours of the materials.
    """

    worn = [(dressed or {}).get(part.name, filament) for part in parts]
    slots = _slots(worn)
    plates: list[tuple[Filament | None, list[int]]] = []  # the filament of each plate, and the objects on it
    placed = []  # each part as it goes into the file, plate by plate: which part, how it lies, where, on which plate
    held = [worn[at] for at, part in enumerate(parts) if part.locked]  # a filament that a part keeps, like the white of a lithophane, is printed first
    for slot in sorted(slots, key=lambda one: one not in held):
        own = [at for at, one in enumerate(worn) if one == slot]
        first, its = len(plates), laid([parts[at] for at in own], bed)
        plates += [(slot, []) for _ in range(its.beds)]
        placed += [(at, triangles, place, first + place.bed) for at, (_, triangles, place) in zip(own, its.parts, strict=True)]
    columns = math.ceil(math.sqrt(len(plates)) - 1e-9)
    # what the shape needs and the design doesn't say, then what the part says itself (printing.py)
    chosen = [printing.together(settings, {key: value for key, value in printing.wanted(triangles, leaning(parts[at])).items() if key not in (settings or {})} | (parts[at].printing or {})) for at, triangles, _, _ in placed]
    settled = (bool(settings) or any(chosen)) and printing.fits(slots)
    meshes, objects, items, configured = [], [], [], []
    material, painted = materials_of([worn[at] for at, _, _, _ in placed], 2 * len(parts) + 1)
    for number, ((at, triangles, place, plate), own_settings) in enumerate(zip(placed, chosen, strict=True)):
        name, worn_by = parts[at].name, worn[at]
        mesh_id, object_id = 2 * number + 1, 2 * number + 2
        plates[plate][1].append(object_id)
        x, y = place.x + plate % columns * APART * bed[0], place.y - plate // columns * APART * bed[1]
        mesh = viewer_mesh(triangles)
        points, corners = mesh["vertices"], mesh["indices"]
        half = max(points[2::3]) / 2  # Bambu Studio keeps the middle of an object where its item puts it
        vertices = "".join(f'<vertex x="{points[one]:.5f}" y="{points[one + 1]:.5f}" z="{points[one + 2] - half:.5f}"/>' for one in range(0, len(points), 3))
        seam = 3 * parts[at].seam
        faces = "".join(f'<triangle v1="{corners[first]}" v2="{corners[first + 1]}" v3="{corners[first + 2]}"{_SEAM if first < seam else ""}/>' for first in range(0, len(corners), 3))
        meshes.append(f'<object id="{mesh_id}" p:UUID="{_uuid(title, mesh_id)}" type="model"{painted[number]}><mesh><vertices>{vertices}</vertices><triangles>{faces}</triangles></mesh></object>')
        objects.append(f'<object id="{object_id}" p:UUID="{_uuid(title, object_id)}" type="model" name="{_quoted(name)}"><components><component p:path="{_MESHES}" objectid="{mesh_id}" p:UUID="{_uuid(title, -mesh_id)}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/></components></object>')
        items.append(f'<item objectid="{object_id}" p:UUID="{_uuid(title, -object_id)}" transform="1 0 0 0 1 0 0 0 1 {x:.3f} {y:.3f} {half:.3f}"/>')
        own = "".join(f'<metadata key="{key}" value="{_quoted(value)}"/>' for key, value in printing.slicer(own_settings).items()) if settled else ""
        configured.append(
            f'<object id="{object_id}"><metadata key="name" value="{_quoted(name)}"/><metadata key="extruder" value="{slots.index(worn_by) + 1}"/>{own}'
            f'<part id="{mesh_id}" subtype="normal_part"><metadata key="name" value="{_quoted(name)}"/><metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/></part></object>'
        )
    model = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {_SPACES}>'
        f'<metadata name="Title">{_quoted(title)}</metadata><metadata name="Application">{printing.APPLICATION}</metadata><metadata name="Description">{MADE_WITH}</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>'
        f"<resources>{''.join(objects)}</resources><build p:UUID=\"{_uuid(title, 0)}\">{''.join(items)}</build></model>"
    )
    plate = "".join(
        f'<plate><metadata key="plater_id" value="{number}"/><metadata key="plater_name" value="{_quoted(name_of(slot) if slot else "")}"/><metadata key="locked" value="false"/>'
        + "".join(f'<model_instance><metadata key="object_id" value="{one}"/><metadata key="instance_id" value="0"/><metadata key="identify_id" value="{100 + one}"/></model_instance>' for one in on_it)
        + "</plate>"
        for number, (slot, on_it) in enumerate(plates, 1)
    )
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

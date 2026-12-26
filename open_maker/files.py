"""The files you take away: STL, and 3MF with its size in millimetres. A STEP file comes from the engine itself."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections.abc import Mapping, Sequence
from xml.sax.saxutils import escape

from .engine.geometry import viewer_mesh
from .engine.stl import Triangle
from .filaments.filament import Filament

MADE_WITH = "Open Maker"
_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
)
_RELATIONS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
)


def file_name(title: str, number: int, kind: str) -> str:
    plain = unicodedata.normalize("NFKD", title.replace("ß", "ss")).encode("ascii", "ignore").decode("ascii")
    words = re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")[:60] or "design"
    return f"{words}-v{number}.{kind}"


def three_mf(triangles: list[Triangle], title: str, filament: Filament | None = None) -> bytes:
    """``filament`` goes along as the name and the colour of its material. The shape is the same with it and without."""

    mesh = viewer_mesh(triangles)
    points, corners = mesh["vertices"], mesh["indices"]
    vertices = "".join(f'<vertex x="{points[at]:.5f}" y="{points[at + 1]:.5f}" z="{points[at + 2]:.5f}"/>' for at in range(0, len(points), 3))
    faces = "".join(f'<triangle v1="{corners[at]}" v2="{corners[at + 1]}" v3="{corners[at + 2]}"/>' for at in range(0, len(corners), 3))
    name = escape(title, {'"': "&quot;"})
    material, [painted] = materials_of([filament], 2)
    model = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
        f'<metadata name="Title">{name}</metadata><metadata name="Application">{MADE_WITH}</metadata>'
        f'<resources>{material}<object id="1" type="model" name="{name}"{painted}><mesh><vertices>{vertices}</vertices><triangles>{faces}</triangles></mesh></object></resources>'
        '<build><item objectid="1"/></build></model>'
    )
    return pack(model)


def materials_of(filaments: Sequence[Filament | None], number: int) -> tuple[str, list[str]]:
    """The filaments as materials of the 3MF, each once, and what each object says that is made of its own."""

    bases: list[str] = []
    painted = []
    for one in filaments:
        if not one:
            painted.append("")
            continue
        called = escape(" ".join(part for part in (one["maker"], one["line"], one["name"]) if part), {'"': "&quot;"})
        base = f'<base name="{called}" displaycolor="{one["hexes"][0].upper()}"/>'
        bases += [base] if base not in bases else []
        painted.append(f' pid="{number}" pindex="{bases.index(base)}"')
    return f'<basematerials id="{number}">{"".join(bases)}</basematerials>' if bases else "", painted


def pack(model: str, more: Mapping[str, str] | None = None) -> bytes:
    """The model with what else belongs into a 3MF file. ``more``: other files by their paths, like the settings of a slicer."""

    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, text in (("[Content_Types].xml", _TYPES), ("_rels/.rels", _RELATIONS), ("3D/3dmodel.model", model), *(more or {}).items()):
            archive.writestr(zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)  # the same design gives the same file
    return packed.getvalue()

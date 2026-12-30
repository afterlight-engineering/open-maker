"""What one takes away of a design in several parts: a 3MF with all of them on the bed, or an STL for each."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Mapping, Sequence
from xml.sax.saxutils import escape

from ..engine.geometry import binary_stl, viewer_mesh
from ..filaments.filament import Filament
from ..files import MADE_WITH, file_name, materials_of, pack
from ..printers.printer import USUAL, Size
from .bed import Laid, laid, lying
from .named import Part

BETWEEN_BEDS_MM = 40.0


def three_mf(parts: Sequence[Part], title: str, bed: Size = USUAL.size, filament: Filament | None = None, dressed: Mapping[str, Filament] | None = None) -> bytes:
    """Each part is an object with its name, lying as it is printed, in ``filament`` or in its own. No two of them touch.

    A 3MF knows one bed. What doesn't fit on it any more lies beside it, where every slicer shows it.
    """

    return laid_three_mf(laid(parts, bed), title, bed, filament, dressed)


def laid_three_mf(on_it: Laid, title: str, bed: Size, filament: Filament | None, dressed: Mapping[str, Filament] | None) -> bytes:
    """Keep the positions on an already arranged bed."""

    begins = _beside(on_it, bed) if on_it.beds > 1 else [0.0]
    objects, items = [], []
    material, painted = materials_of([(dressed or {}).get(name, filament) for name, _, _ in on_it.parts], len(on_it.parts) + 1)
    for at, (name, triangles, place) in enumerate(on_it.parts, 1):
        mesh = viewer_mesh(triangles)
        points, corners = mesh["vertices"], mesh["indices"]
        vertices = "".join(f'<vertex x="{points[one]:.5f}" y="{points[one + 1]:.5f}" z="{points[one + 2]:.5f}"/>' for one in range(0, len(points), 3))
        faces = "".join(f'<triangle v1="{corners[one]}" v2="{corners[one + 1]}" v3="{corners[one + 2]}"/>' for one in range(0, len(corners), 3))
        objects.append(f'<object id="{at}" type="model" name="{_quoted(name)}"{painted[at - 1]}><mesh><vertices>{vertices}</vertices><triangles>{faces}</triangles></mesh></object>')
        items.append(f'<item objectid="{at}" transform="1 0 0 0 1 0 0 0 1 {begins[place.bed] + place.x:.3f} {place.y:.3f} 0"/>')
    return pack(
        '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
        f'<metadata name="Title">{_quoted(title)}</metadata><metadata name="Application">{MADE_WITH}</metadata>'
        f"<resources>{material}{''.join(objects)}</resources><build>{''.join(items)}</build></model>"
    )


def _beside(on_it: Laid, bed: Size) -> list[float]:
    """Where each bed begins. A part that is larger than its bed stands out over it on both sides, and the next one begins beside that."""

    begins, free = [], 0.0
    for number in range(on_it.beds):
        ends = [place.x + side * max(corner[0] for face in triangles for corner in face) for _, triangles, place in on_it.parts if place.bed == number for side in (-1, 1)]
        begins.append(free - min(0.0, *ends) if begins else 0.0)
        free = begins[-1] + max(bed[0], *ends) + BETWEEN_BEDS_MM
    return begins


def _quoted(text: str) -> str:
    return escape(text, {'"': "&quot;"})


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

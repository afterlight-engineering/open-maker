"""Fit a design to physical plates and keep the same positions in each slice."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, cast

import numpy as np

from ..designs import Design, Designs, Version
from ..engine.closed import is_closed
from ..engine.errors import MakerError
from ..engine.geometry import is_number
from ..engine.stl import Triangle
from ..filaments.filament import Filament
from ..parts import apart, bed, named, save
from ..printers.fit import fit
from ..printers.printer import Room
from .process import FIELDS
from .slicers import placement

Rectangle = tuple[float, float, float, float]


@dataclass(frozen=True)
class Layout:
    title: str
    room: Room
    beds: list[bed.Laid]
    filaments: list[Filament | None]
    named_parts: bool
    placements: list[dict[str, Any]]
    arranged: ClassVar[bool] = True  # Even a single object has a build transform.

    def listing(self) -> list[dict[str, Any]]:
        result = []
        for number, plate in enumerate(self.beds, 1):
            choices = [placement.options(mesh) for _, mesh, _ in plate.parts]
            names = [name for name, _, _ in plate.parts] if self.named_parts else []
            result.append({"plate": number, "parts": names, "supports": any(support for support, _ in choices),
                           "brim": any(brim for _, brim in choices)})
        return result

    def model(self, plate: object) -> tuple[bytes, int]:
        count = len(self.beds)
        if count == 1 and plate is None:
            plate = 1
        if type(plate) is not int or not 1 <= plate <= count:
            raise MakerError(422, "choose_plate", f"Choose a plate from 1 to {count}.")
        return save.laid_three_mf(self.beds[plate - 1], self.title, self.room.size, self.filaments[plate - 1], None), count


def _filament(design: Design, plate: bed.Laid, named_parts: bool) -> Filament | None:
    if not named_parts:
        return design.filament
    choices = [design.dressed.get(name, design.filament) for name, _, _ in plate.parts]
    materials = [{k: v for k, v in (one or {}).items() if k != "by_hand"} for one in choices]
    if any(one != materials[0] for one in materials[1:]):
        raise MakerError(422, "mixed_filaments", "Choose one filament for the whole plate or export the model 3MF.")
    return choices[0]


def plan(designs: Designs, design: Design, version: Version, room: Room, *, brim: bool = False,
         exclusions: Sequence[Rectangle] = (), brim_width: float = 5.0) -> Layout:
    if room.kind != "filament" or not all(is_number(side) and side > 0 for side in room.size):
        raise MakerError(422, "unsupported_bed", "Choose a filament printer with a rectangular bed.")
    if any(len(zone) != 4 or not all(map(is_number, zone)) or zone[0] >= zone[2] or zone[1] >= zone[3] for zone in exclusions):
        raise MakerError(422, "unsupported_bed", "This printer's excluded areas could not be read.")
    if type(brim) is not bool or not is_number(brim_width) or not 0 <= brim_width <= FIELDS["brim_width"]["max"]:
        raise MakerError(422, "slice_process", "Choose a brim width from 0 to 30 mm.")
    margin = brim_width if brim else 0
    width, depth, height = room.size
    mesh = designs.triangles(design, version)
    pieces = named.of(version.posed, mesh) if version.parts else (named.Part(design.title, mesh),)
    if version.damaged_parts or not pieces:
        raise MakerError(422, "bad_parts", "This design's parts could not be read. Save a new version before slicing.")
    if not all(is_closed(part.triangles, side_by_side=True) for part in pieces):
        raise MakerError(422, "bad_mesh", "Each part must be a closed solid. Save a new version before slicing.")
    if not version.parts:
        # A print-in-place design stays together, including gaps between its moving pieces.
        corners = np.asarray(mesh)
        result = fit(corners, (width - 2 * margin, depth - 2 * margin, height))
        if result.turn:
            turned = apart.turned(corners, ((0, 0, 0), (0, 0, 1)), result.turn)
            pieces = (named.Part(design.title, [cast(Triangle, tuple(map(tuple, face))) for face in turned.tolist()]),)

    layout = bed.laid(pieces, room.size, margin=margin)
    beds = [bed.Laid([], 1, []) for _ in range(layout.beds)]
    placements = []
    for piece, (name, triangles, place) in zip(pieces, layout.parts, strict=True):
        # Check exactly the translations that the 3MF writer emits, in physical bed coordinates.
        points = np.asarray(triangles).reshape(-1, 3)
        offset = (round(place.x, 3), round(place.y, 3))
        left, front = points[:, :2].min(axis=0) + offset - margin
        right, back = points[:, :2].max(axis=0) + offset + margin
        if layout.too_large or left < 0 or front < 0 or right > width or back > depth or points[:, 2].max() > height:
            raise MakerError(422, "too_large", "The design does not fit on this printer with the chosen settings.")
        if any(left < x1 and right > x0 and front < y1 and back > y0 for x0, y0, x1, y1 in exclusions):
            raise MakerError(422, "excluded_area", "Part of the layout crosses an excluded area. Arrange the model in your slicer.")
        # The viewer already has the mesh. Send only the rotation and the final box centre.
        if version.parts:
            axes = np.asarray(bed.TURNED[piece.lies_on])
            if place.quarter:
                axes = np.stack([-axes[1], axes[0], axes[2]])
            placements.append({"name": name, "plate": place.bed + 1, "axes": axes.ravel().tolist(),
                               "center": [*offset, float(points[:, 2].max()) / 2]})
        # Every file starts at the same bed origin, even on the second plate.
        beds[place.bed].parts.append((name, triangles, place._replace(bed=0)))
    named_parts = bool(version.parts)
    return Layout(design.title, room, beds, [_filament(design, plate, named_parts) for plate in beds], named_parts, placements)

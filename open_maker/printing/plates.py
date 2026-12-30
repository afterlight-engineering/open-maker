"""Fit a design to physical plates and keep the same positions in each slice."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, cast

import numpy as np

from ..designs import Design, Designs, Version
from ..engine.closed import is_closed
from ..engine.errors import MakerError
from ..engine.geometry import binary_stl, is_number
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

    def index(self, plate: object) -> int:
        count = len(self.beds)
        if count == 1 and plate is None:
            plate = 1
        if type(plate) is not int or not 1 <= plate <= count:
            raise MakerError(422, "choose_plate", f"Choose a plate from 1 to {count}.")
        return plate - 1

    def model(self, plate: object, *, stl: bool = False) -> tuple[bytes, int]:
        index = self.index(plate)
        if stl:
            if self.named_parts:
                raise MakerError(422, "slice_parts", "This slicer needs a single STL. Export the multipart model as a 3MF.")
            (_, triangles, place), = self.beds[index].parts
            moved = _placed(triangles, place)
            return binary_stl([cast(Triangle, tuple(map(tuple, face))) for face in moved.tolist()]), 1
        return save.laid_three_mf(self.beds[index], self.title, self.room.size, self.filaments[index], None), len(self.beds)


def _placed(triangles: list[Triangle], place: bed.Place) -> np.ndarray:
    # The 3MF writer rounds the build translation to a thousandth of a millimetre.
    return np.asarray(triangles) + np.array([round(place.x, 3), round(place.y, 3), 0])


def dimensions(plate: bed.Laid) -> list[float]:
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    for _, triangles, place in plate.parts:
        points = _placed(triangles, place).reshape(-1, 3)
        low = np.minimum(low, points.min(axis=0))
        high = np.maximum(high, points.max(axis=0))
    return (high - low).round(4).tolist()


def _filament(design: Design, plate: bed.Laid, named_parts: bool) -> Filament | None:
    if not named_parts:
        return design.filament
    choices = [design.dressed.get(name, design.filament) for name, _, _ in plate.parts]
    materials = [{k: v for k, v in (one or {}).items() if k != "by_hand"} for one in choices]
    if any(one != materials[0] for one in materials[1:]):
        raise MakerError(422, "mixed_filaments", "Choose one filament for the whole plate or export the model 3MF.")
    return choices[0]


def plan(designs: Designs, design: Design, version: Version, room: Room, *, brim: bool | None = False,
         exclusions: Sequence[Rectangle] = (), brim_width: float = 5.0) -> Layout:
    if room.kind != "filament" or not all(is_number(side) and side > 0 for side in room.size):
        raise MakerError(422, "unsupported_bed", "Choose a filament printer with a rectangular bed.")
    if any(len(zone) != 4 or not all(map(is_number, zone)) or zone[0] >= zone[2] or zone[1] >= zone[3] for zone in exclusions):
        raise MakerError(422, "unsupported_bed", "This printer's excluded areas could not be read.")
    if (brim is not None and type(brim) is not bool) or not is_number(brim_width) or not 0 <= brim_width <= FIELDS["brim_width"]["max"]:
        raise MakerError(422, "slice_process", "Choose a brim width from 0 to 30 mm.")
    mesh = designs.triangles(design, version)
    pieces = named.of(version.posed, mesh) if version.parts else (named.Part(design.title, mesh),)
    if version.damaged_parts or not pieces:
        raise MakerError(422, "bad_parts", "This design's parts could not be read. Save a new version before slicing.")
    if not all(is_closed(part.triangles, side_by_side=True) for part in pieces):
        raise MakerError(422, "bad_mesh", "Each part must be a closed solid. Save a new version before slicing.")
    named_parts = bool(version.parts)
    margin = brim_width if brim else 0
    layout = _arrange(pieces, room, margin, named_parts)
    needs = {name for name, triangles, _ in layout.parts if placement.needs_brim(triangles)} if brim is None and brim_width else set()
    if needs:
        # Start from the unbrimmed plates. Only repack a plate if one of its parts needs a brim.
        groups: list[list[named.Part]] = [[] for _ in range(layout.beds)]
        for part, (_, _, place) in zip(pieces, layout.parts, strict=True):
            groups[place.bed].append(part)
        beds = []
        for group in groups:
            margin = brim_width if any(part.name in needs for part in group) else 0
            arranged = _arrange(group, room, margin, named_parts)
            if margin and any(name not in needs for name in arranged.too_large):
                # A wide part fits alone without a brim. Give the smaller parts their own plate.
                for required in (False, True):
                    separate = [part for part in group if (part.name in needs) == required]
                    edge = brim_width if required else 0
                    beds.extend(_checked(_arrange(separate, room, edge, named_parts), room, edge, exclusions))
            else:
                beds.extend(_checked(arranged, room, margin, exclusions))
    else:
        beds = _checked(layout, room, margin, exclusions)
    # Use the final plate numbers after brim repacking. The viewer already has the mesh.
    placements = []
    if named_parts:
        lying = {part.name: part.lies_on for part in pieces}
        for number, plate in enumerate(beds, 1):
            for name, triangles, place in plate.parts:
                axes = np.asarray(bed.TURNED[lying[name]])
                if place.quarter:
                    axes = np.stack([-axes[1], axes[0], axes[2]])
                center = [round(place.x, 3), round(place.y, 3), float(np.asarray(triangles)[..., 2].max()) / 2]
                placements.append({"name": name, "plate": number, "axes": axes.ravel().tolist(), "center": center})
    return Layout(design.title, room, beds, [_filament(design, plate, named_parts) for plate in beds], named_parts, placements)


def _arrange(pieces: Sequence[named.Part], room: Room, margin: float, named_parts: bool) -> bed.Laid:
    if not named_parts:
        # A print-in-place design stays together, including gaps between its moving pieces.
        width, depth, height = room.size
        corners = np.asarray(pieces[0].triangles)
        result = fit(corners, (width - 2 * margin, depth - 2 * margin, height))
        if result.turn:
            turned = apart.turned(corners, ((0, 0, 0), (0, 0, 1)), result.turn)
            pieces = (named.Part(pieces[0].name, [cast(Triangle, tuple(map(tuple, face))) for face in turned.tolist()]),)
    return bed.laid(pieces, room.size, margin=margin)


def _checked(layout: bed.Laid, room: Room, margin: float, exclusions: Sequence[Rectangle]) -> list[bed.Laid]:
    width, depth, height = room.size
    beds = [bed.Laid([], 1, []) for _ in range(layout.beds)]
    for name, triangles, place in layout.parts:
        points = _placed(triangles, place).reshape(-1, 3)
        left, front = points[:, :2].min(axis=0) - margin
        right, back = points[:, :2].max(axis=0) + margin
        if layout.too_large or left < 0 or front < 0 or right > width or back > depth or points[:, 2].max() > height:
            raise MakerError(422, "too_large", "The design does not fit on this printer with the chosen settings.")
        if any(left < x1 and right > x0 and front < y1 and back > y0 for x0, y0, x1, y1 in exclusions):
            raise MakerError(422, "excluded_area", "Part of the layout crosses an excluded area. Arrange the model in your slicer.")
        # Every file starts at the same bed origin, even on the second plate.
        beds[place.bed].parts.append((name, triangles, place._replace(bed=0)))
    return beds

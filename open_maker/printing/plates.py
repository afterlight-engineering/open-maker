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
MAX_WITH_COPIES = 64
MAX_COPY_TRIANGLES = 600_000  # Limit the extra mesh data a small request can add to the 3MF files.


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
        measured: dict[str, tuple[bool, bool]] = {}
        for number, plate in enumerate(self.beds, 1):
            for name, mesh, _ in plate.parts:
                if name not in measured:
                    measured[name] = placement.options(mesh)
            choices = [measured[name] for name, _, _ in plate.parts]
            names = [name for name, _, _ in plate.parts] if self.named_parts or len(self.placements) > 1 else []
            result.append({"plate": number, "parts": names, "supports": any(support for support, _ in choices),
                           "brim": any(brim for _, brim in choices)})
        return result

    def checks(self, listing: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """One preset covers a batch. Share measurements without names or mesh data."""
        measured: dict[str, tuple[float, float]] = {}
        result = []
        for plate, row in zip(self.beds, listing, strict=True):
            contact = steep = 0.0
            for name, mesh, _ in plate.parts:
                if name not in measured:
                    measured[name] = placement.areas(mesh)
                foot, overhang = measured[name]
                contact += foot
                steep += overhang
            result.append({"objects": len(plate.parts), "contact_mm2": round(contact, 2), "steep_overhang_mm2": round(steep, 2),
                           "supports": row["supports"], "brim": row["brim"]})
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
            if self.named_parts or len(self.placements) != 1:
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


def _moved(layout: bed.Laid, moves: object) -> bed.Laid:
    """Every instance refers to a whole, already oriented object from this version."""
    sources = {name: (mesh, place) for name, mesh, place in layout.parts}
    limit = max(len(sources), MAX_WITH_COPIES)
    if not isinstance(moves, list) or not 1 <= len(moves) <= limit:
        raise MakerError(422, "slice_layout", f"Arrange between 1 and {limit} objects.")
    parts = []
    plates: set[int] = set()
    for move in moves:
        if (not isinstance(move, dict) or move.keys() != {"name", "plate", "x", "y"}
                or not isinstance(move["name"], str) or move["name"] not in sources
                or type(move["plate"]) is not int or not 1 <= move["plate"] <= len(moves)
                or not is_number(move["x"]) or not is_number(move["y"])):
            raise MakerError(422, "slice_layout", "Choose a part, a plate and its X and Y position.")
        name = move["name"]
        mesh, place = sources[name]
        plates.add(move["plate"])
        parts.append((name, mesh, place._replace(bed=move["plate"] - 1, x=move["x"], y=move["y"])))
    if len(plates) != max(plates):
        raise MakerError(422, "slice_layout", "Place an object on each plate or remove empty plates.")
    if {name for name, _, _ in parts} != sources.keys():
        raise MakerError(422, "slice_layout", "Keep at least one copy of every part.")
    if sum(len(mesh) for _, mesh, _ in parts) - sum(len(mesh) for _, mesh, _ in layout.parts) > MAX_COPY_TRIANGLES:
        raise MakerError(422, "slice_layout", "Too many copies of this detailed model. Try fewer copies.")
    return bed.Laid(parts, len(plates), layout.too_large)


def plan(designs: Designs, design: Design, version: Version, room: Room, *, brim: bool | None = False, moves: object = None,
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
    layout, rotation, shift = _arrange(pieces, room, margin, named_parts)
    needs = {name for name, triangles, _ in layout.parts if placement.needs_brim(triangles)} if brim is None and brim_width else set()
    if needs:
        if named_parts:
            layout = _repack(pieces, layout, room, needs, brim_width)
        else:
            layout, rotation, shift = _arrange(pieces, room, brim_width, named_parts)
    if moves is not None:
        layout = _moved(layout, moves)
    brimmed = {place.bed for name, _, place in layout.parts if brim or name in needs}
    width, depth, height = room.size
    beds = [bed.Laid([], 1, []) for _ in range(layout.beds)]
    occupied: list[list[Rectangle]] = [[] for _ in beds]
    bounds: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    sides = {piece.name: piece.lies_on for piece in pieces}
    placements = []
    for name, triangles, place in layout.parts:
        # Check exactly the translations that the 3MF writer emits, in physical bed coordinates.
        if name not in bounds:
            points = np.asarray(triangles).reshape(-1, 3)
            bounds[name] = points.min(axis=0), points.max(axis=0)
        low, high = bounds[name]
        offset = (round(place.x, 3), round(place.y, 3))
        margin = brim_width if place.bed in brimmed else 0
        left, front = low[:2] + offset - margin
        right, back = high[:2] + offset + margin
        if layout.too_large or left < 0 or front < 0 or right > width or back > depth or high[2] > height:
            raise MakerError(422, "too_large", "The design does not fit on this printer with the chosen settings.")
        if any(left < x1 and right > x0 and front < y1 and back > y0 for x0, y0, x1, y1 in exclusions):
            raise MakerError(422, "excluded_area", "Part of the layout crosses an excluded area. Move it to another position.")
        if any(max(left - x1, x0 - right, front - y1, y0 - back) < bed.APART_MM - 0.001
               for x0, y0, x1, y1 in occupied[place.bed]):
            raise MakerError(422, "slice_layout", f"Keep objects and their brims at least {bed.APART_MM:g} mm apart.")
        occupied[place.bed].append((left, front, right, back))
        axes = np.asarray(bed.TURNED[sides[name]]) if version.parts else rotation
        if place.quarter:
            axes = np.stack([-axes[1], axes[0], axes[2]])
        placements.append({"name": name, "plate": place.bed + 1, "axes": axes.ravel().tolist(),
                           "center": [*offset, float(high[2]) / 2], "size": (high - low).tolist(),
                           **({"offset": shift[:2].tolist()} if shift is not None else {})})
        # Every file starts at the same bed origin, even on the second plate.
        beds[place.bed].parts.append((name, triangles, place._replace(bed=0)))
    return Layout(design.title, room, beds, [_filament(design, plate, named_parts) for plate in beds], named_parts, placements)


def _arrange(pieces: Sequence[named.Part], room: Room, margin: float, named_parts: bool) -> tuple[bed.Laid, np.ndarray, np.ndarray | None]:
    rotation = np.eye(3)
    shift = None
    if not named_parts:
        # A print-in-place design stays together, including gaps between its moving pieces.
        width, depth, height = room.size
        corners = np.asarray(pieces[0].triangles)
        result = fit(corners, (width - 2 * margin, depth - 2 * margin, height))
        if result.turn:
            rotation = apart.turned(rotation, ((0, 0, 0), (0, 0, 1)), result.turn).T
            turned = corners @ rotation.T
            if result.turn % 90:
                # Turning an asymmetric shape may also move the middle of its bounding box.
                middle = (corners.min(axis=(0, 1)) + corners.max(axis=(0, 1))) / 2
                shift = middle @ rotation.T - (turned.min(axis=(0, 1)) + turned.max(axis=(0, 1))) / 2
            pieces = (named.Part(pieces[0].name, [cast(Triangle, tuple(map(tuple, face))) for face in turned.tolist()]),)
    return bed.laid(pieces, room.size, margin=margin), rotation, shift


def _repack(pieces: Sequence[named.Part], layout: bed.Laid, room: Room, needs: set[str], brim_width: float) -> bed.Laid:
    # Reserve brim space only on plates with a part that needs it.
    groups: list[list[named.Part]] = [[] for _ in range(layout.beds)]
    for part, (_, _, place) in zip(pieces, layout.parts, strict=True):
        groups[place.bed].append(part)
    arranged = []
    for group in groups:
        margin = brim_width if any(part.name in needs for part in group) else 0
        plate = bed.laid(group, room.size, margin=margin)
        if margin and any(name not in needs for name in plate.too_large):
            # A wide part fits alone without a brim. Give the smaller parts their own plate.
            for required in (False, True):
                separate = [part for part in group if (part.name in needs) == required]
                arranged.append(bed.laid(separate, room.size, margin=brim_width if required else 0))
        else:
            arranged.append(plate)
    parts = []
    count = 0
    for plate in arranged:
        parts.extend((name, mesh, place._replace(bed=place.bed + count)) for name, mesh, place in plate.parts)
        count += plate.beds
    return bed.Laid(parts, count, [name for plate in arranged for name in plate.too_large])

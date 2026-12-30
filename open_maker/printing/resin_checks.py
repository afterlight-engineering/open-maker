"""Checks measured on the sliced plate, including the supports underneath it."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..engine.errors import MakerError

if TYPE_CHECKING:
    from ..designs import Version
    from ..printers.printer import Room

LABELS = {"Island": ("islands", "Islands"), "ResinTrap": ("resin_traps", "Trapped resin"), "SuctionCup": ("suction", "Suction")}
LAYER_MM = 0.05  # including the first layer
Row = dict[str, str]


def pending() -> list[Row]:
    return [{"id": key, "label": label, "status": "look", "says": "Not measured yet. Slice this plate to check it."}
            for key, label in LABELS.values()]


def invalid() -> MakerError:
    return MakerError(422, "resin_report", "UVtools could not verify this slice. Check the printer profile and UVtools version.")


def measured(report: str, layers: int) -> list[Row]:
    """UVtools reports zero-based layer indexes. The first layer ends at 0.05 mm."""
    lines = report.strip().splitlines()
    counts = [i for i, line in enumerate(lines) if line.startswith("Issues:")]
    if len(counts) != 1:
        raise invalid()
    header, *issues = lines[counts[0]:]
    if header != f"Issues: {len(issues)}":
        raise invalid()
    heights: dict[str, set[tuple[int, int]]] = {name: set() for name in LABELS}
    for line in issues:
        match = re.match(r"(\w+), (\d{1,5})(?:-(\d{1,5})\s+\((\d{1,5})\))?, ", line)
        if not match:
            raise invalid()
        name, first, last, count = match.groups()
        start, stop = int(first), int(last or first)
        if not 0 <= start <= stop < layers or stop - start + 1 != int(count or 1):
            raise invalid()
        if name in ("TouchingBound", "PrintHeight", "EmptyLayer"):
            raise MakerError(422, "resin_bounds", "The slice reaches a limit of the printer or has an empty layer. Check its placement.")
        if name not in heights:
            raise invalid()
        heights[name].add((start, stop))
    rows = []
    for name, (key, label) in LABELS.items():
        spans = sorted(heights[name])
        says = "UVtools found none."
        if spans:
            labels = []
            for start, stop in spans[:10]:
                height = f"{(start + 1) * LAYER_MM:g}"
                if start != stop:
                    height += f"–{(stop + 1) * LAYER_MM:g}"
                labels.append(height)
            says = "At " + ", ".join(labels) + " mm above the plate."
            if len(spans) > 10:
                says += f" Plus {len(spans) - 10} more heights."
        rows.append({"id": key, "label": label, "status": "look" if spans else "good", "says": says})
    return rows


def identity(version: Version, room: Room, mesh: bytes | None = None) -> bytes:
    digest = hashlib.sha256(version.stl if mesh is None else mesh)
    digest.update(repr((version.folder, version.number, version.posed, room)).encode())
    return digest.digest()


@dataclass
class Reports:
    """Only the most recently checked design version. A missing plate never counts as clear."""

    key: bytes = b""
    total: int = 0
    plates: dict[int, list[Row]] = field(default_factory=dict)

    def rows(self, version: Version, room: Room) -> list[Row]:
        if not self.plates or self.key != identity(version, room):
            return pending()
        if self.total == 1:
            return self.plates[1]
        rows = pending()
        for index, row in enumerate(rows):
            findings = []
            for number in range(1, self.total + 1):
                plate = self.plates.get(number)
                if not plate or plate[index]["status"] == "look":
                    findings.append(f"Plate {number}. " + (plate[index]["says"] if plate else "Not measured yet."))
            if findings:
                row["says"] = " ".join(findings)
            else:
                row.update(status="good", says="UVtools found none on any plate.")
        return rows

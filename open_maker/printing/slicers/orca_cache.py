"""Read the profile names and dimensions from an OrcaSlicer v2 vendor cache.

The little-endian Cereal archive uses 64-bit lengths for strings and vectors,
32-bit counts for preset entries, options and enums, and 16-bit table indices.
Only the settings needed for profile selection leave this reader.
"""

from __future__ import annotations

import math
import struct
import zlib
from io import BytesIO
from typing import TYPE_CHECKING, Any

from ..process import FIELDS
from .settings import PLATE_FIELDS

if TYPE_CHECKING:
    from pathlib import Path

_LIMIT = 16 * 1024 * 1024
_VECTOR = 0x4000
# Byte widths of doubles, ints, percentages, value/percent pairs, points and flags.
_WIDTH = {1: 8, 2: 4, 4: 8, 5: 9, 6: 16, 7: 24, 8: 1}
_FIELDS = {
    **dict.fromkeys(PLATE_FIELDS, _VECTOR + 2),
    "bed_exclude_area": _VECTOR + 6, "printable_area": _VECTOR + 6, "printable_height": 1, "nozzle_diameter": _VECTOR + 1,
    "extruder_printable_area": _VECTOR + 10, "extruder_printable_height": _VECTOR + 1,
    "default_print_profile": 3, "default_filament_profile": _VECTOR + 3, "printer_model": 3,
    "filament_type": _VECTOR + 3, "filament_vendor": _VECTOR + 3, "compatible_printers": _VECTOR + 3,
    "min_layer_height": _VECTOR + 1, "max_layer_height": _VECTOR + 1, "layer_height": 1,
}


class _Reader:
    def __init__(self, data: bytes) -> None:
        self.stream = BytesIO(data)

    def take(self, size: int) -> bytes:
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError("Incomplete Orca profile")
        return data

    def count(self, width: int = 8, limit: int = 65535) -> int:
        value = int.from_bytes(self.take(width), "little")
        if value > limit:
            raise ValueError("Orca profile length out of range")
        return value

    def text(self, limit: int = 1024 * 1024) -> str:
        return self.take(self.count(limit=limit)).decode()

    def strings(self) -> list[str]:
        return [self.text() for _ in range(self.count())]

    def number(self) -> str:
        value = struct.unpack("<d", self.take(8))[0]
        if not math.isfinite(value):
            raise ValueError("Invalid Orca measurement")
        return format(value, ".15g")

    def models(self, vendor: str) -> list[dict[str, Any]]:
        if self.count() != 1 or self.text() != vendor:
            raise ValueError("Wrong Orca vendor")
        for _ in range(5):  # display name, ID, version and two update links
            self.text()
        rows = []
        for _ in range(self.count(limit=4096)):
            self.text()
            name = self.text()
            self.text()
            self.take(1)  # printer technology
            self.text()
            rows.append({"name": name, "nozzle_diameter": self.strings(), "default_materials": self.strings()})
            self.strings()
            for _ in range(9):  # graphics for the bed and hot end
                self.text()
        self.strings()
        self.strings()
        return rows

    def option(self, kind: int, keep: bool) -> Any:
        scalar = kind & ~_VECTOR
        vector = bool(kind & _VECTOR)
        if scalar == 9:
            count = self.count(4)
            if not vector and count != 1:
                raise ValueError("Invalid Orca enum")
            name = ""
            for _ in range(count):
                name = self.enums[self.count(2, len(self.enums) - 1)]
                if not name:
                    self.take(4)
            return name if keep and name and not vector else None
        count = self.count(limit=4096 if keep else 65535) if vector else 1
        if keep:
            if scalar == 2:
                values = [str(int.from_bytes(self.take(4), "little", signed=True)) for _ in range(count)]
            elif scalar == 3:
                values = [self.text() for _ in range(count)]
            elif scalar == 6:
                values = [f"{self.number()}x{self.number()}" for _ in range(count)]
            elif scalar == 10:
                values = [",".join(f"{self.number()}x{self.number()}" for _ in range(self.count(limit=4096))) for _ in range(count)]
            else:
                values = [self.number() for _ in range(count)]
            return values if vector else values[0]
        if scalar == 3:
            for _ in range(count):
                self.take(self.count(limit=1024 * 1024))
        elif scalar in _WIDTH:
            self.take(_WIDTH[scalar] * count)
        elif vector and scalar in (10, 11):
            for _ in range(count):
                self.take(self.count() * (16 if scalar == 10 else 4))
        else:
            raise ValueError("Unknown Orca option type")
        return None

    def preset(self) -> dict[str, Any]:
        row: dict[str, Any] = {"name": self.text()}
        self.text()  # relative path, never opened
        seen: set[int] = set()
        for _ in range(self.count(4, len(self.keys))):
            index = self.count(2, len(self.keys) - 1)
            if index in seen:
                raise ValueError("Repeated Orca setting")
            seen.add(index)
            key = self.keys[index]
            kind = self.types[index]
            # Only read numeric and named process choices with a known encoding.
            control = key in FIELDS and kind in (1, 2, 4, 9, _VECTOR + 1, _VECTOR + 2)
            value = self.option(kind, key in _FIELDS or control)
            if value is not None:
                row[key] = value
        parent, includes = self.text(), self.strings()
        if parent:
            row["inherits"] = parent
        if includes:
            row["includes"] = includes
        self.text()
        row["instantiation"] = self.text()
        if row["instantiation"] not in ("true", "false"):
            raise ValueError("Invalid Orca preset flag")
        if setting := self.text():
            row["setting_id"] = setting
        self.text()
        self.strings()
        return row

    def decode(self, vendor: str) -> dict[str, list[dict[str, Any]]]:
        if self.count(4) != 2 or self.text(1024) != vendor or not self.text(1024):
            raise ValueError("Unsupported Orca profile")
        self.keys = self.strings()
        self.types = [self.count(2) for _ in range(self.count())]
        enums = self.strings()
        if not enums or enums[0] or len(self.keys) != len(self.types) or len(set(self.keys)) != len(self.keys):
            raise ValueError("Invalid Orca dictionary")
        self.enums = enums
        for key, kind in zip(self.keys, self.types, strict=True):
            if not (1 <= kind <= 9 or _VECTOR < kind <= _VECTOR + 11 and kind != _VECTOR + 7):
                raise ValueError("Unknown Orca option type")
            if kind != _FIELDS.get(key, kind):
                raise ValueError("Wrong Orca setting type")
        result = {"model": self.models(vendor)}
        for group in ("process", "filament", "machine"):
            result[group] = [self.preset() for _ in range(self.count(4, 16384))]
        for rows in result.values():
            names = {row["name"] for row in rows}
            if "" in names or len(names) != len(rows):
                raise ValueError("Missing or repeated Orca profile name")
        if self.count() or self.stream.read(1):
            raise ValueError("Orca profile has errors or trailing data")
        return result


def read(path: Path) -> dict[str, list[dict[str, Any]]]:
    if not path.is_file() or path.stat().st_size > _LIMIT:
        raise ValueError("Invalid Orca profile file")
    with path.open("rb") as stream:
        header, data = stream.read(20), stream.read(_LIMIT + 1)
    if len(header) != 20 or len(data) > _LIMIT or header != struct.pack("<4sIQI", b"ZCRO", 2, len(data), zlib.crc32(data)):
        raise ValueError("Damaged or unsupported Orca profile")
    return _Reader(data).decode(path.stem)

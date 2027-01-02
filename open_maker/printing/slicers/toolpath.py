"""Read the native slicers' by-layer G-code, including object markers and the export checksum."""

import hashlib
import re
import time
from collections.abc import Callable
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from ...engine.errors import MakerError

GCODE = "Metadata/plate_1.gcode"
MAX_LINE = 64 * 1024
MAX_UNPACKED = 512 * 1024**2
SECONDS = 60  # and one more for each million bytes: a slow computer reads two or three in that time

_LABEL = re.compile(rb"; start printing object, unique label id: ([0-9]{1,20})")
_ORCA = re.compile(rb"; printing object .+ id:([0-9]+) copy 0")
_KLIPPER = re.compile(rb"EXCLUDE_OBJECT_START NAME=.+_id_([0-9]+)_copy_0")
_NUMBER = rb"(?:[0-9]{1,12}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})"
_POSITION = re.compile(rb" [XY][+-]?" + _NUMBER + rb"(?:\s|$)")
_EXTRUSION = re.compile(rb" E\+?(" + _NUMBER + rb")(?:\s|$)")
_PART = {b"Inner wall", b"Outer wall", b"Bottom surface", b"Top surface", b"Sparse infill",
         b"Internal solid infill", b"Bridge", b"Gap infill", b"Internal Bridge", b"Overhang wall"}


def check_archive(archive: ZipFile) -> None:
    members = archive.infolist()
    if (len(members) > 2048 or len(set(archive.namelist())) != len(members)
            or any(info.compress_type not in (ZIP_STORED, ZIP_DEFLATED) for info in members)
            or sum(info.file_size for info in members) > MAX_UNPACKED):
        raise ValueError


def verify(archive: ZipFile, expected: int, layers: int, cancelled: Callable[[], bool]) -> None:
    """Count only objects that actually receive extrusion, never purge lines or labels alone."""
    check_archive(archive)
    deadline = time.monotonic() + SECONDS + archive.getinfo(GCODE).file_size / 1e6
    # This is the slicer's file-format checksum, used only to detect incomplete exports.
    digest = hashlib.md5(usedforsecurity=False)
    seen: dict[str, set[int]] = {}
    printed: dict[str, set[int]] = {}
    active: dict[str, int] = {}
    started = ended = part = motion = known = False  # known: the objects that print now have been counted already
    changes = total = 0
    with archive.open(GCODE) as stream:
        for number, raw in enumerate(iter(lambda: stream.readline(MAX_LINE + 1), b"")):
            if number % 1024 == 0:
                if cancelled():
                    raise MakerError(409, "slicing_closed", "Open Maker is closing.")
                if time.monotonic() >= deadline:
                    raise MakerError(504, "slicer_timeout", "Checking the sliced file took too long.")
            total += len(raw)
            if total > MAX_UNPACKED or len(raw) > MAX_LINE:
                raise ValueError
            digest.update(raw)
            line = raw.strip()
            if line == b"; EXECUTABLE_BLOCK_START":
                if started:
                    raise ValueError
                started = True
            elif line == b"; EXECUTABLE_BLOCK_END":
                if not started or ended:
                    raise ValueError
                ended = True
            elif not started or ended:
                if line and not line.startswith(b";"):
                    raise ValueError
            elif line in (b"; CHANGE_LAYER", b";LAYER_CHANGE"):
                changes += 1
                part = False
            elif line.startswith((b"; FEATURE:", b";TYPE:")):
                part = line.partition(b":")[2].strip() in _PART
            elif "label" in active and re.fullmatch(rb"; printing object .+_id_[0-9]+_copy_0", line):
                # Bambu's additional name comment can use id_0 for every object.
                continue
            elif line.startswith((b"; start printing object", b"; printing object", b"EXCLUDE_OBJECT_START")):
                # Orca can emit a named marker and a unique label for the same object.
                for kind, pattern in (("label", _LABEL), ("orca", _ORCA), ("klipper", _KLIPPER)):
                    if match := pattern.fullmatch(line):
                        key = int(match[1])
                        active[kind] = key
                        known = False
                        ids = seen.setdefault(kind, set())
                        ids.add(key)
                        if len(ids) > expected:
                            raise ValueError
                        break
                else:
                    raise ValueError
            elif line.startswith(b"; stop printing object, unique label id:"):
                active.pop("label", None)
                known = False
            elif line.startswith(b"; stop printing object "):
                active.pop("orca", None)
                known = False
            elif line.startswith(b"EXCLUDE_OBJECT_END"):
                active.pop("klipper", None)
                known = False
            elif changes and part and not known and line.startswith((b"G1 ", b"G2 ", b"G3 ")):
                move = line.partition(b";")[0]
                if _POSITION.search(move) and (amount := _EXTRUSION.search(move)) and float(amount[1]) > 0:
                    motion = known = True
                    for kind, key in active.items():
                        printed.setdefault(kind, set()).add(key)

    if not ended or changes != layers or not motion or (expected > 1 and not seen) or printed != seen:
        raise ValueError
    for kind in ("orca", "klipper"):
        if kind in seen and seen[kind] != set(range(expected)):
            raise ValueError
    if any(len(ids) != expected for ids in seen.values()):
        raise ValueError
    checksum = GCODE + ".md5"
    if checksum in archive.namelist() and (archive.getinfo(checksum).file_size > 64
                                         or archive.read(checksum).strip().lower() != digest.hexdigest().encode()):
        raise ValueError

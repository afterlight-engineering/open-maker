"""A photo without everything that is not the picture: where and when it was taken, with which phone, and whose it is.

A phone writes all of that into the file, and often a second, uncropped picture or a short film behind the first. Only
the parts that a viewer needs to draw the picture are copied into a new file. Nothing is decoded here, so a
strange file never reaches an image library inside the server.
"""

from __future__ import annotations

import re
import struct
import zlib

_PNG = b"\x89PNG\r\n\x1a\n"
_PNG_KEPT = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}
_WEBP_KEPT = {b"VP8 ", b"VP8L", b"ALPH", b"VP8X"}
_WEBP_ALPHA = 0x10  # of the flags in VP8X: the others announce a profile, EXIF, XMP and a film
# JPEG's markers. Frames, tables and the restart interval make the picture. FFE0 to FFEF and comments hold what we leave out.
_START, _END, _SCAN = 0xD8, 0xD9, 0xDA
_FRAMES = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
_TABLES = {0xC4, 0xCC, 0xDB, 0xDD}
_NEXT_MARKER = re.compile(rb"\xff+([^\x00\xff\xd0-\xd7])")  # inside a scan, FF00 is a value and FFD0 to FFD7 only restart it
_EXIF, _ADOBE = (0xE1, b"Exif\0\0"), (0xEE, b"Adobe")
_ORIENTATION = 0x0112


class NotAPhoto(ValueError):
    """The file is not what it says it is, or it is damaged."""


def only_the_picture(data: bytes, media_type: str) -> bytes:
    try:
        return {"image/jpeg": _jpeg, "image/png": _png, "image/webp": _webp}[media_type](data)
    except (IndexError, struct.error) as exc:  # it ends in the middle of something
        raise NotAPhoto from exc


def sides(data: bytes, media_type: str) -> tuple[int, int] | None:
    """How wide and how high it is drawn. For what comes out of `only_the_picture`; a WebP doesn't say it in one place."""

    if media_type == "image/png":
        return struct.unpack_from(">LL", data, 16)
    turned, at = 1, 2
    while media_type == "image/jpeg" and at + 9 <= len(data):
        marker, length = struct.unpack_from(">xBH", data, at)
        if marker == _EXIF[0]:
            turned = _orientation(data[at + 4 + len(_EXIF[1]) : at + 2 + length])
        if marker in _FRAMES:
            high, wide = struct.unpack_from(">HH", data, at + 5)
            return (high, wide) if turned > 4 else (wide, high)
        at += 2 + length
    return None


def _jpeg(data: bytes) -> bytes:
    if data[:2] != bytes((0xFF, _START)):
        raise NotAPhoto
    kept: list[bytes] = []
    turned, frame, scans, at = 1, False, 0, 2
    while at < len(data):
        if data[at] != 0xFF:
            raise NotAPhoto
        while data[at] == 0xFF:  # any number of them may stand before a marker
            at += 1
        marker = data[at]
        at += 1
        if marker == _END:  # whatever follows is another picture or a film
            break
        (length,) = struct.unpack_from(">H", data, at)
        inside = data[at + 2 : at + length]
        if length < 2 or len(inside) != length - 2:
            raise NotAPhoto
        at += length
        if marker == _EXIF[0] and inside.startswith(_EXIF[1]):
            turned = _orientation(inside[len(_EXIF[1]) :])
        elif marker == _ADOBE[0] and inside.startswith(_ADOBE[1]) and len(inside) >= 12:  # says how the colours are written
            kept.append(_segment(marker, inside[:12]))
        elif marker in _FRAMES or marker in _TABLES:
            frame = frame or marker in _FRAMES
            kept.append(_segment(marker, inside))
        elif marker == _SCAN:
            following = _NEXT_MARKER.search(data, at)
            end = following.start() if following else len(data)
            kept.append(_segment(marker, inside) + data[at:end])
            scans, at = scans + 1, end
    if not frame or not scans:
        raise NotAPhoto
    # A phone does not turn the picture itself, it only notes how it was held. Without that note it would lie on its side.
    note = _segment(_EXIF[0], _EXIF[1] + struct.pack(">2sHLHHHLHHL", b"MM", 42, 8, 1, _ORIENTATION, 3, 1, turned, 0, 0)) if 2 <= turned <= 8 else b""
    return bytes((0xFF, _START)) + note + b"".join(kept) + bytes((0xFF, _END))


def _segment(marker: int, inside: bytes) -> bytes:
    return struct.pack(">BBH", 0xFF, marker, len(inside) + 2) + inside


def _orientation(tiff: bytes) -> int:
    """1 to 8, how the phone was held; 1 when it does not say so in a way that can be read."""

    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    try:
        (first,) = struct.unpack_from(f"{order}L", tiff, 4) if order else (0,)
        (entries,) = struct.unpack_from(f"{order}H", tiff, first) if order else (0,)
        for entry in range(entries):
            tag, kind, _, value = struct.unpack_from(f"{order}HHLH", tiff, first + 2 + 12 * entry)
            if tag == _ORIENTATION and kind == 3:
                return value
    except struct.error:
        pass
    return 1


def _png(data: bytes) -> bytes:
    if not data.startswith(_PNG):
        raise NotAPhoto
    kept, names, at = [_PNG], [], len(_PNG)
    while b"IEND" not in names:
        length, name = struct.unpack_from(">L4s", data, at)
        inside = data[at + 8 : at + 8 + length]
        if len(inside) != length:
            raise NotAPhoto
        at += length + 12
        if name in _PNG_KEPT:
            names.append(name)
            kept.append(struct.pack(">L4s", length, name) + inside + struct.pack(">L", zlib.crc32(name + inside)))
    if names[0] != b"IHDR" or b"IDAT" not in names:
        raise NotAPhoto
    return b"".join(kept)


def _webp(data: bytes) -> bytes:
    form, size, kind = struct.unpack_from("<4sL4s", data)
    if (form, kind) != (b"RIFF", b"WEBP"):
        raise NotAPhoto
    kept, names, at, end = [], [], 12, min(len(data), size + 8)
    while at < end:
        name, length = struct.unpack_from("<4sL", data, at)
        inside = data[at + 8 : at + 8 + length]
        if len(inside) != length:
            raise NotAPhoto
        at += 8 + length + length % 2
        if name in _WEBP_KEPT:
            if name == b"VP8X":
                inside = bytes((inside[0] & _WEBP_ALPHA,)) + inside[1:]
            names.append(name)
            kept.append(struct.pack("<4sL", name, length) + inside + b"\0" * (length % 2))
    if b"VP8 " not in names and b"VP8L" not in names:  # a film has its pictures elsewhere
        raise NotAPhoto
    body = b"".join(kept)
    return struct.pack("<4sL4s", b"RIFF", len(body) + 4, b"WEBP") + body

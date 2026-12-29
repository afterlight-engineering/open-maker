"""The print role and tool names declared by a local plugin."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from ..words import understood

if TYPE_CHECKING:
    from pathlib import Path

MANIFEST = "open-maker.json"
MAX_BYTES = 16_384
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
_PRINTER = {"state", "loaded", "can", "send", "start"}
_PRINTER_OPTIONAL = {"picture", "pause", "go_on", "stop", "light"}
_SLICER = {"here", "settings", "slice"}


@dataclass(frozen=True)
class Declaration:
    fills: Literal["printer", "slicer"]
    server: str
    calls: dict[str, str]


@dataclass(frozen=True)
class Installed:
    plug: Declaration
    folder: Path
    program: dict[str, Any]
    allowed: bool


def declaration(folder: Path) -> Declaration | None:
    path = folder / MANIFEST
    if path.is_symlink():
        return None
    try:
        with path.open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None
        value = understood(raw)
    except (OSError, ValueError):
        return None
    if not isinstance(value, dict):
        return None
    fills, server, calls = value.get("fills"), value.get("server"), value.get("calls")
    if fills not in ("printer", "slicer") or not isinstance(server, str) or not _NAME.fullmatch(server) or not isinstance(calls, dict):
        return None
    required = _PRINTER if fills == "printer" else _SLICER
    allowed = required | _PRINTER_OPTIONAL if fills == "printer" else required
    if not required <= calls.keys() <= allowed or not all(isinstance(tool, str) and _NAME.fullmatch(tool) for tool in calls.values()):
        return None
    return Declaration("printer" if fills == "printer" else "slicer", server.lower(), calls)

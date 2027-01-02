"""The print role and tool names declared by a local plugin."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from ..words import understood

if TYPE_CHECKING:
    from pathlib import Path

MANIFEST = "open-maker.json"
MAX_BYTES = 16_384
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
_SLICER = {"here", "settings", "slice"}
_PRINTER, _PRINTER_MAY = {"state", "loaded", "can", "send", "start"}, {"pause", "go_on", "stop", "light"}


@dataclass(frozen=True)
class Declaration:
    fills: Literal["slicer", "printer"]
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
    if path.is_symlink() or not path.is_file():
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
    if fills not in ("slicer", "printer") or not isinstance(server, str) or not _NAME.fullmatch(server) or not isinstance(calls, dict):
        return None
    needs, may = (_SLICER, set()) if fills == "slicer" else (_PRINTER, _PRINTER_MAY)
    if not needs <= calls.keys() <= needs | may or not all(isinstance(tool, str) and _NAME.fullmatch(tool) for tool in calls.values()):
        return None
    return Declaration(fills, server.lower(), calls)


def approval(plug: Declaration, programs: dict[str, Any]) -> str:
    """Remember the approved commands and tool names without saving environment values."""
    return hashlib.sha256(json.dumps([plug.server, plug.calls, programs], sort_keys=True).encode()).hexdigest()

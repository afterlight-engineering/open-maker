"""One finished slice per version. Never trust a project file as evidence of a prior review."""

from __future__ import annotations

import hashlib
import json
import secrets
from contextlib import suppress
from io import BytesIO
from typing import TYPE_CHECKING, Any
from zipfile import ZIP_DEFLATED, ZipFile

from ..designs import inside
from ..engine.errors import MakerError
from ..system import put
from ..words import understood
from .jobs import MAX_RETAINED, Artifact, Review, snapshot
from .slicers import multiplate

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from ..designs import Version


def changed() -> MakerError:
    return MakerError(409, "saved_slice_changed", "The saved slice or its settings changed. Check Prepare before slicing again.")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _matches(path: Path, digest: str) -> bool:
    if not path.is_file() or path.stat().st_size > MAX_RETAINED:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == digest


class SavedSlice:
    """Keep the printable file with the model and the trusted receipt in app settings."""

    def __init__(self, settings: Path, design: str, version: Version) -> None:
        # macOS may spell the same project root /var or /private/var.
        # Resolve only the root. Keep refusing links within the project.
        folder = version.folder
        self.folder = inside(folder.parent.parent.resolve(), folder.parent.name, folder.name)
        slot = _digest(json.dumps([design, version.number]).encode())
        self.cache = inside(settings.resolve(), "slices", slot)
        self.receipt = inside(self.cache, "latest.json")

    def _read(self) -> dict[str, Any]:
        if not self.receipt.exists():
            return {}
        if self.receipt.stat().st_size > 4 * 1024**2:
            raise changed()
        value = understood(self.receipt.read_bytes())
        if not isinstance(value, dict):
            raise changed()
        return value

    def _file(self, archive: bool) -> Path:
        return inside(self.folder, "sliced.gcode.3mf" if archive else "sliced.gcode")

    def save(self, result: Artifact | Review, setup: dict[str, Any], check: Callable[[], None]) -> str:
        previous = self._read()
        batch = isinstance(result, Review)
        items = result.items if isinstance(result, Review) else [result]
        identity = _digest(json.dumps([batch, [item.result["job"] for item in items]]).encode())
        archive = batch or items[0].result["filename"].endswith(".3mf")
        target = self._file(archive)
        if target.exists() and (previous.get("archive") != archive or not _matches(target, previous["digest"])):
            raise changed()  # a user-created or manually edited file
        if target.exists() and previous.get("id") == identity:
            return identity
        if isinstance(result, Review):
            combined = BytesIO()
            with ZipFile(combined, "w", ZIP_DEFLATED, compresslevel=1) as output:
                multiplate.combine(items, output)
            data = combined.getvalue()
        else:
            data = result.data
        if len(data) > MAX_RETAINED:
            raise changed()
        rows = [{"fingerprint": item.fingerprint, "digest": _digest(item.data), "result": item.result} for item in items]
        record = {"id": identity, "digest": _digest(data), "archive": archive, "setup": setup, "rows": rows}
        encoded = json.dumps(record, allow_nan=False).encode()
        if len(encoded) > 4 * 1024**2:
            raise changed()
        self.cache.mkdir(parents=True, exist_ok=True)
        # Combining changes the container. Retain the exact individual downloads too.
        if batch:
            for row, item in zip(rows, items, strict=True):
                put(inside(self.cache, row["digest"] + ".3mf"), item.data, 0o600)
        check()
        put(target, data)
        put(self.receipt, encoded, 0o600)
        with suppress(OSError, KeyError, TypeError):
            if previous and previous["archive"] != archive:
                old = self._file(not archive)
                if _matches(old, previous["digest"]):
                    old.unlink()
            keep = {row["digest"] for row in rows} if batch else set()
            for row in previous.get("rows", []):
                if row["digest"] not in keep:
                    inside(self.cache, row["digest"] + ".3mf").unlink(missing_ok=True)
        return record["id"]

    def open(self, saved: str) -> dict[str, Any]:
        record = self._read()
        if not saved or record.get("id") != saved or not _matches(self._file(record["archive"]), record["digest"]):
            raise changed()
        self.record = record
        return {**record["setup"], "background": False}

    def plate(self, index: int, key: str, supports: bool, setup: dict[str, Any], state: str) -> Artifact:
        rows = self.record["rows"]
        if index >= len(rows):
            raise changed()
        row = rows[index]
        if not key or key != row["fingerprint"] or supports != row["result"]["supports"]:
            raise changed()
        path = inside(self.cache, row["digest"] + ".3mf") if self.record["setup"].get("all_plates") else self._file(self.record["archive"])
        data = snapshot(path, path.parent)
        if _digest(data) != row["digest"]:
            raise changed()
        return Artifact(key, data, {**row["result"], "job": secrets.token_urlsafe(24)}, setup, state)

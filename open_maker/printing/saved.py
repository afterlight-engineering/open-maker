"""One printable file per version and one cached review per design."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from contextlib import suppress
from io import BytesIO
from typing import TYPE_CHECKING, Any
from zipfile import ZIP_DEFLATED, ZipFile

from ..designs import inside
from ..engine.errors import MakerError
from ..roots import folders_in
from ..system import patiently, put
from ..words import understood
from .jobs import MAX_RETAINED, Artifact, Review, snapshot
from .slicers import multiplate

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from ..designs import Designs


def changed() -> MakerError:
    return MakerError(409, "saved_slice_changed", "The saved slice or its settings changed. Check Prepare before slicing again.")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _matches(path: Path, digest: str) -> bool:
    if not path.is_file() or path.stat().st_size > MAX_RETAINED:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == digest


def _slot(design: str, number: int) -> str:
    return _digest(json.dumps([design, number]).encode())


def _receipt(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > 8 * 1024**2 + 64:
        raise changed()
    value = understood(patiently(path.read_bytes))
    if not isinstance(value, dict):
        raise changed()
    if "pending" in value and not (isinstance(value["pending"], dict) and isinstance(value.get("previous"), dict)):
        raise changed()
    return value


def _remove_copies(cache: Path, keep: set[str]) -> None:
    for path in cache.iterdir():
        if re.fullmatch(r"[0-9a-f]{64}\.3mf", path.name) and path.stem not in keep:
            with suppress(OSError):
                inside(cache, path.name).unlink()


def _plates(record: dict[str, Any]) -> list[str]:
    if "setup" not in record:  # Only the proof of ownership remains.
        return []
    if not isinstance(record["setup"], dict):
        raise changed()
    return [row["digest"] for row in record["rows"]] if record["setup"].get("all_plates") else []


def _without_copies(record: dict[str, Any]) -> dict[str, Any]:
    """Enough to recognise our printable file for duplication or replacement. A single plate has no copies, so its review stays."""
    return {"archive": record["archive"], "digest": record["digest"]} if _plates(record) else record


class SavedSlice:
    """Keep the printable file with the model and the trusted receipt in app settings."""

    def __init__(self, settings: Path, design: str, folder: Path) -> None:
        self.settings, self.design = settings, design
        # macOS may spell the same project root /var or /private/var.
        # Resolve only the root. Keep refusing links within the project.
        self.folder = inside(folder.parent.parent.resolve(), folder.parent.name, folder.name)
        self.cache = inside(settings.resolve(), "slices", _slot(design, int(folder.name)))
        self.receipt = inside(self.cache, "latest.json")

    def _read(self) -> dict[str, Any]:
        value = _receipt(self.receipt)
        # An interruption between the two replacements can leave either file on disk.
        if "pending" in value:
            pending = value["pending"]
            if _matches(self._file(pending["archive"]), pending["digest"]):
                return pending
            return value["previous"]
        return value

    @classmethod
    def _versions(cls, settings: Path, design: str, project: Path) -> Iterator[SavedSlice]:
        for folder in folders_in(project):
            if re.fullmatch(r"[1-9][0-9]*", folder.name):
                with suppress(OSError):
                    store = cls(settings, design, folder)
                    if store.cache.is_dir():
                        yield store

    def _retire(self, record: dict[str, Any]) -> None:
        if _plates(record):
            put(self.receipt, json.dumps(_without_copies(record)).encode(), 0o600)
        _remove_copies(self.cache, set())

    @staticmethod
    def _keep_latest(stores: list[SavedSlice]) -> None:
        # Older releases kept every batch. The last one saved may have a lower version number.
        stores.sort(key=lambda store: store.receipt.stat().st_mtime_ns if store.receipt.exists() else 0, reverse=True)
        kept = False
        for store in stores:
            with suppress(OSError, ValueError, KeyError, TypeError):
                record = store._read()
                if not kept and "id" in record and store._file(record["archive"]).is_file():
                    _remove_copies(store.cache, set(_plates(record)))
                    kept = True
                else:
                    store._retire(record)

    @classmethod
    def sweep(cls, settings: Path, designs: Designs) -> None:
        """Remove unclaimed copies only when all the design folders are available."""
        with suppress(OSError, ValueError):
            root = inside(settings.resolve(), "slices")
            if not root.is_dir():
                return
            with designs.held(), designs._alone():
                left = {path.name for path in folders_in(root) if re.fullmatch(r"[0-9a-f]{64}", path.name) and any(path.glob("*.3mf"))}
                if not left:
                    return
                unread = False
                for design, project in designs.projects_with_trash().items():
                    try:
                        mine = {_slot(design, int(path.name)) for path in project.iterdir() if re.fullmatch(r"[1-9][0-9]*", path.name)}
                    except OSError:
                        unread = True
                        continue
                    if mine & left:
                        cls._keep_latest(list(cls._versions(settings, design, project)))
                        left -= mine
                    if not left:
                        return
                if unread or not designs.all_there():
                    return
                for name in left:
                    with suppress(OSError, ValueError, KeyError, TypeError):
                        cls._let_go(root / name)

    @staticmethod
    def _let_go(cache: Path) -> None:
        # The design may come back with its folder. Without the receipt its printable file would pass for somebody else's, and block the next slice.
        receipt = inside(cache, "latest.json")
        value = _receipt(receipt)
        if value:
            short = {name: _without_copies(record) for name, record in value.items()} if "pending" in value else _without_copies(value)
            if short != value:
                put(receipt, json.dumps(short).encode(), 0o600)
        _remove_copies(cache, set())
        if not value:
            cache.rmdir()

    @classmethod
    def owned(cls, settings: Path, design: str, folder: Path) -> tuple[Path, ...]:
        """Only a matching local receipt identifies a generated file and its private copies."""
        try:
            store = cls(settings, design, folder)
            record = store._read()
            target = store._file(record["archive"])
            if not _matches(target, record["digest"]):
                return ()
            copies = tuple(inside(store.cache, digest + ".3mf") for digest in _plates(record))
            return target, *copies, store.receipt
        except (OSError, ValueError, KeyError, TypeError):
            return ()

    def _file(self, archive: bool) -> Path:
        return inside(self.folder, "sliced.gcode.3mf" if archive else "sliced.gcode")

    def _before(self) -> dict[str, Any]:
        """What was saved last. When nobody can read any more whose the file is, it is kept under another name, and the next one can be saved."""
        try:
            record = self._read()
            return record and {**record, "archive": record["archive"], "digest": record["digest"]}
        except (ValueError, KeyError, TypeError):
            mark = secrets.token_hex(3)
            for path in (self.receipt, self._file(True), self._file(False)):
                if path.is_file():
                    name, dot, kind = path.name.partition(".")
                    patiently(lambda path=path, to=f"{name}.before-{mark}{dot}{kind}": os.replace(path, path.with_name(to)))
            return {}

    def save(self, result: Artifact | Review, setup: dict[str, Any], check: Callable[[], None]) -> str:
        previous = self._before()
        batch = isinstance(result, Review)
        items = result.items if isinstance(result, Review) else [result]
        identity = _digest(json.dumps([batch, [item.result["job"] for item in items]]).encode())
        archive = batch or items[0].result["filename"].endswith(".3mf")
        target = self._file(archive)
        if target.exists() and previous.get("id") == identity:
            if previous["archive"] != archive or not _matches(target, previous["digest"]):
                raise changed()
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
        # Stage the receipt before replacing the user's file. The existing file's
        # digest selects the right receipt even if the app stops between writes.
        staged = json.dumps({"previous": previous, "pending": record}, allow_nan=False).encode()
        added = []
        try:
            if batch:
                for row, item in zip(rows, items, strict=True):
                    path = inside(self.cache, row["digest"] + ".3mf")
                    if not path.exists():
                        added.append(path)
                    put(path, item.data, 0o600)
            check()
            # Combining the plates can take time. Check ownership at the point of replacement.
            target = self._file(archive)
            exists = target.exists()
            if exists and (previous.get("archive") != archive or not _matches(target, previous["digest"])):
                raise changed()
            put(self.receipt, staged, 0o600)
            if not exists or previous.get("digest") != record["digest"]:
                put(target, data)
        except (OSError, MakerError):
            for path in added:
                with suppress(OSError):
                    path.unlink(missing_ok=True)
            raise
        with suppress(OSError):
            put(self.receipt, encoded, 0o600)
        with suppress(OSError, KeyError, TypeError):
            if previous and previous["archive"] != archive:
                old = self._file(not archive)
                if _matches(old, previous["digest"]):
                    old.unlink()
            _remove_copies(self.cache, {row["digest"] for row in rows} if batch else set())
        for store in self._versions(self.settings, self.design, self.folder.parent):
            if store.cache != self.cache:
                with suppress(OSError, ValueError, KeyError, TypeError):
                    store._retire(store._read())
        return record["id"]

    def open(self, saved: str) -> dict[str, Any]:
        record = self._read()
        if "digest" in record and "id" not in record:
            raise MakerError(409, "saved_slice_changed", "Only the plates of the latest slice are kept. Slice this version again to review it.")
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

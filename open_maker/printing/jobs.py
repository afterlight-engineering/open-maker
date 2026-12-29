"""Run one slice at a time. Keep recent output in private temporary directories."""

from __future__ import annotations

import secrets
import tempfile
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError, error_payload


class SliceJobs:
    """One local slicer at a time. Keep a bounded history for callers that poll."""

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="maker-slice")
        self._lock = threading.Lock()
        self._jobs: dict[str, Future[dict[str, Any]]] = {}
        self._closed = False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._worker.shutdown(wait=False, cancel_futures=True)

    @property
    def busy(self) -> bool:
        with self._lock:
            return any(not future.done() for future in self._jobs.values())

    def submit(self, work: Callable[[], dict[str, Any]], background: bool) -> dict[str, Any]:
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            if sum(not future.done() for future in self._jobs.values()) >= 8:
                raise MakerError(409, "slicer_busy", "The slicing queue is full. Try again when a job finishes.")
            if len(self._jobs) >= 32:
                del self._jobs[next(key for key, future in self._jobs.items() if future.done())]
            ticket = secrets.token_urlsafe(18)
            task = self._worker.submit(work)
            self._jobs[ticket] = task
        if background:
            return {"ticket": ticket}
        try:
            return task.result()
        except CancelledError as exc:
            raise MakerError(409, "slicing_closed", "Open Maker is closing.") from exc
        finally:
            with self._lock:
                self._jobs.pop(ticket, None)

    def status(self, ticket: Any) -> dict[str, Any]:
        with self._lock:
            future = self._jobs.get(ticket) if isinstance(ticket, str) else None
        if future is None or future.cancelled():
            raise MakerError(404, "unknown_slice", "This slicing job is no longer available.")
        if not future.done():
            return {"state": "running" if future.running() else "waiting"}
        try:
            return {"state": "done", "result": future.result()}
        except MakerError as exc:
            return {"state": "failed", "error": error_payload(exc)["error"]}
        except Exception:  # noqa: BLE001 - keep the worker's exception and local paths off the page
            return {"state": "failed", "error": {"code": "slice_failed", "message": "Slicing failed. Try again."}}


def _stamp(path: Path) -> tuple[int, ...]:
    info = path.stat(follow_symlinks=False)
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size


@dataclass
class Artifact:
    fingerprint: str
    folder: tempfile.TemporaryDirectory[str]
    file: Path
    result: dict[str, Any]
    setup: dict[str, Any]
    state: str
    stamp: tuple[int, ...]
    readers: int = 0
    expired: bool = False

    def present(self) -> bool:
        try:
            return self.stamp == _stamp(self.file)
        except OSError:
            return False

    def expire(self) -> None:
        self.expired = True
        if not self.readers:
            self.folder.cleanup()


class Artifacts:
    """Keep the reviewed bytes and their inputs together. Only the backend sees paths."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._files: OrderedDict[str, Artifact] = OrderedDict()
        self._closed = False

    def lookup(self, fingerprint: str, supports: bool, *, reviewing: bool) -> dict[str, Any] | None:
        with self._lock:
            for item in self._files.values():
                if fingerprint and item.fingerprint == fingerprint and item.result["supports"] == supports and item.present():
                    if reviewing:
                        self._files.move_to_end(item.result["job"])
                    return item.result.copy()
        return None

    def reviewed(self, job: Any) -> Artifact:
        with self._lock:
            return self._reviewed(job)

    def _reviewed(self, job: Any) -> Artifact:
        item = self._files.get(job) if isinstance(job, str) else None
        if not item or not item.present():
            raise MakerError(404, "unknown_slice", "This slice has expired. Slice again.")
        return item

    @contextmanager
    def reading(self, job: str) -> Iterator[Artifact]:
        # Let an active reader finish even if a newer slice takes this job's place.
        with self._lock:
            item = self._reviewed(job)
            item.readers += 1
        try:
            yield item
        finally:
            with self._lock:
                item.readers -= 1
                if item.expired and not item.readers:
                    item.folder.cleanup()

    def previous(self, given: dict[str, Any]) -> Artifact | None:
        with self._lock:
            for item in reversed(self._files.values()):
                if all(given.get(k) == item.setup[k] for k in ("design", "number")) and item.setup["plate"] == given.get("plate", 1):
                    return item
        return None

    def keep(self, fingerprint: str, folder: tempfile.TemporaryDirectory[str], file: Path, result: dict[str, Any], setup: dict[str, Any], state: str) -> dict[str, Any]:
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            job = secrets.token_urlsafe(24)
            kept = {**result, "job": job}
            self._files[job] = Artifact(fingerprint, folder, file, kept, setup, state, _stamp(file))
            if len(self._files) > 4:
                self._files.popitem(last=False)[1].expire()
            return kept.copy()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            for item in self._files.values():
                item.expire()
            self._files.clear()

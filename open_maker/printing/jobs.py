"""Run one slice at a time. Keep a bounded number of immutable results."""

from __future__ import annotations

import os
import secrets
import stat
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError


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

    def enqueue(self, work: Callable[[], dict[str, Any]], background: bool) -> tuple[str, Future[dict[str, Any]]]:
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            if sum(not future.done() for future in self._jobs.values()) >= 8:
                raise MakerError(409, "slicer_busy", "The slicing queue is full. Try again when a job finishes.")
            if len(self._jobs) >= 32:
                del self._jobs[next(key for key, task in self._jobs.items() if task.done())]
            ticket = secrets.token_urlsafe(18)
            task = self._worker.submit(_background, work) if background else self._worker.submit(work)
            self._jobs[ticket] = task
        return ticket, task

    def wait(self, ticket: str, task: Future[dict[str, Any]]) -> dict[str, Any]:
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
        return future.result()


def _background(work: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    # Never retain a worker traceback (including meshes and AI clients) in ticket history.
    try:
        return {"state": "done", "result": work()}
    except MakerError as exc:
        return {"state": "failed", "error": {"code": exc.code, "message": str(exc)}}
    except Exception:  # noqa: BLE001 - never expose paths or provider details
        return {"state": "failed", "error": {"code": "slice_failed", "message": "Slicing failed. Try again."}}


MAX_FILE = 128 * 1024**2
MAX_RETAINED = 256 * 1024**2


def snapshot(file: Path, folder: Path) -> bytes:
    """Only a regular, private file in this job can supply reviewed bytes."""
    error = MakerError(422, "slice_output", "The sliced file changed, is empty or exceeds 128 MiB. Slice again.")
    root = folder.resolve()
    path = file.absolute()
    if not path.is_relative_to(root) or path.resolve() != path:
        raise error
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or not 0 < before.st_size <= MAX_FILE:
        raise error
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        if not os.path.samestat(before, os.fstat(source.fileno())):
            raise error
        data = source.read(before.st_size + 1)
        after = os.fstat(source.fileno())
    if len(data) != before.st_size or after.st_mtime_ns != before.st_mtime_ns or after.st_nlink != 1:
        raise error
    return data


@dataclass(frozen=True)
class Artifact:
    fingerprint: str
    data: bytes
    result: dict[str, Any]
    setup: dict[str, Any]


class Artifacts:
    """A job ID refers only to the immutable bytes reviewed by the backend."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._files: OrderedDict[str, Artifact] = OrderedDict()
        self._closed = False

    def lookup(self, fingerprint: str, supports: bool) -> Artifact | None:
        with self._lock:
            return next((item for item in self._files.values() if fingerprint and item.fingerprint == fingerprint
                         and item.result["supports"] == supports), None)

    def reviewed(self, job: Any) -> Artifact:
        with self._lock:
            item = self._files.get(job) if isinstance(job, str) else None
            if not item:
                raise MakerError(404, "unknown_slice", "This slice has expired. Slice again.")
            return item

    def previous(self, given: dict[str, Any]) -> Artifact | None:
        with self._lock:
            for item in reversed(self._files.values()):
                if all(given.get(k) == item.setup[k] for k in ("design", "number")) and item.setup["plate"] == given.get("plate", 1):
                    return item
        return None

    def publish(self, item: Artifact) -> dict[str, Any]:
        """Only a successful review may update recency or evict another file."""
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            job = item.result["job"]
            self._files[job] = item
            self._files.move_to_end(job)
            while len(self._files) > 4 or sum(len(one.data) for one in self._files.values()) > MAX_RETAINED:
                self._files.popitem(last=False)
            return item.result.copy()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._files.clear()

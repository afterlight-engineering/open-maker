"""Run one slice at a time. Keep a bounded number of immutable results."""

from __future__ import annotations

import hashlib
import os
import secrets
import stat
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError


class Progress:
    """How far one job is, and whether somebody left it."""

    def __init__(self) -> None:
        self.plates: tuple[int, int] | None = None
        self.left = False
        self.ends: Callable[[], None] | None = None  # the slicer that works for it at the moment

    def __call__(self, plate: int, total: int) -> None:
        self.plates = plate, total

    def check(self) -> None:
        if self.left:
            raise MakerError(409, "slice_left", "This slice was stopped.")


class SliceJobs:
    """One local slicer at a time. Keep a bounded history for callers that poll."""

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="maker-slice")
        self._lock = threading.Lock()
        self._jobs: dict[str, Future[dict[str, Any]]] = {}
        self._progress: dict[str, Progress] = {}
        self._closed = False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._worker.shutdown(wait=False, cancel_futures=True)

    @property
    def busy(self) -> bool:
        with self._lock:
            return any(not future.done() for future in self._jobs.values())

    def enqueue(self, work: Callable[[Progress], dict[str, Any]], background: bool) -> tuple[str, Future[dict[str, Any]]]:
        progress = Progress()

        def run() -> dict[str, Any]:
            try:
                return work(progress)
            finally:
                with self._lock:
                    self._progress.pop(ticket, None)

        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            if sum(not future.done() for future in self._jobs.values()) >= 8:
                raise MakerError(409, "slicer_busy", "The slicing queue is full. Try again when a job finishes.")
            if len(self._jobs) >= 32:
                del self._jobs[next(key for key, task in self._jobs.items() if task.done())]
            ticket = secrets.token_urlsafe(18)
            task = self._worker.submit(_background, run) if background else self._worker.submit(run)
            self._jobs[ticket] = task
            if not task.done():
                self._progress[ticket] = progress
        return ticket, task

    def leave(self, ticket: Any) -> None:
        """Nobody waits for it any more. It ends at once, and never takes the place of a file that was saved before."""

        with self._lock:
            task = self._jobs.get(ticket) if isinstance(ticket, str) else None
            if task is None or task.done():
                return
            progress = self._progress.pop(ticket, None)
            if task.cancel():
                del self._jobs[ticket]
                return
            if progress is None:
                return
            progress.left = True
            ends = progress.ends
        if ends:
            ends()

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
            progress = self._progress.get(ticket) if future else None
        if future is None or future.cancelled():
            raise MakerError(404, "unknown_slice", "This slicing job is no longer available.")
        if not future.done():
            if progress and progress.plates:
                return {"state": "running", "plate": progress.plates[0], "plates": progress.plates[1]}
            return {"state": "running" if future.running() else "waiting"}
        return future.result()


def _background(work: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    # Never retain a worker traceback (including meshes and AI clients) in ticket history.
    try:
        return {"state": "done", "result": work()}
    except MakerError as exc:
        error: dict[str, Any] = {"code": exc.code, "message": str(exc)}
        if exc.fields:
            for key in ("plate", "plates"):
                value = exc.fields.get(key, "")
                if value.isascii() and value.isdigit() and 0 < len(value) <= 6:
                    error[key] = int(value)
        return {"state": "failed", "error": error}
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
    state: str

    @cached_property
    def preview_key(self) -> str:
        # A reopened review has new job IDs but identical instructions.
        return Path(self.result["filename"]).suffix + hashlib.sha256(self.data).hexdigest()


def check_size(items: list[Artifact]) -> None:
    if sum(len(item.data) for item in items) > MAX_RETAINED:
        raise MakerError(422, "slice_output", "The sliced plates exceed 256 MiB. Slice one plate at a time.")


@dataclass(frozen=True)
class Review:
    items: list[Artifact]
    filename: str = ""  # Only a batch has a combined download.


class Artifacts:
    """A job ID refers only to the immutable bytes reviewed by the backend."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reviews: OrderedDict[str, Review] = OrderedDict()
        self._closed = False

    def _items(self) -> Iterator[Artifact]:
        for review in reversed(self._reviews.values()):
            yield from review.items

    def lookup(self, fingerprint: str, supports: bool) -> Artifact | None:
        with self._lock:
            return next((item for item in self._items() if fingerprint and item.fingerprint == fingerprint
                         and item.result["supports"] == supports), None)

    def reviewed(self, job: Any) -> Artifact:
        with self._lock:
            for item in self._items():
                if item.result["job"] == job:
                    return item
        raise MakerError(404, "unknown_slice", "This slice has expired. Slice again.")

    def batch(self, key: str) -> Review:
        with self._lock:
            review = self._reviews.get(key)
            if not review or not review.filename:
                raise MakerError(404, "unknown_slice", "This set of plates has expired. Slice again.")
            return review

    def previous(self, given: dict[str, Any]) -> Artifact | None:
        with self._lock:
            for item in self._items():
                if all(given.get(k) == item.setup[k] for k in ("design", "number")) and item.setup["plate"] == given.get("plate", 1):
                    return item
        return None

    def _single(self, item: Artifact) -> dict[str, Any]:
        reply = item.result.copy()
        if reply.get("plates", 1) > 1:
            # Only report plate numbers. Job IDs belong to the caller that requested them.
            reply["retained"] = sorted({plate.setup["plate"] for plate in self._items()
                                        if plate.state == item.state and plate.setup["design"] == item.setup["design"]
                                        and plate.setup["number"] == item.setup["number"]})
        return reply

    def publish(self, item: Artifact | Review) -> dict[str, Any]:
        """Only a successful review may update recency or evict another set of plates."""
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            if isinstance(item, Artifact):
                # A cached plate stays in its original batch and counts only once.
                for key, review in self._reviews.items():
                    if any(plate is item for plate in review.items):
                        self._reviews.move_to_end(key)
                        return self._single(item)
                key = item.result["job"]
                review = Review([item])
            else:
                # A repeated batch can reuse the entire reviewed set without evicting other reviews.
                key = next((key for key, old in self._reviews.items() if old == item), None) or secrets.token_urlsafe(24)
                review = item
            check_size(review.items)
            self._reviews[key] = review
            self._reviews.move_to_end(key)
            while len(self._reviews) > 4 or sum(len(plate.data) for plate in self._items()) > MAX_RETAINED:
                self._reviews.popitem(last=False)
            if isinstance(item, Artifact):
                return self._single(item)
            return {"batch": key, "filename": review.filename, "files": [plate.result.copy() for plate in review.items]}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._reviews.clear()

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

type Progress = Callable[[int, int], None]


class SliceJobs:
    """One local slicer at a time. Keep a bounded history for callers that poll."""

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="maker-slice")
        self._lock = threading.Lock()
        self._jobs: dict[str, Future[dict[str, Any]]] = {}
        self._progress: dict[str, tuple[int, int]] = {}
        self._closed = False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._worker.shutdown(wait=False, cancel_futures=True)

    @property
    def busy(self) -> bool:
        with self._lock:
            return any(not future.done() for future in self._jobs.values())

    def submit(self, work: Callable[[Progress], dict[str, Any]], background: bool) -> dict[str, Any]:
        def progress(plate: int, total: int) -> None:
            with self._lock:
                self._progress[ticket] = plate, total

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
                del self._jobs[next(key for key, future in self._jobs.items() if future.done())]
            ticket = secrets.token_urlsafe(18)
            task = self._worker.submit(run)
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
            progress = self._progress.get(ticket) if future else None
        if future is None or future.cancelled():
            raise MakerError(404, "unknown_slice", "This slicing job is no longer available.")
        if not future.done():
            if progress:
                return {"state": "running", "plate": progress[0], "plates": progress[1]}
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


@dataclass(frozen=True)
class Review:
    items: list[Artifact]
    filename: str = ""  # Only a batch has a ZIP name.

    def expire(self) -> None:
        for item in self.items:
            item.expire()


class Artifacts:
    """Keep the reviewed bytes and their inputs together. Only the backend sees paths."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reviews: OrderedDict[str, Review] = OrderedDict()
        self._closed = False

    def lookup(self, fingerprint: str, supports: bool, *, reviewing: bool) -> dict[str, Any] | None:
        with self._lock:
            for key, review in reversed(self._reviews.items()):
                for item in review.items:
                    if fingerprint and item.fingerprint == fingerprint and item.result["supports"] == supports and item.present():
                        if reviewing:
                            self._reviews.move_to_end(key)
                        return item.result.copy()
        return None

    def reviewed(self, job: Any) -> Artifact:
        with self._lock:
            return self._reviewed(job)

    def _reviewed(self, job: Any) -> Artifact:
        item = next((item for review in self._reviews.values() for item in review.items if item.result["job"] == job), None)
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
            for review in reversed(self._reviews.values()):
                for item in review.items:
                    if all(given.get(k) == item.setup[k] for k in ("design", "number")) and item.setup["plate"] == given.get("plate", 1):
                        return item
        return None

    def keep(self, fingerprint: str, folder: tempfile.TemporaryDirectory[str], file: Path, result: dict[str, Any],
             setup: dict[str, Any], state: str, pending: list[Artifact] | None = None) -> dict[str, Any]:
        kept = {**result, "job": secrets.token_urlsafe(24)}
        item = Artifact(fingerprint, folder, file, kept, setup, state, _stamp(file))
        if pending is None:
            self._publish(kept["job"], Review([item]))
        else:
            pending.append(item)
        return kept.copy()

    def complete(self, items: list[Artifact], filename: str) -> dict[str, Any]:
        batch = secrets.token_urlsafe(24)
        self._publish(batch, Review(items, filename))
        return {"batch": batch, "filename": filename, "files": [item.result.copy() for item in items]}

    def _publish(self, key: str, review: Review) -> None:
        # All plates enter and leave the history together.
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            for number, item in enumerate(review.items, 1):
                if not item.present():
                    raise MakerError(409, "slicing_changed", f"Plate {number} of {len(review.items)} changed. Slice again.")
            self._reviews[key] = review
            if len(self._reviews) > 4:
                self._reviews.popitem(last=False)[1].expire()

    def batch(self, key: str) -> Review:
        with self._lock:
            review = self._reviews.get(key)
            if not review or not review.filename or not all(item.present() for item in review.items):
                raise MakerError(404, "unknown_slice", "This set of plates has expired. Slice again.")
            return review

    def close(self) -> None:
        with self._lock:
            self._closed = True
            for review in self._reviews.values():
                review.expire()
            self._reviews.clear()

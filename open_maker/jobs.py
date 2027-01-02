"""What goes on with the plugins, and with the programs that are being installed. It belongs to the server: whoever comes back to the page sees the same."""

from __future__ import annotations

import queue
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from .engine.errors import MakerError

AT_ONCE = 2
# So long for the first answer, then for each file. A computer without the internet often says nothing at all.
FIRST_ANSWER, EACH_FILE = 6.0, 20.0
WAITING, FETCHING, COMPARING, REMOVING, FAILED = "waiting", "fetching", "comparing", "removing", "failed"


class Stopped(Exception):  # noqa: N818 - it is no error
    pass


class Job:
    def __init__(self, kind: str, again: dict[str, Any]) -> None:
        self.kind, self.again = kind, again  # "install", "update" or "remove", and what to ask for to try it again
        self.state, self.done, self.of, self.says = WAITING, 0, 0, ""
        self._stopped = threading.Event()
        self._answered = False

    def describe(self) -> dict[str, Any]:
        return {"kind": self.kind, "state": self.state, "done": self.done, "of": self.of, "says": self.says}

    def stop(self) -> None:
        self._stopped.set()

    @property
    def stopped(self) -> bool:
        return self._stopped.is_set()

    def go_on(self) -> None:
        if self._stopped.is_set():
            raise Stopped

    def step(self, done: int, of: int) -> None:
        self.go_on()
        self.state, self.done, self.of = FETCHING, done, of

    def comparing(self) -> None:
        self.go_on()
        self.state = COMPARING

    def patiently(self, get: Callable[[str], bytes]) -> Callable[[str], bytes]:
        """Fetches without ever hanging: it ends at once after *Stop*, and after some seconds without an answer."""

        def asked(url: str) -> bytes:
            self.go_on()
            answers: queue.SimpleQueue[Any] = queue.SimpleQueue()

            def ask() -> None:
                try:
                    answers.put(get(url))
                except BaseException as exc:  # noqa: BLE001
                    answers.put(exc)

            threading.Thread(target=ask, name="maker-fetch", daemon=True).start()
            until = time.monotonic() + (EACH_FILE if self._answered else FIRST_ANSWER)
            while True:
                try:
                    answer = answers.get(timeout=0.05)
                    break
                except queue.Empty:
                    self.go_on()
                    if time.monotonic() > until:
                        raise MakerError(502, "not_fetched", "GitHub doesn't answer. Are you online?") from None
            self._answered = True
            if isinstance(answer, BaseException):
                raise answer
            return answer

        return asked


class Jobs:
    """One for each plugin or program, and two that work at the same time. The others wait."""

    def __init__(self) -> None:
        self._now: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._places = threading.Semaphore(AT_ONCE)

    def all(self) -> dict[str, Job]:
        with self._lock:
            return dict(self._now)

    @property
    def at_work(self) -> bool:
        return any(job.state != FAILED for job in self.all().values())

    def start(self, key: str, job: Job, work: Callable[[Job], None]) -> None:
        """Pressed twice, it counts once. After a failure it begins anew."""

        with self._lock:
            before = self._now.get(key)
            if before and before.state != FAILED:
                return
            self._now[key] = job
        threading.Thread(target=self._run, args=(key, job, work), name="maker-plugin", daemon=True).start()

    def stop(self, key: str) -> bool:
        """Also takes a failure off the page."""

        with self._lock:
            job = self._now.pop(key, None)
        if job:
            job.stop()
        return job is not None

    def close(self, seconds: float = 6) -> None:
        """Stops all of them, and waits until each has ended what it started and put away what was half done. None begins after that."""

        for key in self.all():
            self.stop(key)
        until = time.monotonic() + seconds
        for _ in range(AT_ONCE):
            self._places.acquire(timeout=max(0, until - time.monotonic()))

    def _run(self, key: str, job: Job, work: Callable[[Job], None]) -> None:
        try:
            while not self._places.acquire(timeout=0.05):
                job.go_on()
            try:
                job.go_on()
                work(job)
            finally:
                self._places.release()
        except Stopped:
            pass
        except MakerError as exc:
            return self._failed(job, str(exc))
        except Exception as exc:  # what went wrong stays on this computer, in the Terminal  # noqa: BLE001
            print(f"[open-maker] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            return self._failed(job, "That didn't work. The Terminal shows why.")
        with self._lock:
            if self._now.get(key) is job:
                del self._now[key]
        return None

    @staticmethod
    def _failed(job: Job, says: str) -> None:
        job.says, job.state = says, FAILED

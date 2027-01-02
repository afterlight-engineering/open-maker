"""One large file, exactly as its checksum says. It goes straight to the disk, and a line that broke off is taken up where it ended."""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError
from ..github import Reaching
from ..jobs import Job

Open = Callable[[str, int], Any]  # an address and where to begin. It gives an answer as of http.client, and raises OSError when nobody answers
AT_ONCE = 1 << 18
SILENT = 30  # seconds without a single byte
TRIES, WAIT = 5, 2.0


def opened(url: str, begins: int) -> http.client.HTTPResponse:
    request = urllib.request.Request(url, headers={"User-Agent": "open-maker", **({"Range": f"bytes={begins}-"} if begins else {})})
    answer = urllib.request.build_opener(_OnlyHttps, Reaching).open(request, timeout=SILENT)
    if begins and answer.status != 206:  # it sends all of it again
        answer.close()
        raise StartsAnew
    return answer


class StartsAnew(OSError):
    pass


class _OnlyHttps(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request | None:
        if not newurl.startswith("https://"):
            raise urllib.error.URLError("It leads to an address without https.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def take(file: dict[str, Any], to: Path, job: Job, get: Open = opened) -> None:
    size, done, digest, failed, farthest = file["size"], 0, hashlib.sha256(), 0, 0
    with open(to, "xb") as out:
        while done < size:
            job.step(done, size)
            try:
                with contextlib.closing(get(file["url"], done)) as answer:
                    while done < size and (piece := _next(answer, size - done)):
                        out.write(piece)
                        digest.update(piece)
                        done += len(piece)
                        job.step(done, size)
            except StartsAnew:
                out.seek(0)
                out.truncate()
                done, digest = 0, hashlib.sha256()
            except urllib.error.HTTPError as exc:
                if exc.code < 500:
                    raise MakerError(502, "not_fetched", f"The download isn't there any more. The server answered with {exc.code}.") from exc
            except (Broken, urllib.error.URLError, TimeoutError, ConnectionError):
                pass
            failed, farthest = (0, done) if done > farthest else (failed + 1, farthest)  # some servers begin anew each time
            if failed >= TRIES:
                raise MakerError(502, "not_fetched", "The download stopped. Check your internet, and try again.")
            if done < size:
                _wait(job)
    job.comparing()
    if digest.hexdigest() != file["sha256"]:
        raise MakerError(502, "not_the_same", "What was downloaded isn't the file that Open Maker knows, so nothing was installed.")


class Broken(Exception):  # noqa: N818 - it is only worth another try
    pass


def _next(answer: Any, most: int) -> bytes:
    """What has come by now. Whatever goes wrong on the line is told apart from what goes wrong on the disk."""

    try:
        return answer.read1(min(AT_ONCE, most))
    except (OSError, http.client.HTTPException) as exc:
        raise Broken from exc


def whole(url: str, most: int, job: Job, get: Open) -> bytes:
    """Something small without a checksum, so at least nothing of it may be missing."""

    came = b""
    with contextlib.closing(get(url, 0)) as answer:
        while len(came) <= most and (piece := _next(answer, most + 1 - len(came))):
            job.go_on()
            came += piece
        if getattr(answer, "length", 0) or not came or len(came) > most:
            raise Broken
    return came


def _wait(job: Job) -> None:
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        job.go_on()
        time.sleep(0.05)

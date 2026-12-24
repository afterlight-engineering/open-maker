"""Files from GitHub, each compared with the one commit that it should come from."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from itertools import chain, zip_longest
from pathlib import PurePosixPath
from typing import Any

from .engine.errors import MakerError

MAX_FILES, MAX_BYTES = 400, 4_000_000
A_LINK = "120000"  # how git marks a file that only points at another one
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}\Z")
_COMMIT = re.compile(r"[0-9a-f]{40}\Z")

Get = Callable[[str], bytes]
Tree = dict[str, dict[str, Any]]


# GitHub's names have several addresses, and on many networks some of them lead nowhere. Python alone would try each one
# for the whole time, before it comes to one that answers.
ONE_ADDRESS = 1.5
_answered: dict[str, Any] = {}  # by name: the address that answered last is asked first


def reach(address: tuple[str, int], timeout: float | None = None, _source: Any = None, **_more: Any) -> socket.socket:
    """Like `socket.create_connection`, but IPv4 and IPv6 take turns, and only the last address may take its time."""

    found = socket.getaddrinfo(*address, type=socket.SOCK_STREAM)
    same = [one for one in found if one[0] == found[0][0]]
    turns = [one for one in chain(*zip_longest(same, [one for one in found if one not in same])) if one]
    turns.sort(key=lambda one: one[4] != _answered.get(address[0]))
    for number, (family, kind, protocol, _name, where) in enumerate(turns, 1):
        one = socket.socket(family, kind, protocol)
        one.settimeout(timeout if number == len(turns) and isinstance(timeout, (int, float)) else ONE_ADDRESS)
        try:
            one.connect(where)
        except OSError:
            one.close()
            if number == len(turns):
                raise
            continue
        one.settimeout(timeout if isinstance(timeout, (int, float)) else None)
        _answered[address[0]] = where
        return one
    raise OSError("There is no address.")


class _Connection(http.client.HTTPSConnection):
    def __init__(self, *given: Any, **more: Any) -> None:
        super().__init__(*given, **more)
        self._create_connection = reach


class _Reaching(urllib.request.HTTPSHandler):
    def https_open(self, request: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_Connection, request, context=ssl.create_default_context())


def fetch(url: str, most: int = MAX_BYTES) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "open-maker", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.build_opener(_Reaching).open(request, timeout=20) as answer:
            content = answer.read(most + 1)
    except urllib.error.HTTPError as exc:
        why = {404: "GitHub does not know it.", 403: "GitHub allows no more requests for now. Try again in an hour."}.get(exc.code, f"GitHub answered with {exc.code}.")
        raise MakerError(502, "not_fetched", f"The plugin could not be fetched. {why}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise MakerError(502, "not_fetched", "The plugin could not be fetched. Are you online?") from exc
    if len(content) > most:
        raise MakerError(422, "too_large", "This plugin is larger than Open Maker takes.")
    return content


def owner_and_name(written: Any) -> str:
    """``owner/name``, also out of a whole address."""

    repo = str(written).strip().removeprefix("https://github.com/").removesuffix(".git").strip("/")
    if not _REPO.match(repo) or ".." in repo:
        raise MakerError(422, "bad_repo", "Write it as owner/name, the way GitHub shows it.")
    return repo


def newest(repo: str, get: Get) -> str:
    return _a_commit(_answer(get(f"https://api.github.com/repos/{repo}/commits/HEAD")).get("sha"))


def tree(repo: str, commit: str, get: Get) -> Tree:
    """Every real file of this commit. A link is none, and neither is a path that leads out."""

    listed = _answer(get(f"https://api.github.com/repos/{repo}/git/trees/{_a_commit(commit)}?recursive=1")).get("tree")
    files = listed if isinstance(listed, list) else []
    return {one["path"]: one for one in files if one.get("type") == "blob" and one.get("mode") != A_LINK and inside(one["path"])}


def take(repo: str, commit: str, files: Tree, paths: list[str], get: Get, step: Callable[[int, int], None], comparing: Callable[[], None]) -> dict[str, bytes]:
    """These files, or nothing at all: a single one that isn't what the commit names stops it."""

    if len(paths) > MAX_FILES or sum(int(files[path].get("size", 0)) for path in paths) > MAX_BYTES:
        raise MakerError(422, "too_large", "This plugin is larger than Open Maker takes.")
    taken = {}
    for number, path in enumerate(paths, 1):
        step(number, len(paths))
        taken[path] = get(f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}")
    if sum(map(len, taken.values())) > MAX_BYTES:
        raise MakerError(422, "too_large", "This plugin is larger than Open Maker takes.")
    comparing()
    for path, content in taken.items():
        if fingerprint(content) != files[path]["sha"]:
            raise MakerError(502, "not_the_same", f"{path} is not the file that this commit names. Nothing was installed.")
    return taken


def fingerprint(content: bytes) -> str:
    """What git calls a file with this content."""

    return hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()


def inside(path: str) -> bool:
    """Written plainly, and it stays where it belongs."""

    return bool(path) and not path.startswith("/") and "\\" not in path and "\0" not in path and PurePosixPath(path).as_posix() == path and ".." not in PurePosixPath(path).parts


def _a_commit(given: Any) -> str:
    if not isinstance(given, str) or not _COMMIT.match(given):
        raise MakerError(502, "not_fetched", "GitHub did not say which commit this is.")
    return given


def _answer(content: bytes) -> dict[str, Any]:
    try:
        says = json.loads(content)
    except ValueError:
        says = None
    if not isinstance(says, dict):
        raise MakerError(502, "not_fetched", "GitHub gave an answer that Open Maker can't read.")
    return says

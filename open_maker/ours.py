"""Our own designs to begin with. They don't come with the program: they lie on our server, and are fetched once.

That happens when somebody opens the page for the first time, and then once a day, for new ones, unless they switch that off.
Everything that was
fetched stays beside the settings, so the designs open without internet too. A design is a program, so nothing
is taken that we haven't signed: the list is signed, and it names each file by its SHA-256. As with every other program,
this one runs in the locked box.

It stays in one file, an ordinary zip. Until 0.1.0 it was 86 small ones, tightly packed and named by their checksums, all within
seconds. That is what a program looks like that encrypts a disk, and RansomWhere stopped Open Maker in its very first start.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import lzma
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .designs import write
from .engine import Drawing
from .engine.errors import MakerError
from .engine.geometry import is_number
from .engine.program import params_for, validate_source
from .engine.stl import read_stl_bytes
from .parts import named
from .settings import Settings
from .system import ssh_keygen
from .words import understood

FROM = "https://afterlight.engineering/open-maker/designs"
SIGNER = "open-maker ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOnI+Ycu+5qiyi0is+69PuuVOXrZBGmRjp3PnmLp4NP0"  # the public half of the key that signs our releases
PURPOSE = "open-maker-designs"  # what the signature is for, so that no other one of ours counts here
A_DAY = 24 * 60 * 60.0
AGAIN = 60.0  # after a try that failed
AT_ONCE = 6
PATIENCE = (3, 6, 15)  # seconds of silence, for one try after the other
ONE_FILE, ALL_FILES = 45.0, 180.0  # seconds. They are 3.5 MB in all, and what came in time stays for the next try
MAX_LIST, MAX_FILE, MAX_SHAPE, MOST = 200_000, 4_000_000, 60_000_000, 200
PICTURES = ("day", "night", "shade")
KINDS = {**dict.fromkeys(PICTURES, "webp"), "program": "py", "shape": "stl.xz"}
SORTS = ("product line",)  # what a design of ours may say it is, besides a design: every option of a product line was printed and sold
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,40}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def fetch(url: str, most: int) -> bytes:
    if not url.startswith(("https://", "http://127.0.0.1:")):
        raise MakerError(502, "not_fetched", "Our designs come only over a safe connection.")
    request = urllib.request.Request(url, headers={"User-Agent": "open-maker"})  # noqa: S310 - checked in the line above
    until = time.monotonic() + ONE_FILE
    for patience in PATIENCE:
        content = b""
        try:
            with urllib.request.urlopen(request, timeout=patience) as answer:  # noqa: S310
                while len(content) <= most and (more := answer.read1(65536)):
                    content += more
                    if time.monotonic() > until:  # a server that sends a little now and then is never silent
                        raise MakerError(502, "not_fetched", "Our designs came too slowly.")
            break
        except urllib.error.HTTPError as exc:
            raise MakerError(502, "not_fetched", f"Our server answered with {exc.code}.") from exc
        except (urllib.error.URLError, OSError) as exc:  # one connection in many hangs, and the next one works at once
            why = exc
    else:
        raise MakerError(502, "not_fetched", "Our designs could not be fetched. Are you online?") from why
    if len(content) > most:
        raise MakerError(502, "not_fetched", "This file of our server is larger than it may be.")
    return content


class OurDesigns:
    def __init__(self, settings: Settings, get: Callable[[str, int], bytes] = fetch, signer: str = SIGNER) -> None:
        self.settings, self._get, self.signer = settings, get, signer
        self.where = os.environ.get("OPEN_MAKER_DESIGNS") or FROM
        self.file = settings.folder / "our-designs.zip"
        self.busy = False
        self._failed_at = 0.0
        self._lock, self._saving = threading.Lock(), threading.Lock()
        self._files, self._new = self._load()
        self._list = self._kept()
        self._move()

    # What there is

    def all(self) -> list[dict[str, Any]]:
        """Those with all their pictures, in our order."""

        return [
            {"name": one["name"], "title": one["title"], "colour": one["colour"], "pictures": {kind: f"/api/ours/{one['name']}/{kind}?{one['files'][kind][:12]}" for kind in PICTURES}, **({"kind": one["kind"]} if one.get("kind") else {})}
            for one in self._list
        ]

    def state(self) -> str:
        return "here" if self._list else "coming" if self.busy else "missing"

    def picture(self, name: str, kind: str) -> bytes:
        one = self._one(name)
        if kind not in PICTURES:
            raise MakerError(404, "unknown_picture", "There is no such picture.")
        return self._files[self._name(one, kind)]

    def drawn(self, name: str) -> tuple[str, Drawing]:
        """Its title, and the design as it was drawn by us. When it isn't here yet, it is fetched now."""

        one = self._one(name)
        for kind in ("program", "shape"):
            self._fetch(one, kind)
        self._save()
        try:
            stl = lzma.LZMADecompressor().decompress(self._files[self._name(one, "shape")], MAX_SHAPE)
            code = self._files[self._name(one, "program")].decode("utf-8")
            schema = validate_source(code)
            triangles = read_stl_bytes(stl)[1]
            parts = named.of(one["parts"], triangles)
            if one["parts"] and not parts:
                raise ValueError("The parts on the list are not those of the shape.")
            return one["title"], Drawing(code, schema, params_for(schema, None), triangles, stl, (), parts)
        except (OSError, ValueError, lzma.LZMAError) as exc:
            raise MakerError(502, "bad_design", "This design did not arrive whole. Try it again.") from exc

    def moves(self, program: str) -> dict[str, list[float]]:
        """How each size moves this design, when it is still ours as it was. For any other one the page looks for itself."""

        sign = hashlib.sha256(program.encode("utf-8")).hexdigest()
        return next((one["moves"] for one in self._list if one["files"]["program"] == sign), {})

    def _one(self, name: Any) -> dict[str, Any]:
        found = next((one for one in self._list if one["name"] == name), None)
        if found is None:
            raise MakerError(404, "unknown_example", "There is no such design of ours.")
        return found

    @staticmethod
    def _name(one: dict[str, Any], kind: str) -> str:
        return f"{one['files'][kind]}.{KINDS[kind]}"

    # Keeping

    def _load(self) -> tuple[dict[str, bytes], bool]:
        """What there is, and whether it still has to be written into the one file."""

        with contextlib.suppress(OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error), zipfile.ZipFile(self.file) as kept:
            return {name: kept.read(name) for name in kept.namelist()}, False
        with contextlib.suppress(OSError):
            return {file.name: file.read_bytes() for file in self._before()}, True
        return {}, False

    def _before(self) -> list[Path]:
        """The files of 0.1.0, which had a folder for them."""

        folder = self.file.with_suffix("")
        return [] if folder.is_symlink() else [file for file in folder.iterdir() if file.name == "list.json" or _SHA.match(file.name.split(".")[0])]

    def _move(self) -> None:
        """From that folder into the one file, without fetching anything again. The folder goes with the next start, when the file
        was read in its place. So whoever goes back to 0.1.0 after a first look still has them."""

        with contextlib.suppress(OSError, MakerError):
            if self._new:
                self._save()
            elif self._list and self.file.with_suffix("").is_dir():
                for file in self._before():
                    file.unlink()
                self.file.with_suffix("").rmdir()  # and it stays when somebody put something else there

    def _save(self) -> None:
        with self._saving:
            if not self._new:
                return
            self._new = False
            held = io.BytesIO()
            with zipfile.ZipFile(held, "w") as kept:  # not packed once more: that would win nothing
                for name, content in sorted(self._files.copy().items()):
                    kept.writestr(name, content)
            try:
                write(self.file, held.getvalue())
            except MakerError:
                self._new = True  # a full disk: the next time then
                raise

    # Fetching

    @property
    def on(self) -> bool:
        """It may look for new ones each day. The first time it always does, or there would be nothing on the start page."""

        return self.settings.get("look_for_designs", True) is not False

    def switch(self, on: Any) -> None:
        self.settings.set(look_for_designs=on is True)

    def soon(self) -> None:
        """Somebody opened the page."""

        if self._list and not self.on:
            return
        due = time.time() - float(self.settings.get("designs_looked_at", 0)) > A_DAY if self._list else time.time() - self._failed_at > AGAIN
        if due and not self.busy:
            self.busy = True
            threading.Thread(target=self.look, name="maker-designs", daemon=True).start()

    def look(self) -> None:
        with self._lock:
            self.busy = True
            try:
                text, signature = self._get(f"{self.where}/list.json", MAX_LIST), self._get(f"{self.where}/list.json.sig", MAX_LIST)
                if not self._signed(text, signature):
                    raise MakerError(502, "not_signed", "The list of our designs is not signed by us.")
                found = read_list(text)
                try:
                    self._fetch_all(found, PICTURES)
                    self._put("list.json", text)
                    self._list = found
                finally:
                    self._save()  # also when something is missing: then the next try needs only that
                self.settings.set(designs_looked_at=time.time())
                try:
                    self._fetch_all(found, ("program", "shape"))  # what is needed to open them, so that they are here without internet too
                    self._tidy()
                finally:
                    self._save()
            except (MakerError, OSError, ValueError, subprocess.SubprocessError):
                self._failed_at = time.time()  # no internet, no list or no signature: what was here stays
            finally:
                self.busy = False

    def _fetch_all(self, found: list[dict[str, Any]], kinds: tuple[str, ...]) -> None:
        """Several at once. Not with Python's own pool: that one is waited for when Open Maker ends, and a connection may hang."""

        left, wrong, until = [(one, kind) for one in found for kind in kinds], [], time.monotonic() + ALL_FILES

        def work() -> None:
            while left and not wrong:
                if time.monotonic() > until:
                    wrong.append(MakerError(502, "not_fetched", "Our designs came too slowly."))
                    return
                try:
                    self._fetch(*left.pop(0))
                except IndexError:
                    return  # another one took the last
                except (MakerError, OSError) as exc:
                    wrong.append(exc)

        at_work = [threading.Thread(target=work, name="maker-designs", daemon=True) for _ in range(AT_ONCE)]
        for thread in at_work:
            thread.start()
        for thread in at_work:
            thread.join()
        if wrong:
            raise wrong[0]

    def _fetch(self, one: dict[str, Any], kind: str) -> None:
        name, wanted = self._name(one, kind), one["files"][kind]
        if name in self._files:
            return
        content = self._get(f"{self.where}/{name}", MAX_FILE)
        if hashlib.sha256(content).hexdigest() != wanted:
            raise MakerError(502, "not_fetched", "This design did not arrive whole. Try it again.")
        self._put(name, content)

    def _put(self, name: str, content: bytes) -> None:
        if self._files.get(name) != content:
            self._files[name], self._new = content, True

    def _signed(self, text: bytes, signature: bytes) -> bool:
        with tempfile.TemporaryDirectory(prefix="open-maker-") as held:
            signers, signed = Path(held) / "signers", Path(held) / "list.json.sig"
            signers.write_text(self.signer + "\n", encoding="utf-8")
            signed.write_bytes(signature)
            command = [ssh_keygen(), "-Y", "verify", "-f", str(signers), "-I", "open-maker", "-n", PURPOSE, "-s", str(signed)]
            return subprocess.run(command, input=text, capture_output=True, timeout=20, check=False).returncode == 0

    def _kept(self) -> list[dict[str, Any]]:
        try:
            found = read_list(self._files["list.json"])
        except (KeyError, ValueError):
            return []
        return [one for one in found if all(self._name(one, kind) in self._files for kind in PICTURES)]

    def _tidy(self) -> None:
        """Files of designs that are no longer on our list."""

        used = {self._name(one, kind) for one in self._list for kind in KINDS} | {"list.json"}
        for name in self._files.keys() - used:
            del self._files[name]
            self._new = True


def _moves(given: Any) -> dict[str, list[float]]:
    """Not needed for anything, so what makes no sense is left out."""

    each = given.items() if isinstance(given, dict) else ()
    return {str(name): [float(one) for one in by] for name, by in each if isinstance(by, list) and len(by) == 3 and all(is_number(one) for one in by)}


def kind_of(program: str) -> str:
    """“product line” when the program says ``PRODUCT_LINE = True``, else nothing. Read from its words, as PARAMS is."""

    try:
        tree = ast.parse(program)
    except SyntaxError:
        return ""
    said = next((one.value for one in tree.body if isinstance(one, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "PRODUCT_LINE" for target in one.targets)), None)
    return "product line" if isinstance(said, ast.Constant) and said.value is True else ""


def read_list(text: bytes) -> list[dict[str, Any]]:
    given = understood(text)
    if not isinstance(given, dict) or given.get("format") != 1 or not isinstance(given.get("designs"), list):
        raise ValueError("This is not a list of designs.")
    found, several = [], given.get("in_parts", [])
    for one in [*given["designs"], *(several if isinstance(several, list) else [])][:MOST]:
        one = one if isinstance(one, dict) else {}
        files = one["files"] if isinstance(one.get("files"), dict) else {}
        if not _NAME.match(str(one.get("name", ""))) or not all(_SHA.match(str(files.get(kind, ""))) for kind in KINDS):
            raise ValueError("A design on this list is not whole.")
        found.append({"name": one["name"], "title": str(one.get("title", ""))[:80] or one["name"], "colour": str(one.get("colour", ""))[:40], "files": {kind: files[kind] for kind in KINDS}, "parts": named.again(one.get("parts", [])), "moves": _moves(one.get("moves")), "kind": one["kind"] if one.get("kind") in SORTS else ""})
        if one.get("parts") and not found[-1]["parts"]:
            raise ValueError("The parts of a design on this list make no sense.")
        if type(one.get("place")) is int:
            found.insert(max(one["place"], 0), found.pop())
    return found

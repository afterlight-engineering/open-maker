"""Our product lines, which come with Open Maker itself.

A product line is a design of ours whose every option was printed, fitted and sold. Unlike our other designs, which lie on our
server and come in a signed list, a product line lies here, in `lines/<name>/`: its program, its three pictures, and `line.json`
with its title and, if it should open in one colour rather than in those its program gives its parts, that colour. It is read
like any other code of Open Maker, in a pull request, and so it needs no signature, opens without internet, and stands among our
designs on the start page from the first start.

Its program is read when somebody opens it, and drawn there, in the locked box, as every other program is. Nothing here knows
what is in it, so a newer program is only a newer `program.py`.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .engine.errors import MakerError
from .ours import PICTURES, kind_of

HERE = Path(__file__).parent / "lines"
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,40}\Z")
MOST = 4_000_000  # bytes of one file, as for our designs


class ProductLines:
    def __init__(self, folder: Path = HERE) -> None:
        self.folder = folder
        self._found = self._read()

    def all(self) -> list[dict[str, Any]]:
        """Each with its pictures, in the order of their titles."""

        return [
            {"name": one["name"], "title": one["title"], "colour": one["colour"], "kind": "product line",
             "pictures": {kind: f"/api/lines/{one['name']}/{kind}?{one['files'][kind][:12]}" for kind in PICTURES}}
            for one in self._found
        ]

    def names(self) -> set[str]:
        return {one["name"] for one in self._found}

    def picture(self, name: str, kind: str) -> bytes:
        if kind not in PICTURES:
            raise MakerError(404, "unknown_picture", "There is no such picture.")
        return (self._place(self._one(name)) / f"{kind}.webp").read_bytes()

    def program(self, name: Any) -> tuple[str, str, str]:
        """Its title, its program and the colour it opens in, or "" for the colours its program gives."""

        one = self._one(name)
        return one["title"], (self._place(one) / "program.py").read_text(encoding="utf-8"), one["colour"]

    def _one(self, name: Any) -> dict[str, Any]:
        found = next((one for one in self._found if one["name"] == name), None)
        if found is None:
            raise MakerError(404, "unknown_line", "There is no such product line.")
        return found

    def _place(self, one: dict[str, Any]) -> Path:
        return self.folder / one["name"]

    def _read(self) -> list[dict[str, Any]]:
        found = []
        places = sorted(self.folder.iterdir()) if self.folder.is_dir() else []
        for place in places:
            files = {kind: place / f"{kind}.webp" for kind in PICTURES} | {"program": place / "program.py", "about": place / "line.json"}
            if not _NAME.match(place.name) or place.is_symlink() or not all(file.is_file() and file.stat().st_size <= MOST for file in files.values()):
                continue
            try:
                about = json.loads(files["about"].read_text(encoding="utf-8"))
            except ValueError:
                continue
            about = about if isinstance(about, dict) else {}
            if kind_of(files["program"].read_text(encoding="utf-8")) != "product line":
                continue  # a product line says so itself, with PRODUCT_LINE = True
            found.append({
                "name": place.name, "title": str(about.get("title") or place.name)[:80], "colour": str(about.get("colour") or "")[:40],
                "files": {kind: hashlib.sha256(files[kind].read_bytes()).hexdigest() for kind in PICTURES},
            })
        return sorted(found, key=lambda one: one["title"])

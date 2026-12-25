"""The licence: a text of others, byte for byte, what we allow on top of it, and that every place names the same one."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from pathlib import Path

from open_maker import SOURCE, __version__

ROOT = Path(__file__).resolve().parents[1]


def test_the_licence_is_the_agpl_byte_for_byte() -> None:
    """As it lies on ftp.gnu.org. Nobody may change that text, so what we allow on top stands in a file of its own."""

    for one in (ROOT / "LICENSE", ROOT / "npm" / "LICENSE"):
        text = one.read_bytes().replace(b"\r\n", b"\n")  # git may write it so on Windows
        assert hashlib.sha256(text).hexdigest() == "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0", one


def test_github_finds_one_licence_and_not_two() -> None:
    """A second file with such a name, and it says "Other"."""

    assert [path.name for path in ROOT.iterdir() if re.search(r"licen[sc]e|copying|copyright|patents", path.name, re.IGNORECASE)] == ["LICENSE"]


def test_every_package_names_the_same_licence() -> None:
    assert tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["license"] == "AGPL-3.0-only"
    for one in ("npm/package.json", "web/package.json", "desktop/package.json"):
        assert json.loads((ROOT / one).read_text(encoding="utf-8"))["license"] == "AGPL-3.0-only", one


def test_what_we_allow_on_top_goes_along_wherever_the_licence_goes() -> None:
    allowed = (ROOT / "PERMISSIONS.md").read_text(encoding="utf-8")
    assert "What you design is yours" in allowed and "Additional permission under GNU AGPL version 3 section 7" in allowed
    assert '"PERMISSIONS.md"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8") and "(PERMISSIONS.md)" in (ROOT / "README.md").read_text(encoding="utf-8")
    for one in ("bring.mjs", "bring-windows.mjs"):
        assert '["LICENSE", "PERMISSIONS.md", "THIRD_PARTY.md"' in (ROOT / "desktop" / "scripts" / one).read_text(encoding="utf-8"), one


def test_the_source_is_the_one_of_this_very_version() -> None:
    assert SOURCE.startswith("https://") and SOURCE.endswith(f"/v{__version__}")

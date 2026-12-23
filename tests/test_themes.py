"""What `open_maker/themes.py` lets in. The page keeps to the same rules: `web/src/themes/theme.test.ts`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from open_maker.engine.errors import MakerError
from open_maker.themes import MAX_THEME_BYTES, read_theme

READY = Path(__file__).parents[1] / "web" / "src" / "themes" / "ready"
SIX = {"ground": "#E4EBDA", "paper": "#f9fcf3", "text": "#1e2a22", "accent": "#2a6a45", "light": "#f5b82e", "grid": "#bccbad"}
THEME: dict[str, Any] = {"name": " Dune ", "by": "Somebody", "light": SIX, "dark": SIX}


def as_file(**other: Any) -> bytes:
    return json.dumps({**THEME, **other}).encode()


def test_a_theme_is_read() -> None:
    theme = read_theme(as_file())
    assert (theme["name"], theme["by"]) == ("Dune", "Somebody")
    assert list(theme) == ["name", "by", "light", "dark"]
    assert theme["light"]["ground"] == "#e4ebda" and theme["dark"] == theme["light"]
    assert read_theme(b"\xef\xbb\xbf" + as_file(by="")) == {**theme, "by": ""}  # some editors on Windows begin a file like this


def test_the_ready_made_ones_are_such_files() -> None:
    files = sorted(READY.glob("*.json"))
    assert len(files) == 8
    for file in files:
        theme = read_theme(file.read_bytes())
        assert theme["name"].lower() == file.stem and theme["by"] == "Afterlight Engineering"


@pytest.mark.parametrize(
    ("content", "why"),
    [
        (as_file() + b" " * MAX_THEME_BYTES, "larger than 4 kB"),
        (b"[" * MAX_THEME_BYTES, "not readable"),
        (b"\xff\xfe{}", "not readable"),
        (b"", "not readable"),
        (b"[]", "has to hold"),
        (b'{"name": "One", "name": "Two"}', "not readable"),
        (json.dumps({"name": "Dune", "light": SIX, "dark": SIX}).encode(), "no “by”"),
        (as_file(css="body{}"), "may hold only"),
        (as_file(name=""), "up to 40"),
        (as_file(name="x" * 41), "up to 40"),
        (as_file(name=7), "up to 40"),
        (as_file(name="<b>Dune</b>"), "plain words"),
        (as_file(name="&lt;b&gt;"), "plain words"),
        (as_file(by="Some\nbody"), "plain words"),
        (as_file(by="\u202egnireenignE"), "plain words"),
        (as_file(light=None), "has to hold"),
        (as_file(light={name: SIX[name] for name in ("ground", "paper", "text", "accent", "light")}), "no “grid”"),
        (as_file(dark={**SIX, "shadow": "#000000"}), "may hold only"),
        (as_file(dark={**SIX, "ground": "red"}), "not a colour"),
        (as_file(dark={**SIX, "ground": "#fff"}), "not a colour"),
        (as_file(dark={**SIX, "ground": "#ffffff\n"}), "not a colour"),
        (as_file(dark={**SIX, "ground": "url(https://example.com)"}), "not a colour"),
        (as_file(dark={**SIX, "ground": ["#ffffff"]}), "not a colour"),
    ],
)
def test_anything_else_is_refused(content: bytes, why: str) -> None:
    with pytest.raises(MakerError, match=why) as caught:
        read_theme(content)
    assert caught.value.code == "bad_theme"


def test_black_and_white_is_a_name() -> None:
    assert read_theme(as_file(name="Black & White"))["name"] == "Black & White"

"""Photos and PDFs on Windows and on Linux, where other libraries read them than on a Mac (test_brought.py), in the same locked box."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

if sys.platform == "darwin":
    pytest.skip("on a Mac programs of macOS read them", allow_module_level=True)

from conftest import draws
from PIL import Image
from test_brought import pdf

from open_maker.engine import reading
from open_maker.engine.errors import MakerError


def halves(width: int, height: int, left: object, right: object, mode: str = "RGB") -> Image.Image:
    made = Image.new(mode, (width, height), left)
    made.paste(right, (width // 2, 0, width, height))
    return made


def seen(content: bytes) -> tuple[Image.Image, tuple[int, ...], tuple[int, ...]]:
    """The picture, and its colours at the left and at the right."""

    picture = Image.open(io.BytesIO(content)).convert("RGB")
    return picture, *(picture.getpixel((picture.width * at // 4, picture.height // 2)) for at in (1, 3))


def near(one: tuple[int, ...], other: tuple[int, ...]) -> bool:
    return all(abs(a - b) < 30 for a, b in zip(one, other, strict=True))


RED, BLUE = (200, 30, 30), (30, 30, 200)


@draws
@pytest.mark.parametrize(("kind", "media_type"), [("png", "image/png"), ("jpg", "image/jpeg"), ("webp", "image/jpeg")])
def test_a_photo_becomes_a_new_one_without_what_the_camera_wrote(tmp_path: Path, kind: str, media_type: str) -> None:
    file = tmp_path / f"a.{kind}"
    camera = Image.Exif()
    camera[0x010F] = "Home Camera"
    halves(120, 80, RED, BLUE).save(file, exif=camera)
    assert b"Home Camera" in file.read_bytes()
    said, content = reading.photo(file, kind)
    picture, left, right = seen(content)
    assert said == media_type and picture.size == (120, 80) and near(left, RED) and near(right, BLUE) and b"Home Camera" not in content


@draws
def test_a_large_photo_gets_small_and_one_that_was_turned_stands_upright(tmp_path: Path) -> None:
    turned = Image.Exif()
    turned[0x0112] = 6  # the camera was held upright: what is at the left in the file belongs to the top
    noise = Image.effect_noise((6000, 4000), 90).convert("RGB")
    noise.paste(RED, (0, 0, 3000, 4000))
    noise.save(tmp_path / "a.jpg", quality=97, exif=turned)
    assert (tmp_path / "a.jpg").stat().st_size > reading.PICTURE_BYTES
    media_type, content = reading.photo(tmp_path / "a.jpg", "jpg")
    picture = Image.open(io.BytesIO(content)).convert("RGB")
    assert media_type == "image/jpeg" and len(content) <= reading.PICTURE_BYTES and picture.size == (1365, reading.PICTURE_SIDE)
    assert near(picture.getpixel((700, 300)), RED) and not near(picture.getpixel((700, 1700)), RED)


@draws
def test_what_is_clear_stays_clear_and_is_white_in_a_photo(tmp_path: Path) -> None:
    halves(120, 80, (*RED, 255), (0, 0, 0, 0), "RGBA").save(tmp_path / "a.png")
    media_type, content = reading.photo(tmp_path / "a.png", "png")
    assert media_type == "image/png" and Image.open(io.BytesIO(content)).convert("RGBA").getpixel((90, 40))[3] == 0
    halves(120, 80, (*RED, 255), (0, 0, 0, 0), "RGBA").save(tmp_path / "b.webp", lossless=True)
    assert near(seen(reading.photo(tmp_path / "b.webp", "webp")[1])[2], (255, 255, 255))


@draws
def test_what_is_damaged_or_locked_says_so(tmp_path: Path) -> None:
    whole = io.BytesIO()
    halves(600, 400, RED, BLUE).save(whole, "JPEG")
    for name, content in {"a.jpg": b"\xff\xd8 nonsense", "c.png": whole.getvalue()}.items():
        (tmp_path / name).write_bytes(content)
        with pytest.raises(MakerError, match="picture could not be read"):  # the last one is another kind than it says
            reading.photo(tmp_path / name, name[2:])
    (tmp_path / "b.heic").write_bytes(b"\0\0\0\x18ftypheic")
    with pytest.raises(MakerError, match="Save it as a JPEG"):
        reading.photo(tmp_path / "b.heic", "heic")
    nobody_knows = b"<" + b"5a" * 32 + b">"
    (tmp_path / "locked.pdf").write_bytes(pdf("Secret").replace(b"/Root 1 0 R", b"/Root 1 0 R /ID [<00> <00>] /Encrypt << /Filter /Standard /V 1 /R 2 /P -44 /O " + nobody_knows + b" /U " + nobody_knows + b" >>"))
    with pytest.raises(MakerError, match="locked with a password"):
        reading.page(tmp_path / "locked.pdf", 1)
    halves(600, 400, RED, BLUE).save(tmp_path / "scan.pdf")
    page = reading.page(tmp_path / "scan.pdf", 1)
    assert page.words.strip() == "" and page.of == 1 and near(seen(page.picture)[1], RED)
    beyond = reading.page(tmp_path / "scan.pdf", 2)
    assert (beyond.of, beyond.picture, beyond.words) == (1, None, "")

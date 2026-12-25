"""Makes a small new picture of a photo inside its box, on Windows. On a Mac ``sips`` does that, which belongs to macOS.

    python photo.py <file> <kind> <side> <folder> [bmp]

It leaves ``made.jpeg`` in the folder, and ``made.png`` as well when it was a PNG. With ``bmp`` it leaves only ``made.bmp``, a plain
list of pixels that Open Maker reads without any library (for a lithophane). Nothing goes along but what one sees: neither
place nor time nor camera. A photo that the camera only marked as turned is turned.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageOps

FORMATS = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}


def main(file: str, kind: str, side: str, folder: str, as_bmp: str = "") -> None:
    most = int(side)
    with Image.open(file, formats=[FORMATS[kind]]) as opened:
        opened.draft("RGB", (2 * most, 2 * most))  # a JPEG can be unpacked smaller, which saves most of the time
        picture = ImageOps.exif_transpose(opened)
        clear = "A" in picture.getbands() or "transparency" in picture.info
        picture = picture.convert("RGBA" if clear else "RGB")
    picture.thumbnail((most, most), Image.Resampling.LANCZOS)
    if as_bmp == "bmp":
        if clear:
            picture = Image.alpha_composite(Image.new("RGBA", picture.size, "white"), picture)
        picture.convert("RGB").save(Path(folder) / "made.bmp")
        return
    if kind == "png":  # a drawing keeps its sharp lines, a photo would only grow
        picture.save(Path(folder) / "made.png")
    if clear:
        white = Image.new("RGBA", picture.size, "white")
        picture = Image.alpha_composite(white, picture).convert("RGB")
    picture.save(Path(folder) / "made.jpeg", quality=85)


if __name__ == "__main__":
    main(*sys.argv[1:6])

"""My lithophanes: the photos that somebody made lithophanes of, kept beside the settings, so that any design can take them.

    <settings>/lithophanes/<id>/photo.jpg      the photo, as Open Maker keeps what is brought: smaller, without place, time and camera
    <settings>/lithophanes/<id>/grey.npy       how bright it is, read once in the locked box (``reading.whole_grey``)
    <settings>/lithophanes/<id>/about.json     its name, when it was made, the panel it was made for, and how it is framed
    <settings>/lithophanes/<id>/lit.png        what it looks like on that panel with the light on

A photo is only ever read in the box. Everything after that, the framing too, is done here on its grey numbers. Each one keeps
the panel it was made for (``geometry``, the sizes of lithophane-geometry.v1), so that a design only offers those that fit its
``relief``, and says of the others that they were made for another lamp.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from . import relief
from .designs import as_json, is_link, write
from .engine import reading
from .engine.errors import MakerError
from .engine.picture import _png as png

if TYPE_CHECKING:
    from .brought import Brought

MOST = 500  # in the library
LONGEST_NAME = 60
NEAR_MM = 0.5  # and degrees: a panel this close to the one it was made for fits as well
GLOWS = 1.6  # per mm: how much light white PLA lets through, as the maker of our lamps shows it
LIGHT = (1.0, 0.86, 0.66)  # the warm white of a lamp
KEPT = 4  # photos held in memory, read from their folder
_ID = re.compile(r"[0-9a-f]{12}\Z")


def geometry_of(shape: relief.Lithophane) -> dict[str, Any]:
    """The panel, as lithophane-geometry.v1 says it, without where it stands."""

    sizes = {"inner_radius": shape.inner_radius, "arc_degrees": shape.arc} if shape.style == "curved" else {"width": shape.width}
    return {"schema": "lithophane-geometry.v1", "units": "mm", "style": shape.style, **sizes, "height": shape.height, "thickness": shape.thick, "min_thickness": shape.thin}


def fits(geometry: dict[str, Any], shape: relief.Lithophane) -> bool:
    """Whether a lithophane made for ``geometry`` fits this panel: the same kind, and sizes within half a millimetre."""

    wanted = geometry_of(shape)
    if geometry.get("style") != wanted["style"]:
        return False
    sizes = [name for name in wanted if name not in ("schema", "units", "style", "min_thickness")]
    return all(isinstance(geometry.get(name), int | float) and abs(geometry[name] - wanted[name]) <= NEAR_MM for name in sizes)


def _shape_of(geometry: dict[str, Any]) -> relief.Lithophane:
    sizes = {"inner_radius": geometry.get("inner_radius"), "arc": geometry.get("arc_degrees")} if geometry.get("style") == "curved" else {"width": geometry.get("width")}
    return relief.lithophane({"style": geometry.get("style"), **sizes, "height": geometry.get("height"), "thick": geometry.get("thickness"), "thin": geometry.get("min_thickness", 0.8)})


def framed(pixels: np.ndarray, columns: int, rows: int, aspect: float) -> np.ndarray:
    """The photo in the panel's window, ``rows`` by ``columns``: its middle, as wide as the window."""

    height, width = pixels.shape
    frame_width = min(width, height * aspect)
    across = (width - frame_width) / 2 + np.linspace(0, frame_width, columns) - 0.5
    down = (height - frame_width / aspect) / 2 + np.linspace(0, frame_width / aspect, rows) - 0.5
    return _sampled(pixels, across, down)


def _sampled(pixels: np.ndarray, across: np.ndarray, down: np.ndarray) -> np.ndarray:
    """Between the pixels, in a straight line both ways. Pixel centres lie at half a pixel; outside, the outermost one counts."""

    height, width = pixels.shape
    x, y = np.clip(across, 0, width - 1), np.clip(down, 0, height - 1)
    left, top = np.minimum(x.astype(int), max(width - 2, 0)), np.minimum(y.astype(int), max(height - 2, 0))
    right, bottom = np.minimum(left + 1, width - 1), np.minimum(top + 1, height - 1)
    dx, dy = (x - left)[None, :], (y - top)[:, None]
    upper = pixels[top][:, left] * (1 - dx) + pixels[top][:, right] * dx
    lower = pixels[bottom][:, left] * (1 - dx) + pixels[bottom][:, right] * dx
    return np.clip(upper * (1 - dy) + lower * dy, 0, 1)


def lit(grey: np.ndarray, shape: relief.Lithophane) -> np.ndarray:
    """What the panel looks like with the light behind it, from 0 to 1: thin is bright. Light fades in the plastic as it goes
    through, and the thinnest place is the brightest there is. Encoded for a screen, as the maker of our lamps does."""

    thickness = shape.thick - np.clip(grey, 0, 1) * (shape.thick - shape.thin)
    return np.exp(-GLOWS * (thickness - shape.thin)) ** (1 / 2.2)


def lit_png(grey: np.ndarray, shape: relief.Lithophane) -> bytes:
    return png(lit(grey, shape)[..., None] * np.array(LIGHT))


class Lithophanes:
    def __init__(self, folder: Path, brought: Brought) -> None:
        self.folder = folder
        self._brought = brought
        self._held: dict[str, tuple[float, np.ndarray]] = {}
        self._lock = threading.Lock()

    def cards(self, shape: relief.Lithophane | None = None) -> list[dict[str, Any]]:
        """All of them, the newest first. With a panel, each says whether it fits it."""

        found = [card for place in self._places() if (card := self._card(place, shape))]
        return sorted(found, key=lambda card: card["made_at"], reverse=True)

    def add(self, file: str, shape: relief.Lithophane) -> dict[str, Any]:
        """A photo that was brought, as a lithophane for this panel."""

        if len(self._places()) >= MOST:
            raise MakerError(409, "too_many", f"My lithophanes hold {MOST} photos. Take one away first.")
        taken = self._brought.take_picture(file)
        if taken is None:
            raise MakerError(422, "no_photo", "Add a photo: a JPEG, PNG, HEIC or WebP picture.")
        content, kind, name = taken
        id_ = secrets.token_hex(6)
        place = self.folder / id_
        try:
            write(place / f"photo.{kind}", content)
            try:
                pixels = reading.whole_grey(place / f"photo.{kind}", kind)
            except reading.Unreadable as exc:
                raise MakerError(422, "unreadable", str(exc)) from exc
            kept = io.BytesIO()
            np.save(kept, pixels.astype(np.float32), allow_pickle=False)
            write(place / "grey.npy", kept.getvalue())
            about = {"name": " ".join(Path(name).stem.split())[:LONGEST_NAME] or "Photo", "made_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "geometry": geometry_of(shape), "framing": {}}
            write(place / "lit.png", lit_png(framed(pixels, *shape.window()), shape))
            write(place / "about.json", as_json(about))  # last: a folder without it is no lithophane
        except BaseException:
            shutil.rmtree(place, ignore_errors=True)
            raise
        return {"id": id_, **about, "fits": True, "says": ""}

    def remove(self, id_: str) -> None:
        place = self._place(id_)
        with self._lock:
            self._held.pop(id_, None)
        shutil.rmtree(place, ignore_errors=True)

    def picture(self, id_: str) -> bytes:
        """What it looks like lit, on the panel it was made for."""

        try:
            return (self._place(id_) / "lit.png").read_bytes()
        except OSError as exc:
            raise MakerError(404, "no_lithophane", "This lithophane is not here.") from exc

    def grey(self, id_: str, shape: relief.Lithophane) -> np.ndarray | None:
        """How bright it is in the window of this panel, for the engine (``Native.photos``). None when it is gone."""

        if not _ID.match(id_ or ""):
            return None
        place = self.folder / id_
        about = _about(place)
        if about is None:
            return None
        if not fits(about["geometry"], shape):
            raise MakerError(422, "another_lamp", "This lithophane was made for another lamp. Choose one made for this one, or add the photo again here.")
        pixels = self._pixels(place)
        return None if pixels is None else framed(pixels, *shape.window())

    def _pixels(self, place: Path) -> np.ndarray | None:
        try:
            changed = (place / "grey.npy").stat().st_mtime
        except OSError:
            return None
        with self._lock:
            if (held := self._held.get(place.name)) and held[0] == changed:
                return held[1]
        try:
            pixels = np.load(place / "grey.npy", allow_pickle=False)
        except (OSError, ValueError):
            return None
        if pixels.ndim != 2 or min(pixels.shape) < 2 or max(pixels.shape) > 4 * reading.GREY_MOST or pixels.dtype.kind != "f" or not np.isfinite(pixels).all():
            return None
        pixels = np.clip(pixels.astype(np.float64), 0, 1)
        with self._lock:
            self._held = {**dict(list(self._held.items())[1 - KEPT :]), place.name: (changed, pixels)}
        return pixels

    def _card(self, place: Path, shape: relief.Lithophane | None) -> dict[str, Any] | None:
        about = _about(place)
        if about is None:
            return None
        fit = shape is None or fits(about["geometry"], shape)
        return {"id": place.name, "name": about["name"], "made_at": about["made_at"], "geometry": about["geometry"], "framing": about["framing"], "fits": fit, "says": "" if fit else "Made for another lamp"}

    def _places(self) -> list[Path]:
        with contextlib.suppress(OSError):
            return [one for one in self.folder.iterdir() if _ID.match(one.name) and one.is_dir() and not is_link(one)]
        return []

    def _place(self, id_: Any) -> Path:
        if not isinstance(id_, str) or not _ID.match(id_) or _about(self.folder / id_) is None:
            raise MakerError(404, "no_lithophane", "This lithophane is not here.")
        return self.folder / id_


def _about(place: Path) -> dict[str, Any] | None:
    """What its folder says, if all of it is there and makes sense. The folder may have been copied from somewhere else."""

    try:
        if is_link(place) or any(is_link(place / name) for name in ("about.json", "grey.npy", "lit.png")):
            return None
        about = json.loads((place / "about.json").read_text(encoding="utf-8"))
        geometry = about["geometry"]
        _shape_of(geometry)
    except (OSError, ValueError, KeyError, TypeError, MakerError):
        return None
    name, made_at, framing = about.get("name"), about.get("made_at"), about.get("framing", {})
    if not isinstance(name, str) or not isinstance(made_at, str) or not isinstance(framing, dict):
        return None
    numbers = {key: value for key, value in geometry.items() if key not in ("schema", "units", "style")}
    if not all(isinstance(value, int | float) and math.isfinite(value) for value in numbers.values()):
        return None
    return {"name": name[:LONGEST_NAME], "made_at": made_at[:40], "geometry": geometry, "framing": framing}

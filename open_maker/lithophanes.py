"""My lithophanes: the photos that somebody made lithophanes of, kept beside the settings, so that any design can take them.

    <settings>/lithophanes/<id>/photo.jpg      the photo, as Open Maker keeps what is brought: smaller, without place, time and camera
    <settings>/lithophanes/<id>/grey.npy       how bright it is, read once in the locked box (``reading.whole_grey``)
    <settings>/lithophanes/<id>/about.json     its name, when it was made, the panel it was made for, and how it is framed
    <settings>/lithophanes/<id>/lit.png        what it looks like on that panel with the light on

A photo is only ever read in the box. Everything after that, the framing too, is done here on its grey numbers. Each one keeps
the panel it was made for (``geometry``, the sizes of lithophane-geometry.v1). Its framing is kept as parts of the photo, so it
fits any panel of the same kind: a larger one shows the same photo, framed the same way. One of another kind, flat for a curved
lamp, says that it was made for another kind of lamp. It keeps the size it was made at, too (``size``: what the design's
``sized_by`` choice was), so that choosing it sets the lamp to that size again.
"""

from __future__ import annotations

import base64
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
from .engine.program import SAMPLE

if TYPE_CHECKING:
    from .brought import Brought

MOST = 500  # in the library
LONGEST_NAME = 60
GLOWS = np.array([1.0, 1.15, 1.45])  # per mm, red, green and blue: how much light white PLA lets through, measured on a photo of our lamp lit
LIGHT = (1.0, 0.86, 0.78)  # the warm white of a lamp
KEPT = 4  # photos held in memory, read from their folder
_ID = re.compile(r"[0-9a-f]{12}\Z")
SAMPLE_PHOTO = Path(__file__).parent / "samples" / "lithophane.jpg"  # a photo of ours: two dogs, printed in our lamps
SAMPLE_GONE = ".sample-taken-away"
ANOTHER = "This lithophane was made for another kind of lamp. Choose one made for this kind, or add the photo again here."


def geometry_of(shape: relief.Lithophane) -> dict[str, Any]:
    """The panel, as lithophane-geometry.v1 says it, without where it stands."""

    sizes = {"inner_radius": shape.inner_radius, "arc_degrees": shape.arc} if shape.style == "curved" else {"width": shape.width}
    return {"schema": "lithophane-geometry.v1", "units": "mm", "style": shape.style, **sizes, "height": shape.height, "thickness": shape.thick, "min_thickness": shape.thin}


def fits(geometry: dict[str, Any], shape: relief.Lithophane) -> bool:
    """Whether a lithophane made for ``geometry`` fits this panel: one of the same kind does, framed anew for its window."""

    return geometry.get("style") == shape.style


def _shape_of(geometry: dict[str, Any]) -> relief.Lithophane:
    sizes = {"inner_radius": geometry.get("inner_radius"), "arc": geometry.get("arc_degrees")} if geometry.get("style") == "curved" else {"width": geometry.get("width")}
    return relief.lithophane({"style": geometry.get("style"), **sizes, "height": geometry.get("height"), "thick": geometry.get("thickness"), "thin": geometry.get("min_thickness", 0.8)})


# How the photo sits in the panel's window, as the person framed it in "Make a lithophane". Nothing else is changed in a photo.
FRAMING: dict[str, Any] = {
    "x": 0.5,  # the middle of the frame, from the photo's left (0) to its right (1)
    "y": 0.5,  # and from its top to its bottom
    "zoom": 1.0,  # 1: the frame is as large as it can be. 4 at most
    "fill": True,  # the frame takes all of the photo, and its background is drawn on at the sides. Nothing is cut off at first
    "grey": True,  # a near-white background, all round the photo, becomes an even mid-grey: white is the thinnest and glares
    "low": 0.0,  # what is this dark or darker becomes black
    "high": 1.0,  # and this light or lighter white
}
MOST_ZOOM = 4.0
NEAR_WHITE = 0.85  # this light or lighter may be background
MID_GREY = 0.5


def framing_of(said: Any) -> dict[str, Any]:
    """The framing as it is kept, all of it, checked. What isn't said is as at first."""

    if not isinstance(said, dict) or set(said) - set(FRAMING):
        raise _refused("A framing says x, y, zoom, fill, grey, low and high.")
    found = {**FRAMING, **said}
    if not all(type(found[name]) is bool for name in ("fill", "grey")):
        raise _refused("fill and grey are true or false.")
    numbers = [found[name] for name in ("x", "y", "zoom", "low", "high")]
    if not all(type(one) in (int, float) and math.isfinite(one) for one in numbers):
        raise _refused("x, y, zoom, low and high are numbers.")
    if not (0 <= found["x"] <= 1 and 0 <= found["y"] <= 1 and 1 <= found["zoom"] <= MOST_ZOOM and 0 <= found["low"] < found["high"] <= 1 and found["high"] - found["low"] >= 0.05):
        raise _refused(f"x and y go from 0 to 1, zoom from 1 to {MOST_ZOOM:g}, and low lies below high, both from 0 to 1.")
    return {name: float(value) if type(value) is int else value for name, value in found.items()}


def frame(width: int, height: int, aspect: float, framing: dict[str, Any]) -> tuple[float, float, float, float]:
    """Where the frame lies on the photo, in pixels: left, top, width and height. Without ``fill`` it stays on the photo."""

    wide = (max if framing["fill"] else min)(width, height * aspect) / framing["zoom"]
    high = wide / aspect
    middle, centre = framing["x"] * width, framing["y"] * height
    if not framing["fill"]:
        middle, centre = min(max(middle, wide / 2), width - wide / 2), min(max(centre, high / 2), height - high / 2)
    return middle - wide / 2, centre - high / 2, wide, high


def framed(pixels: np.ndarray, columns: int, rows: int, aspect: float, framing: dict[str, Any] | None = None) -> np.ndarray:
    """The photo in the panel's window, ``rows`` by ``columns``, as it is framed. At first all of it, in the middle, the sides filled and a white background grey."""

    framing = framing_of(framing or {})
    height, width = pixels.shape
    left, top, wide, high = frame(width, height, aspect, framing)
    # Each point is the middle of its own share of the frame, as a photo made smaller is (the maker of our lamps does so)
    across, down = left + (np.arange(columns) + 0.5) * wide / columns - 0.5, top + (np.arange(rows) + 0.5) * high / rows - 0.5
    seen = _sampled(pixels, across, down, wide / columns, high / rows)
    beyond = ((across < -0.5) | (across > width - 0.5))[None, :] | ((down < -0.5) | (down > height - 0.5))[:, None]
    if framing["fill"]:
        seen = _filled(pixels, across, down, seen)
    seen = np.clip((seen - framing["low"]) / (framing["high"] - framing["low"]), 0, 1)
    return _grey_background(seen, beyond if framing["fill"] else None) if framing["grey"] else seen


def _filled(pixels: np.ndarray, across: np.ndarray, down: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """Beyond the photo, its background drawn on: each row goes on as its outermost strip is on average, and each column."""

    height, width = pixels.shape
    band = max(1, round(0.03 * max(width, height)))
    y, x = np.clip(down, 0, height - 1), np.clip(across, 0, width - 1)
    rows, columns = np.arange(height), np.arange(width)
    on_left, on_right = (np.interp(y, rows, _smooth(pixels[:, :band].mean(axis=1))), np.interp(y, rows, _smooth(pixels[:, -band:].mean(axis=1))))
    on_top, on_bottom = (np.interp(x, columns, _smooth(pixels[:band].mean(axis=0))), np.interp(x, columns, _smooth(pixels[-band:].mean(axis=0))))
    left, right = (across < -0.5)[None, :], (across > width - 0.5)[None, :]
    above, below = (down < -0.5)[:, None], (down > height - 0.5)[:, None]
    sideways = np.where(left, on_left[:, None], on_right[:, None])
    upwards = np.where(above, on_top[None, :], on_bottom[None, :])
    beside, over = left | right, above | below
    return np.where(beside & over, (sideways + upwards) / 2, np.where(beside, sideways, np.where(over, upwards, seen)))


def _smooth(line: np.ndarray) -> np.ndarray:
    reach = max(1, len(line) // 40)
    padded = np.pad(line, reach, mode="edge")
    return np.convolve(padded, np.ones(2 * reach + 1) / (2 * reach + 1), mode="valid")


def _grey_background(seen: np.ndarray, beyond: np.ndarray | None = None) -> np.ndarray:
    """What is near white and reaches the top or a side of the window becomes an even mid-grey. A white collar inside stays white.

    Not from the bottom: there a portrait is the person, and a white shirt that reaches it is no background. Beyond a photo
    its sides are filled first, so a coat at its edge goes on dark, as we did by hand, and only the background turns grey.
    ``beyond``: where the window goes past the photo. There nothing stays lighter than the grey either, so the rows where a
    shoulder meets the wall, which the filling blends, leave no light band.
    """

    step = max(1, max(seen.shape) // 160)
    near = (seen >= NEAR_WHITE)[::step, ::step]
    reached = np.zeros_like(near)
    reached[0, :], reached[:, [0, -1]] = near[0, :], near[:, [0, -1]]
    for _ in range(near.size):
        grown = reached.copy()
        grown[1:] |= reached[:-1]
        grown[:-1] |= reached[1:]
        grown[:, 1:] |= reached[:, :-1]
        grown[:, :-1] |= reached[:, 1:]
        grown &= near
        if (grown == reached).all():
            break
        reached = grown
    if not reached.any():
        return seen  # no background
    # One cell further, for the edge that the coarse cells cut through
    reached[1:] |= reached[:-1].copy()
    reached[:-1] |= reached[1:].copy()
    reached[:, 1:] |= reached[:, :-1].copy()
    reached[:, :-1] |= reached[:, 1:].copy()
    whole = np.repeat(np.repeat(reached, step, axis=0), step, axis=1)[: seen.shape[0], : seen.shape[1]].astype(np.float64)
    # There nothing stays lighter than the grey: the soft edge between the background and somebody's hair is partly
    # background, and left light it would shine round them as a bright rim. What is darker stays as it is
    dim = whole > 0 if beyond is None else (whole > 0) | np.broadcast_to(beyond, seen.shape)
    return np.where(dim, np.minimum(seen, MID_GREY), seen)


def _sampled(pixels: np.ndarray, across: np.ndarray, down: np.ndarray, wide: float = 1.0, high: float = 1.0) -> np.ndarray:
    """The photo at these points, ``wide`` by ``high`` pixels apart. Pixel centres lie at whole numbers; outside, the
    outermost one counts.

    Each point takes in all the pixels of its share, weighed as Lanczos does (three lobes, as wide as the points lie apart
    when they lie further apart than the pixels), and not only the four nearest: those alone would leave out most of a
    larger photo, and a fine pattern, a checked shirt, would come out as specks and jagged lines. The maker of our lamps
    makes its photos smaller with Lanczos as well, so that the same photo gives the same panel.
    """

    height, width = pixels.shape
    rows, rows_weights = _taps(down, high, height)
    columns, columns_weights = _taps(across, wide, width)
    upright = np.zeros((len(down), width))
    for row, weight in zip(rows.T, rows_weights.T, strict=True):
        upright += pixels[row] * weight[:, None]
    seen = np.zeros((len(down), len(across)))
    for column, weight in zip(columns.T, columns_weights.T, strict=True):
        seen += upright[:, column] * weight[None, :]
    return np.clip(seen, 0, 1)  # Lanczos goes a little beyond at a hard edge


LOBES = 3


def _taps(at: np.ndarray, apart: float, size: int) -> tuple[np.ndarray, np.ndarray]:
    """For each point, the pixels it takes in and how much each counts, their sum 1."""

    scale = max(1.0, apart)
    reach = LOBES * scale
    first = np.floor(at - reach).astype(int) + 1
    taken = first[:, None] + np.arange(int(math.ceil(2 * reach)) + 1)[None, :]
    away = (taken - at[:, None]) / scale
    weight = np.where(np.abs(away) < LOBES, np.sinc(away) * np.sinc(away / LOBES), 0.0)
    weight /= weight.sum(axis=1, keepdims=True)
    return np.clip(taken, 0, size - 1), weight


def lit(grey: np.ndarray, shape: relief.Lithophane) -> np.ndarray:
    """What the panel looks like with the light behind it, red, green and blue from 0 to 1: thin is bright. Light fades in the
    plastic as it goes through, blue first, and the thinnest place is the brightest there is. Encoded for a screen, as the maker
    of our lamps does."""

    thickness = shape.thick - np.clip(grey, 0, 1) * (shape.thick - shape.thin)
    return np.exp(-GLOWS * (thickness - shape.thin)[..., None]) ** (1 / 2.2)


def lit_png(grey: np.ndarray, shape: relief.Lithophane) -> bytes:
    return png(lit(grey, shape) * np.array(LIGHT))


class Lithophanes:
    def __init__(self, folder: Path, brought: Brought) -> None:
        self.folder = folder
        self._brought = brought
        self._held: dict[str, tuple[float, np.ndarray]] = {}
        self._lock = threading.Lock()

    def cards(self, shape: relief.Lithophane | None = None) -> list[dict[str, Any]]:
        """All of them, the newest first and our sample last. With a panel, each says whether it fits it."""

        self._sample(shape)
        found = [card for place in self._places() if (card := self._card(place, shape))]
        return sorted(found, key=lambda card: (not card.get("sample"), card["made_at"]), reverse=True)  # the sample after the person's own

    def add(self, file: str, shape: relief.Lithophane, size: float | None = None) -> dict[str, Any]:
        """A photo that was brought, as a lithophane for this panel."""

        if len(self._places()) >= MOST:
            raise MakerError(409, "too_many", f"My lithophanes hold {MOST} photos. Take one away first.")
        taken = self._brought.take_picture(file)
        if taken is None:
            raise MakerError(422, "no_photo", "Add a photo: a JPEG, PNG, HEIC or WebP picture.")
        content, kind, name = taken
        id_ = secrets.token_hex(6)
        return {"id": id_, **self._made(self.folder / id_, content, kind, name, shape, size), "fits": True, "says": ""}

    def _made(self, place: Path, content: bytes, kind: str, name: str, shape: relief.Lithophane, size: float | None) -> dict[str, Any]:
        """A photo as a lithophane in this folder, for this panel: what it says of itself."""

        try:
            write(place / f"photo.{kind}", content)
            try:
                pixels = reading.whole_grey(place / f"photo.{kind}", kind)
            except reading.Unreadable as exc:
                raise MakerError(422, "unreadable", str(exc)) from exc
            kept = io.BytesIO()
            np.save(kept, pixels.astype(np.float32), allow_pickle=False)
            write(place / "grey.npy", kept.getvalue())
            about = {"name": " ".join(Path(name).stem.split())[:LONGEST_NAME] or "Photo", "made_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "geometry": geometry_of(shape), "framing": dict(FRAMING), **({"size": size} if size is not None else {})}
            write(place / "lit.png", lit_png(framed(pixels, *shape.window()), shape))
            write(place / "about.json", as_json(about))  # last: a folder without it is no lithophane
        except BaseException:
            shutil.rmtree(place, ignore_errors=True)
            raise
        return about

    def _sample(self, shape: relief.Lithophane | None) -> None:
        """Our sample lithophane, a photo of ours that comes with Open Maker, in the library from the first time a panel asks for it.
        Taken away, it stays away."""

        place = self.folder / SAMPLE
        if shape is None or _about(place) is not None or (self.folder / SAMPLE_GONE).exists():
            return
        with contextlib.suppress(OSError, MakerError):
            shutil.rmtree(place, ignore_errors=True)
            self._made(place, SAMPLE_PHOTO.read_bytes(), "jpg", "Sample", shape, None)

    def remove(self, id_: str) -> None:
        place = self._place(id_)
        if id_ == SAMPLE:
            write(self.folder / SAMPLE_GONE, b"")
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
        if id_ == SAMPLE:
            self._sample(shape)
            if _about(self.folder / SAMPLE) is None:  # taken out of the list, it still comes with Open Maker: a design that starts with it draws
                with contextlib.suppress(reading.Unreadable):
                    return framed(reading.whole_grey(SAMPLE_PHOTO, "jpg"), *shape.window())
                return None
        place = self.folder / id_
        about = _about(place)
        if about is None:
            return None
        if id_ != SAMPLE and not fits(about["geometry"], shape):
            raise MakerError(422, "another_lamp", ANOTHER)
        pixels = self._pixels(place)
        return None if pixels is None else framed(pixels, *shape.window(), about["framing"])

    def look(self, id_: str, framing: Any, shape: relief.Lithophane) -> dict[str, Any]:
        """What it would look like lit in this panel, framed so, and where the frame lies on the photo, from 0 to 1. Nothing is kept."""

        place, framing = self._fitting(id_, shape), framing_of(framing)
        pixels = self._pixels(place)
        if pixels is None:
            raise MakerError(404, "no_lithophane", "This lithophane is not here.")
        columns, rows, aspect = shape.window()
        height, width = pixels.shape
        left, top, wide, high = frame(width, height, aspect, framing)
        return {"lit": "data:image/png;base64," + base64.b64encode(lit_png(framed(pixels, columns, rows, aspect, framing), shape)).decode("ascii"), "framing": framing, "aspect": aspect, "frame": {"left": left / width, "top": top / height, "width": wide / width, "height": high / height}}

    def change(self, id_: str, framing: Any, shape: relief.Lithophane, *, anew: bool, size: float | None = None) -> dict[str, Any]:
        """Framed so from now on, for this panel. ``anew``: as another lithophane beside it, so that the versions that have this one
        keep it as it was."""

        place, framing = self._fitting(id_, shape), framing_of(framing)
        about = _about(place)
        pixels = self._pixels(place)
        if about is None or pixels is None:
            raise MakerError(404, "no_lithophane", "This lithophane is not here.")
        if anew:
            if len(self._places()) >= MOST:
                raise MakerError(409, "too_many", f"My lithophanes hold {MOST} photos. Take one away first.")
            copy = self.folder / secrets.token_hex(6)
            try:
                shutil.copytree(place, copy, symlinks=True, ignore=shutil.ignore_patterns("about.json", ".*"))  # a link stays a link, and is refused like any other
            except OSError as exc:
                shutil.rmtree(copy, ignore_errors=True)
                raise MakerError(507, "not_kept", "It could not be kept. Is the disk full?") from exc
            place, about = copy, {**about, "made_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        about = {**{key: value for key, value in about.items() if key != "size"}, "geometry": geometry_of(shape), "framing": framing, **({"size": size} if size is not None else {})}
        write(place / "lit.png", lit_png(framed(pixels, *shape.window(), framing), shape))
        write(place / "about.json", as_json(about))
        return {"id": place.name, **about, "fits": True, "says": ""}

    def photo(self, id_: str) -> tuple[str, bytes]:
        """The photo itself, to frame it."""

        place = self._place(id_)
        for kind, media in (("jpg", "image/jpeg"), ("png", "image/png")):
            with contextlib.suppress(OSError):
                if not is_link(place / f"photo.{kind}"):
                    return media, (place / f"photo.{kind}").read_bytes()
        raise MakerError(404, "no_lithophane", "This lithophane is not here.")

    def _fitting(self, id_: Any, shape: relief.Lithophane) -> Path:
        place = self._place(id_)
        about = _about(place)
        if about is None or (place.name != SAMPLE and not fits(about["geometry"], shape)):
            raise MakerError(422, "another_lamp", ANOTHER)
        return place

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
        fit = shape is None or place.name == SAMPLE or fits(about["geometry"], shape)  # the sample goes into any panel
        return {"id": place.name, **({"sample": True} if place.name == SAMPLE else {}), "name": about["name"], "made_at": about["made_at"], "geometry": about["geometry"], "framing": about["framing"], **({"size": about["size"]} if "size" in about else {}), "fits": fit, "says": "" if fit else "Made for another kind of lamp"}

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
    name, made_at = about.get("name"), about.get("made_at")
    try:
        framing = framing_of(about.get("framing", {}))
    except MakerError:
        framing = dict(FRAMING)  # framed in a way this Open Maker doesn't know: as at first
    if not isinstance(name, str) or not isinstance(made_at, str):
        return None
    numbers = {key: value for key, value in geometry.items() if key not in ("schema", "units", "style")}
    if not all(isinstance(value, int | float) and math.isfinite(value) for value in numbers.values()):
        return None
    size = about.get("size")
    return {"name": name[:LONGEST_NAME], "made_at": made_at[:40], "geometry": geometry, "framing": framing, **({"size": float(size)} if isinstance(size, int | float) and not isinstance(size, bool) and math.isfinite(size) else {})}


def _refused(message: str) -> MakerError:
    return MakerError(422, "framing_refused", message)

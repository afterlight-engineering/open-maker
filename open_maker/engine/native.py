"""The engine of today: build123d in Python, in a box that the system locks (:mod:`box`)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from .. import relief
from ..parts import named
from ..parts.proven import each_part, shown
from . import Drawing, Rough, never
from .box import MAX_STL_BYTES, Box, Boxes, left, why_not
from .errors import MakerError
from .live import Live
from .program import params_for, photos, pickers, safe_traceback, source, validate_source
from .solid import proven
from .stl import Triangle, triangles_of

# Drawings with all their parts, for programs whose choices pick which parts are shown. Another choice is then shown at
# once, without the box. Two: the one on the screen, and the one before, for whoever goes back. And as many panels of photos.
KEPT = 2
# The brightness of one of My lithophanes, in the window of this panel (relief.Lithophane.window), or None when there is no such photo.
Photos = Callable[[str, relief.Lithophane], np.ndarray | None]


class Native:
    id = "build123d"

    def __init__(self) -> None:
        self._boxes = Boxes()
        self._live = Live(self._boxes)
        self.soon = self._boxes.soon
        self._kept: dict[tuple[str, tuple[tuple[str, float], ...]], tuple[list[Any], Any]] = {}
        self._panels: dict[tuple[str, str], list[Triangle]] = {}
        self.photos: Photos | None = None  # set by whoever keeps the photos: the engine knows no folders

    def close(self) -> None:
        self._live.close()
        self._boxes.close()

    @property
    def at_work(self) -> bool:
        return self._boxes.at_work

    @staticmethod
    def why_not() -> str | None:
        return why_not()

    def draw(self, program: Any, sizes: Any = None, stopped: Callable[[], bool] = never) -> Drawing:
        code, schema, values = _asked(program, sizes)
        picks, drawn, sharp = pickers(schema), None, None
        key = (code, tuple(sorted((name, value) for name, value in values.items() if name not in picks)))
        if picks and key in self._kept:
            drawn, sharp = self._kept[key]
        else:
            with self._boxes.one() as box:
                said = _drawn(box, code, _without(values, picks), stopped)
                if said.get("parts"):
                    drawn = each_part(box.stl, said["parts"])
                elif picks:
                    raise MakerError(422, "bad_parts", "A choice that picks parts needs a design in several parts, each with its name.")
                else:
                    built, parts, bought = proven(box.stl), (), ()
            sharp = said.get("left_sharp")
            if picks:
                self._kept = {**dict(list(self._kept.items())[1 - KEPT :]), key: (drawn, sharp)}
        if drawn is not None:
            built, parts, bought = shown(self._with_photos(drawn, schema, values), schema, values)
        elif photos(schema):
            raise MakerError(422, "bad_parts", "A photo goes into a part, so a design with a photo needs several parts, each with its name.")
        notes = built.notes
        if type(sharp) is int and sharp > 0:
            notes = (*notes, f"Not all roundings fit: {min(sharp, 999)} of the edges are still sharp.")
        return Drawing(code, schema, values, built.triangles, built.stl, notes, parts, bought)

    def _with_photos(self, drawn: list[Any], schema: dict[str, Any], values: dict[str, Any]) -> list[Any]:
        """Each part that a photo is chosen for, with the photo's panel instead of its shape. What the box drew stays as it was."""

        into = {part.casefold(): (name, values[name]) for name, part in photos(schema).items()}
        reliefs = {part.name.casefold(): about.get("relief") for about, part, _notes in drawn}
        for part, (name, _photo) in into.items():
            if not reliefs.get(part):
                raise MakerError(422, "bad_parts", f"PARAMS.{name} puts a photo into “{schema[name]['lithophane']}”, but no part of that name says its relief: where the panel stands and how big it is.")
        return [(about, self._panel(about["relief"], into[part.name.casefold()][1], part), notes) if into.get(part.name.casefold(), ("", ""))[1] else (about, part, notes) for about, part, notes in drawn]

    def _panel(self, said: dict[str, Any], photo: str, part: named.Part) -> named.Part:
        shape = relief.lithophane(said)
        grey = self.photos(photo, shape) if self.photos else None
        if grey is None:
            raise MakerError(422, "no_photo", "That photo is not among your lithophanes any more. Choose another, or none.")
        # By what the photo looks like now, so that a photo framed anew makes its panel anew
        key = (hashlib.blake2b(np.ascontiguousarray(grey, np.float64).tobytes(), digest_size=16).hexdigest(), repr(sorted(said.items())))
        if key not in self._panels:
            self._panels = {**dict(list(self._panels.items())[1 - KEPT :]), key: triangles_of(relief.triangles(grey, shape))}
        return part._replace(triangles=self._panels[key], seam=shape.seam())

    def step(self, program: Any, sizes: Any, name: str) -> bytes:
        code, schema, values = _asked(program, sizes)
        picks = pickers(schema)
        with self._boxes.one() as box:
            _drawn(box, code, _without(values, picks), never, name, {key: int(values[key]) for key, size in schema.items() if "choices" in size})
            step = left_in_the_box(box.step, b"ISO-10303-21;")
        if step is None:
            raise MakerError(422, "no_step", "This shape could not be saved as a STEP file. The STL and the 3MF are there.")
        return step

    def rough(self, program: Any, sizes: dict[str, Any], newer: Callable[[], bool] = never) -> Rough | None:
        code, schema, values = _asked(program, sizes)
        shape = self._live.draw(code, _without(values, pickers(schema)), newer)
        if shape is None or not shape.parts:
            return shape
        show = named.chosen(shape.parts, schema, values)
        both = [(part, one) for part, one, its in zip(named.divided(shape.parts, shape.triangles), shape.parts, show, strict=True) if its]
        both = [one for one in both if not one[0].bought] + [one for one in both if one[0].bought]  # what is bought comes last, as in a version
        return Rough([triangle for part, _one in both for triangle in part.triangles], [one for _part, one in both] if len(both) > 1 else [])


def _without(values: dict[str, float], picks: set[str]) -> dict[str, float]:
    """What ``build(p)`` gets: never the choices that only pick parts."""

    return {name: value for name, value in values.items() if name not in picks}


def left_in_the_box(path: Path, begins: bytes) -> bytes | None:
    """A file that is handed on as it is, so it has to be what it says."""

    try:
        content = left(path)
    except OSError:
        return None
    return content if content.startswith(begins) and len(content) < MAX_STL_BYTES else None


def _asked(program: Any, sizes: Any) -> tuple[str, dict[str, Any], dict[str, float]]:
    code = source(program)
    schema = validate_source(code)
    usual = params_for(schema, None)
    return code, schema, params_for(schema, {**usual, **sizes}) if isinstance(sizes, dict) else usual


def _drawn(box: Box, code: str, values: dict[str, float], stopped: Callable[[], bool], step_name: str = "", picks: dict[str, int] | None = None) -> dict[str, Any]:
    said = box.draw(code, values, stopped, step_name, picks)
    if not said.get("ok"):
        what = said.get("exception") if isinstance(said.get("exception"), str) else "Error"
        where = said.get("traceback") if isinstance(said.get("traceback"), str) else ""
        raise MakerError(422, "not_drawn", "The program could not draw this.", traceback=safe_traceback(what, where))
    if not box.stl.is_file() or not box.stl.stat().st_size:
        raise MakerError(422, "not_drawn", "The program ended without a shape.")
    return said

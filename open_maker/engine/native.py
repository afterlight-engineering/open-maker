"""The engine of today: build123d in Python, in a box that the system locks (:mod:`box`)."""

from __future__ import annotations

import hashlib
import re
import threading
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
from .picture import View, busiest_png
from .program import finishes, params_for, photos, pickers, safe_traceback, source, validate_source, wording
from .solid import proven, proven_each
from .stl import Triangle, triangles_of

# Drawings with all their parts, for programs whose choices pick which parts are shown. Another choice is then shown at
# once, without the box. Two: the one on the screen, and the one before, for whoever goes back. And as many panels of photos.
KEPT = 2
# The brightness of one of My lithophanes, in the window of this panel (relief.Lithophane.window), or None when there is no such photo.
Photos = Callable[[str, relief.Lithophane], np.ndarray | None]
# Parts with words on them from the program's finish(name, shape, p): each for its drawing, its name and its words. A
# stand that was shown with a name before is shown with it again at once. As many as two drawings can show at once.
FINISHED = 2 * 12
PICTURES = 64  # small pictures of choices, as many as a few designs with a dozen choices each
TILE = 160  # pixels, twice what the page shows, for sharp screens
#: From where a choice may be seen: the one of them that shows the most, as its open side faces whoever sits in front of it.
CORNERS = [View(f"corner {turn}", turn, 22) for turn in (-35, 35, 145, 215)]


class Native:
    id = "build123d"

    def __init__(self) -> None:
        self._boxes = Boxes()
        self._live = Live(self._boxes)
        self.soon = self._boxes.soon
        self._kept: dict[tuple[str, tuple[tuple[str, Any], ...]], tuple[list[Any], Any, list[bytes] | None]] = {}
        self._finished: dict[tuple[Any, ...], tuple[Any, tuple[str, ...]] | None] = {}
        self._panels: dict[tuple[str, str], list[Triangle]] = {}
        self.photos: Photos | None = None  # set by whoever keeps the photos: the engine knows no folders
        self._pictures: dict[tuple[Any, ...], bytes | None] = {}
        self._picturing = threading.Lock()  # the page asks for all pictures at once, and the drawing for them is drawn once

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
        picks, words = _withheld(code, schema)
        given, drawn, sharp, shapes = _without(values, picks | words), None, None, None
        key = (code, tuple(sorted(given.items())))
        if (picks or words) and key in self._kept:
            drawn, sharp, shapes = self._kept[key]
        else:
            with self._boxes.one() as box:
                said = _drawn(box, code, given, stopped, shapes=bool(words))
                if said.get("parts"):
                    drawn = each_part(box.stl, said["parts"])
                    shapes = _kept_shapes(box, len(drawn)) if words else None
                elif picks or words:
                    raise MakerError(422, "bad_parts", "A choice that picks parts needs a design in several parts, each with its name." if picks else "finish(name, shape, p) puts words on parts by their names, so build(p) has to draw a design in parts.")
                else:
                    built, parts, bought = proven(box.stl), (), ()
            sharp = said.get("left_sharp")
            if picks or words:
                self._kept = {**dict(list(self._kept.items())[1 - KEPT :]), key: (drawn, sharp, shapes)}
        if drawn is not None:
            if shapes is not None and any(values[name] for name in words):
                drawn = self._with_words(key, code, _without(values, picks), drawn, shapes, schema, values, stopped)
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

    def _with_words(self, key: Any, code: str, given: dict[str, Any], drawn: list[Any], shapes: list[bytes], schema: dict[str, Any], values: dict[str, Any], stopped: Callable[[], bool]) -> list[Any]:
        """The drawing with the words on each part that these choices show, and on no other. ``finish`` only runs for those it hasn't done before."""

        words = tuple(sorted((name, values[name]) for name in wording(schema)))
        show = named.chosen([about for about, _part, _notes in drawn], schema, values)
        wanted = [at for at, ((_about, part, _notes), its) in enumerate(zip(drawn, show, strict=True)) if its and not part.bought]
        mine = {at: (key, drawn[at][1].name, words) for at in wanted}
        known = {mine[at]: self._finished[mine[at]] for at in wanted if mine[at] in self._finished}
        new = [at for at in wanted if mine[at] not in known]
        if new:
            with self._boxes.one() as box:
                said = _checked(box.finish(code, given, [(drawn[at][1].name, shapes[at]) for at in new], len(drawn), stopped))
                told = said.get("finished")
                if not isinstance(told, list) or len(told) != len(new) or not all(isinstance(one, dict) and one.get("name") == drawn[at][1].name for at, one in zip(new, told, strict=False)):
                    raise MakerError(422, "not_drawn", "The words could not be put on the parts. Try again.")
                changed = [(at, one["triangles"]) for at, one in zip(new, told, strict=True) if not one.get("same")]
                if not all(type(count) is int and count > 0 for _at, count in changed):
                    raise MakerError(422, "not_drawn", "The words could not be put on the parts. Try again.")
                each = proven_each(box.stl, [(drawn[at][1].name, count) for at, count in changed]) if changed else []
            done = {at: None for at in new} | {at: (built.triangles, built.notes) for (at, _count), built in zip(changed, each, strict=True)}
            known |= {mine[at]: one for at, one in done.items()}
            self._finished = {**dict(list(self._finished.items())[max(0, len(self._finished) + len(new) - FINISHED) :]), **{mine[at]: one for at, one in done.items()}}
        finished = {at: known[mine[at]] for at in wanted}
        return [(about, part._replace(triangles=finished[at][0]), finished[at][1]) if finished.get(at) else (about, part, notes) for at, (about, part, notes) in enumerate(drawn)]

    def picture_of_choice(self, program: Any, sizes: Any, choice: str, at: int, colours: dict[str, str] | None = None) -> bytes | None:
        """From the drawing that the pickers keep, so it draws only when that isn't kept any more. ``colours``: what the person chose, by the name of the part, and for the rest of the design as ""."""

        code, schema, values = _asked(program, sizes)
        picks, words = _withheld(code, schema)
        if choice not in picks or "choices" not in schema[choice] or not 0 <= at < len(schema[choice]["choices"]):
            raise MakerError(404, "no_such_choice", "This design has no such choice.")
        key = (code, tuple(sorted(_without(values, picks | words).items())))
        painted = tuple(sorted((colours or {}).items()))
        with self._picturing:
            if (key, choice, at, painted) in self._pictures:
                return self._pictures[(key, choice, at, painted)]
            if key not in self._kept:
                self.draw(program, {**values, **dict.fromkeys(words | set(photos(schema)), "")})  # the picture needs no words and no photo
            drawn, _sharp, _shapes = self._kept[key]
            brings = _brought([(about, part) for about, part, _notes in drawn if at in (about.get("when") or {}).get(choice, ())], choice, picks, values)
            triangles = [triangle for _about, part in brings for triangle in part.triangles]
            tints = [rgb for about, part in brings for rgb in [_rgb(_colour_of(about, part.name, colours or {}))] * len(part.triangles)] if colours is not None else None
            picture = busiest_png(triangles, tile=TILE, views=CORNERS, tints=tints) if triangles else None
            self._pictures = {**dict(list(self._pictures.items())[1 - PICTURES :]), (key, choice, at, painted): picture}
            return picture

    def step(self, program: Any, sizes: Any, name: str) -> bytes:
        code, schema, values = _asked(program, sizes)
        picks, words = _withheld(code, schema)
        with_words = _without(values, picks) if any(values[one] for one in words) else None
        with self._boxes.one() as box:
            _drawn(box, code, _without(values, picks | words), never, name, {key: int(values[key]) for key, size in schema.items() if "choices" in size}, finish_with=with_words)
            step = left_in_the_box(box.step, b"ISO-10303-21;")
        if step is None:
            raise MakerError(422, "no_step", "This shape could not be saved as a STEP file. The STL and the 3MF are there.")
        return step

    def rough(self, program: Any, sizes: dict[str, Any], newer: Callable[[], bool] = never) -> Rough | None:
        code, schema, values = _asked(program, sizes)
        picks, words = _withheld(code, schema)
        shape = self._live.draw(code, _without(values, picks | words), newer)
        if shape is None or not shape.parts:
            return shape
        show = named.chosen(shape.parts, schema, values)
        both = [(part, one) for part, one, its in zip(named.divided(shape.parts, shape.triangles), shape.parts, show, strict=True) if its]
        both = [one for one in both if not one[0].bought] + [one for one in both if one[0].bought]  # what is bought comes last, as in a version
        return Rough([triangle for part, _one in both for triangle in part.triangles], [one for _part, one in both] if len(both) > 1 else [])


def _withheld(code: str, schema: dict[str, Any]) -> tuple[set[str], set[str]]:
    """What ``build(p)`` never gets: the choices that only pick parts, and the words when the program's ``finish`` puts them on."""

    return pickers(schema), wording(schema) if finishes(code) else set()


def _without(values: dict[str, Any], withheld: set[str]) -> dict[str, Any]:
    return {name: value for name, value in values.items() if name not in withheld}


def _kept_shapes(box: Box, parts: int) -> list[bytes]:
    try:
        return box.shapes(parts)
    except OSError as exc:
        raise MakerError(422, "not_drawn", "The shapes of the parts could not be kept for their words. Try again.") from exc


def left_in_the_box(path: Path, begins: bytes) -> bytes | None:
    """A file that is handed on as it is, so it has to be what it says."""

    try:
        content = left(path)
    except OSError:
        return None
    return content if content.startswith(begins) and len(content) < MAX_STL_BYTES else None


def _brought(found: list[tuple[dict[str, Any], Any]], choice: str, picks: set[str], values: dict[str, Any]) -> list[tuple[dict[str, Any], Any]]:
    """Of the parts that a value of ``choice`` shows, those its picture has: not what another picker brings, like the sides of a
    lamp in the picture of the lamp, unless every one of them needs that picker, like the sides need the lamp. It doesn't
    depend on what the other pickers stand at, so a picture stays the same while they change."""

    needed = {name for name in picks - {choice} if found and all(name in about["when"] for about, _part in found)}
    return [(about, part) for about, part in found if all(name in needed or (0 in ones if name in picks else int(values[name]) in ones) for name, ones in about["when"].items() if name != choice)]


def _asked(program: Any, sizes: Any) -> tuple[str, dict[str, Any], dict[str, float]]:
    code = source(program)
    schema = validate_source(code)
    usual = params_for(schema, None)
    return code, schema, params_for(schema, {**usual, **sizes}) if isinstance(sizes, dict) else usual


def _drawn(
    box: Box, code: str, values: dict[str, Any], stopped: Callable[[], bool], step_name: str = "", picks: dict[str, int] | None = None, shapes: bool = False, finish_with: dict[str, Any] | None = None
) -> dict[str, Any]:
    more = {**({"shapes": True} if shapes else {}), **({"finish_with": finish_with} if finish_with is not None else {})}
    said = _checked(box.draw(code, values, stopped, step_name, picks, **more))
    if not box.stl.is_file() or not box.stl.stat().st_size:
        raise MakerError(422, "not_drawn", "The program ended without a shape.")
    return said


def _checked(said: dict[str, Any]) -> dict[str, Any]:
    if not said.get("ok"):
        what = said.get("exception") if isinstance(said.get("exception"), str) else "Error"
        where = said.get("traceback") if isinstance(said.get("traceback"), str) else ""
        raise MakerError(422, "not_drawn", "The program could not draw this.", traceback=safe_traceback(what, where))
    return said


CLAY = (0.80, 0.47, 0.33)  # a part without a colour, as in every picture


def _colour_of(about: dict[str, Any], name: str, chosen: dict[str, str]) -> str | None:
    """A part's colour as one sees it: chosen for it, the one its program says, or the design's."""

    return chosen.get(name) or (about.get("colour") or {}).get("hex") or chosen.get("")


def _rgb(hexed: str | None) -> tuple[float, float, float]:
    """``"#8b97a3"`` as red, green and blue from 0 to 1. Anything else is clay."""

    if not isinstance(hexed, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", hexed):
        return CLAY
    return (int(hexed[1:3], 16) / 255, int(hexed[3:5], 16) / 255, int(hexed[5:7], 16) / 255)

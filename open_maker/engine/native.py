"""The engine of today: build123d in Python, in a box that the system locks (:mod:`box`)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ..edits import Edit, job
from ..parts.proven import together
from . import Drawing, Rough, never, reading
from .box import MAX_STL_BYTES, Box, Boxes, left, why_not
from .errors import MakerError
from .geometry import is_number
from .live import Live
from .program import direct_mesh, direct_worker, params_for, safe_traceback, source, validate_source
from .solid import proven


class Native:
    id = "build123d"

    def __init__(self) -> None:
        self._boxes = Boxes()
        self._live = Live(self._boxes)
        self.soon = self._boxes.soon

    def next_size(self, drawing: Drawing) -> None:
        if direct_mesh(drawing.program) and direct_worker(drawing.program, job(drawing.edits).get("edits")):
            self._boxes.soon(mesh=True)

    def close(self) -> None:
        self._live.close()
        self._boxes.close()

    @property
    def at_work(self) -> bool:
        return self._boxes.at_work

    @staticmethod
    def why_not() -> str | None:
        return why_not()

    def draw(self, program: Any, sizes: Any = None, stopped: Callable[[], bool] = never, edits: Sequence[Edit] = ()) -> Drawing:
        code, schema, values = _asked(program, sizes)
        by_hand = job(edits)
        direct = direct_worker(code, by_hand.get("edits"))
        with (self._boxes.one(direct=True, prefer_loaded=not direct_mesh(code)) if direct else self._boxes.one()) as box:
            said = _drawn(box, code, values, stopped, **by_hand)
            built, parts = together(box.stl, said["parts"], edits) if said.get("parts") else (proven(box.stl), ())
        sharp, notes = said.get("left_sharp"), built.notes
        if type(sharp) is int and sharp > 0:
            notes = (*notes, f"Not all roundings fit: {min(sharp, 999)} of the edges are still sharp.")
        if said.get("loft_limited") is True:
            notes = (*notes, "This loft was smoothed near an end. STL and 3MF use triangles and STEP uses curved surfaces. Check the fit in the format you plan to use.")
        smaller = said.get("smaller")
        if isinstance(smaller, list) and len(smaller) == 3 and all(is_number(x) for x in smaller):
            count, requested, fitted = smaller
            if type(count) is int and count > 0 and 0 < fitted < requested:
                more = f" Corners were adjusted on {min(count, 999)} rectangles in total." if count > 1 else ""
                scale = " These are the dimensions before scaling." if edits else ""
                notes = (*notes, f"A corner radius was reduced from {requested:g} mm to {fitted:g} mm to fit the rectangle.{more}{scale}")
        return Drawing(code, schema, values, built.triangles, built.stl, notes, parts, tuple(edits), peak_bytes=box.peak_bytes)

    def step(self, program: Any, sizes: Any, name: str, edits: Sequence[Edit] = ()) -> bytes:
        code, _schema, values = _asked(program, sizes)
        with self._boxes.one() as box:
            _drawn(box, code, values, never, name, **job(edits))
            step = left_in_the_box(box.step, b"ISO-10303-21;")
        if step is None:
            raise MakerError(422, "no_step", "This shape could not be saved as a STEP file. The STL and the 3MF are there.")
        # Check exactly the bytes we return, after the drawing process has exited.
        # Even a valid source solid can lose a curved face in a STEP round trip.
        try:
            reading.model(step, "step", include_surfaces=True)
        except reading.Unreadable as error:
            raise MakerError(422, "no_step", "The exported STEP could not be read back completely. The STL and 3MF are still available.") from error
        return step

    def rough(self, program: Any, sizes: dict[str, Any], newer: Callable[[], bool] = never, edits: Sequence[Edit] = ()) -> Rough | None:
        code, _schema, values = _asked(program, sizes)
        return self._live.draw(code, values, newer, edits)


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


def _drawn(box: Box, code: str, values: dict[str, float], stopped: Callable[[], bool], step_name: str = "", **by_hand: Any) -> dict[str, Any]:
    said = box.draw(code, values, stopped, step_name, **by_hand)
    if not said.get("ok"):
        what = said.get("exception") if isinstance(said.get("exception"), str) else "Error"
        where = said.get("traceback") if isinstance(said.get("traceback"), str) else ""
        raise MakerError(422, "not_drawn", "The program could not draw this.", traceback=safe_traceback(what, where))
    if not box.stl.is_file() or not box.stl.stat().st_size:
        raise MakerError(422, "not_drawn", "The program ended without a shape.")
    return said

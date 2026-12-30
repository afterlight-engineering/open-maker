"""The design moves while somebody moves a slider.

Loading the drawing library takes longer than most drawings. So one box stays open for the program whose slider is being
moved, and draws it again and again with other sizes (:meth:`box.Box.rough`). Every other program gets a box of its own.

What comes out is looked at for a moment and never kept: a version is always drawn anew, finely, in a box that has drawn
nothing before it (:meth:`native.Native.draw`).
"""

from __future__ import annotations

import struct
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ..edits import Edit, job
from ..parts import named
from . import MEMORY_BYTES, Rough
from .box import Box, Boxes, left
from .closed import without_empty_faces
from .errors import MakerError
from .program import direct_mesh, direct_worker, safe_traceback
from .stl import Triangle, binary_corners, read_stl_bytes

QUIET_SECONDS = 60.0


class Live:
    def __init__(self, boxes: Boxes) -> None:
        self._boxes = boxes
        self._drawing = threading.Lock()
        self._held = threading.Lock()  # whoever looks at the box, or closes it
        self._box: Box | None = None
        self._code: tuple[str, Any] = ("", None)  # and what was changed on it by hand
        self._took: float | None = None  # how long this program took the last time
        self._timer: threading.Timer | None = None
        self._closed = False

    def draw(self, code: str, sizes: dict[str, float], newer: Callable[[], bool], edits: Sequence[Edit] = ()) -> Rough | None:
        """``newer``: other sizes are wanted by now. What has waited for its turn is not drawn then, and gives ``None``."""

        by_hand = job(edits)
        with self._drawing:
            while True:
                if newer():
                    return None
                box = self._box_for((code, by_hand.get("edits")))
                if newer():  # it took a while to load, and stays open for them
                    return None
                if box.direct:
                    self._boxes.prepare_direct(parts=not direct_mesh(code))
                tired, gave_up, begun = box.drew, False, time.monotonic()

                def stopped() -> bool:
                    nonlocal gave_up
                    # The final drawing has its own fresh box. An obsolete preview
                    # needn't finish to keep its box warm once the hand lets go.
                    if newer():
                        gave_up = gave_up or self._boxes.at_work or better_anew(time.monotonic() - begun, self._took)  # noqa: B023
                    return gave_up

                try:
                    said = box.rough(code, sizes, stopped, **by_hand)
                    if said is not None:
                        break
                except MakerError:
                    tired = tired and not box.waits  # it had drawn much already, and used up its share: once more in a new one
                    self._close_box()  # whatever it was doing goes on in there
                    if gave_up:
                        return None
                    if not tired:
                        raise
            self._took = time.monotonic() - begun
            self._rest_later()
            if not said.get("ok"):
                raise MakerError(422, "not_drawn", "The program could not draw this.", traceback=safe_traceback(str(said.get("exception")), str(said.get("traceback"))))
            return _preview(box.stl, said.get("parts"), edits)

    def _box_for(self, code: tuple[str, Any]) -> Box:
        with self._held:
            if self._closed:
                raise MakerError(409, "stopped", "Open Maker is ending.")
            # Native allocations can stay in a warm worker across edits.
            # Leave room for another draw of similar size. A single draw
            # still has the full memory budget and is never retried here.
            if self._box and self._code == code and self._box.waits and self._box.peak_bytes < MEMORY_BYTES // 2:
                return self._box
        self._close_box()
        direct = direct_worker(code[0], code[1])
        box = Box(direct=True) if direct else self._boxes.take()
        with self._held:
            if self._code != code:
                self._took = None
            self._box, self._code = box, code
        if not direct:
            self._boxes.soon()  # for the version that comes after this
        box.load()
        return box

    def _rest_later(self) -> None:
        with self._held:
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(QUIET_SECONDS, self._rest)
            self._timer.daemon = True
            self._timer.start()

    def _rest(self) -> None:
        if self._drawing.acquire(blocking=False):  # else somebody is at it again, and sets a new timer
            try:
                self._close_box()
            finally:
                self._drawing.release()

    def _close_box(self) -> None:
        with self._held:
            box, self._box = self._box, None
        if box:
            box.close()

    def close(self) -> None:
        with self._held:
            self._closed = True
            if self._timer:
                self._timer.cancel()
        self._close_box()


def better_anew(ran: float, usually: float | None) -> bool:
    """Newer sizes are waiting. Go on with these, or stop and take a new box?

    That one has to load its library first. So what is nearly done is better ended. ``usually``: how long the last one took.
    """

    return ran > 3 if usually is None else usually - ran > 2 or ran - usually > 3


def _corners(stl: Path) -> list[Triangle]:
    """What the program left, as numbers and nothing else. Corners that belong together get the same ones."""

    try:
        data = left(stl)
        try:
            # Binary corners are already float32. Round in float64 as before,
            # without constructing every tuple twice.
            corners = binary_corners(data).astype(np.float64)
        except ValueError:
            corners = np.asarray(read_stl_bytes(data)[1], dtype=np.float64)
        if not len(corners):
            raise ValueError("STL does not contain any triangles")
    except (OSError, ValueError) as exc:
        raise MakerError(422, "not_drawn", "The program ended without a shape.") from exc
    # Unpack each face directly instead of allocating a second nested list
    # of all the coordinates while a new slider position is waiting.
    np.round(corners, 4, out=corners)
    corners += 0.0
    return [((ax, ay, az), (bx, by, bz), (cx, cy, cz))
            for ax, ay, az, bx, by, bz, cx, cy, cz in struct.iter_unpack("=9d", corners)]


def _preview(stl: Path, said: Any, edits: Sequence[Edit]) -> Rough:
    triangles = _corners(stl)
    # Rounding can collapse tiny edges. As in a final build, omit triangles
    # with repeated corners, after validating the original part boundaries.
    if said is None:
        visible = without_empty_faces(triangles)
        if not visible:
            raise MakerError(422, "not_drawn", "The preview has no visible faces.")
        return Rough(visible)
    parts = named.read(said, len(triangles), edits)
    visible = []
    start = 0
    for part in parts:
        end = start + part["triangles"]
        keep = without_empty_faces(triangles[start:end])
        if not keep:
            raise MakerError(422, "not_drawn", f"The part “{part['name']}” has no visible faces in the preview.")
        visible.extend(keep)
        part["triangles"] = len(keep)
        start = end
    return Rough(visible, parts)

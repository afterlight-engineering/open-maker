"""Gets a design ready to play by itself: draws it at a few places of one size, in the background, and works out the ways of its solids.

The page asks again and again how far it is. After five drawings it gets the first ways, and after all of them the exact ones.
They are kept beside the version (``moves-<size>.json``), so the next time it plays at once. That file can always be made anew.
"""

from __future__ import annotations

import contextlib
import math
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from ..designs import Designs, Version, as_json, inside
from ..engine import Engine
from ..engine.errors import MakerError
from ..turn import may_run
from ..words import understood
from . import ways
from .sizes import goes_round, movers, places, stands, value_at

FORMAT = 1
TRUE_MM = 0.25  # nobody sees less on a thing that stands on a desk
CORNER_MM = 0.5  # the same for the one corner that is farthest off
CHECK = 7 / 24  # of a round: between two places, where it is seen whether one curve is right for all of it
TICKS = 16  # so finely one twelfth of a round can be divided. What jerks more than that is a jump
MOST = 64  # drawings for one round
LEFT = 3.0  # seconds without a question: then nobody looks at that design any more. The page asks more than once a second
SPOTS = 16  # so many places of a second size, evenly from its one end to its other


class Play:
    """One design on its way to be played."""

    def __init__(self, design: str, number: int, size: str, second: str | None) -> None:
        self.key, self.size, self.second = (design, number, size, second), size, second
        self.done, self.of = 0, 0
        self.ways: dict[str, Any] | None = None
        self.trouble = ""
        self.over = False
        self.asked = time.monotonic()
        self.stopped = threading.Event()

    def describe(self) -> dict[str, Any]:
        return {"size": self.size, "done": self.done, "of": self.of, "over": self.over, "trouble": self.trouble, "ways": self.ways}


class Plays:
    def __init__(self, engine: Engine, designs: Designs) -> None:
        self._engine, self._designs = engine, designs
        self._lock = threading.Lock()
        self._now: Play | None = None  # one at a time: whoever opens another design doesn't wait for this one

    def ask(self, given: dict[str, Any]) -> dict[str, Any]:
        """How far it is, and the ways as soon as there are any. The first question begins it."""

        version = self._designs.version(self._designs.open(given.get("design")), given.get("number"))
        by = movers(version.schema)
        size, second = given.get("size") or (by[0] if by else None), given.get("second") or None
        if size is None:
            return {"by": by, "size": None, "over": True}
        if size not in version.schema or second not in (None, *version.schema) or second == size:
            raise MakerError(422, "bad_size", "This design has no size of that name.")
        if any(version.schema[name].get("kind") == "count" for name in (size, second) if name is not None):
            raise MakerError(422, "bad_size", "Choose a slider that moves continuously. A count only takes whole numbers.")
        play = Play(str(given.get("design")), version.number, str(size), second)
        with self._lock:
            now = self._now
            if now is None or now.key != play.key or (now.trouble and given.get("again") is True):
                if now and now.key[0] != play.key[0] and not now.over and not now.trouble and time.monotonic() - now.asked < LEFT:
                    return {"by": by, **play.describe()}  # somebody looks at the other one, in another window: this one waits for its turn
                self._begin(play, version)
            else:
                play = now
            play.asked = time.monotonic()
            return {"by": by, **play.describe()}

    def _begin(self, play: Play, version: Version) -> None:
        kept = _kept(version, play)
        if not kept:
            may_run(version)
        if self._now:
            self._now.stopped.set()
        self._now = play
        if kept:
            play.ways, play.over = kept, True
        else:
            threading.Thread(target=self._draw, args=(play, version), name="in-use", daemon=True).start()

    def stop(self) -> None:
        with self._lock:
            if self._now and not self._now.over:
                self._now.stopped.set()
                self._now = None

    def _draw(self, play: Play, version: Version) -> None:
        try:
            order = places(version.schema[play.size])
            known = _kept(version, Play(*play.key[:3], None)) if play.second else None  # only the second size is new
            play.of = (1 if known else len(order)) + (SPOTS + 1 if play.second else 0)
            drawn: dict[float, list[ways.Solid]] = {}
            same: dict[float, list[ways.Solid]] = {}  # on its way back it comes by where it was
            fine = ways.solids(_corners(self._designs, play.key[0], version), [(part["name"], part["triangles"]) for part in version.parts])
            def draw(at: float) -> list[ways.Solid]:
                value = value_at(version.schema[play.size], at)
                if at == ways.SOON or value not in same:
                    same[value] = self._solids(play, version, {play.size: value})
                play.done += 1
                return same[value]

            for at in order:
                drawn[at] = draw(at)
                if known:
                    play.ways = known
                    break
                if play.done in (1 + ways.STEPS // 3, len(order)):
                    play.ways = _said(version, play.size, drawn, fine)
            if not known and play.ways:
                play.of += 1
                check = draw(CHECK)
                if ways.off(play.ways["solids"], ways.STEPS, CHECK, drawn[0.0], check) > TRUE_MM:
                    drawn[CHECK] = check
                    self._where_it_jerks(play, version, drawn, draw, fine)
            if not known:
                self._keep(play)
            if play.second and play.ways:
                self._aside(play, play.ways, play.second, version, drawn[0.0])
            play.over = True
        except _StoppedError:
            return
        except MakerError as exc:
            play.trouble = exc.message
        except Exception as exc:  # noqa: BLE001
            play.trouble = f"Its parts could not be followed ({type(exc).__name__})."

    def _where_it_jerks(self, play: Play, version: Version, drawn: dict[float, list[ways.Solid]], draw: Callable[[float], list[ways.Solid]], fine: list[ways.Solid]) -> None:
        """One curve is too smooth for it, such as a spring that snaps back. So it is followed from place to place, and drawn once more
        between two places wherever it isn't there where they say."""

        # in whole ticks, so that a place that was drawn is known again
        left = [(math.inf, at * TICKS, (at + 1) * TICKS) for at in range(ways.STEPS)]
        play.of += ways.STEPS - 1
        check = drawn.pop(CHECK)
        pieces = ways.Pieces(drawn)
        while left:
            left.sort()
            _, start, end = left.pop()  # where it was farthest off
            middle = (start + end) // 2
            at = middle / (ways.STEPS * TICKS)
            if at != CHECK and play.done >= MOST:
                break
            far = pieces.add(at, check if at == CHECK else draw(at))
            if far > CORNER_MM and end - start > 2:
                left += [(far, start, middle), (far, middle, end)]
                play.of = max(play.of, min(MOST, play.done + len(left)))
        play.of = play.done
        play.ways = _said(version, play.size, pieces, fine)

    def _aside(self, play: Play, first_ways: dict[str, Any], second: str, version: Version, begin: list[ways.Solid]) -> None:
        """Then the second size, from its one end to its other, while the first stands at its beginning."""

        size, first = version.schema[second], places(version.schema[play.size])[0.0]
        low, high = float(size["min"]), float(size["max"])
        line = []
        for spot in range(SPOTS + 1):
            line.append(self._solids(play, version, {play.size: first, second: low + (high - low) * spot / SPOTS}))
            play.done += 1
        spots = ways.aside(begin, line)
        solids = [{**solid, "second": its} for solid, its in zip(first_ways["solids"], spots, strict=True)]
        play.ways = {**first_ways, "second": second, "solids": solids}
        self._keep(play)

    def _keep(self, play: Play) -> None:
        with contextlib.suppress(MakerError):  # it plays without that too: when the disk is full, or the design is gone by now
            self._designs.keep_with(self._designs.open(play.key[0]), play.key[1], _file(play), as_json(play.ways))

    def _solids(self, play: Play, version: Version, sizes: dict[str, float]) -> list[ways.Solid]:
        rough = self._engine.rough(version.code, {**version.sizes, **sizes}, play.stopped.is_set, version.edits)
        if rough is None or play.stopped.is_set():
            raise _StoppedError
        return ways.solids(np.asarray(rough.triangles, dtype=np.float64), [(part["name"], part["triangles"]) for part in rough.parts])


class _StoppedError(Exception):
    """Somebody looks at another design now."""


def _said(version: Version, size: str, drawn: dict[float, list[ways.Solid]] | ways.Pieces, fine: list[ways.Solid]) -> dict[str, Any]:
    about = version.schema[size]
    at = stands(about, version.sizes[size])
    solids, steps = (drawn.travels(fine, at), 0) if isinstance(drawn, ways.Pieces) else (ways.travels(drawn, fine, at), len(drawn) - 1)
    return {"format": FORMAT, "size": size, "sizes": version.sizes, "round": goes_round(about), "stands": round(at, 6), "steps": steps, "solids": solids}


def _file(play: Play) -> str:
    return f"moves-{play.size}{f'+{play.second}' if play.second else ''}.json"


def _kept(version: Version, play: Play) -> dict[str, Any] | None:
    try:
        said = understood(inside(version.folder, _file(play)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return said if isinstance(said, dict) and said.get("format") == FORMAT and said.get("sizes") == version.sizes else None


def _corners(designs: Designs, design: str, version: Version) -> np.ndarray:
    return np.asarray(designs.triangles(designs.open(design), version), dtype=np.float64)

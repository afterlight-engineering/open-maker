"""While somebody moves a slider: the design with the sizes of this moment, to look at and not to keep.

The sizes come faster than anything can be drawn. So only the last ones count, and those before them are not drawn at all.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from .designs import Designs
from .engine import Drawing, Engine, never
from .engine.errors import MakerError
from .engine.geometry import size_mm
from .engine.program import given_well
from .parts import named
from .turn import may_run


def a_little_more(size: dict[str, Any], value: float) -> float:
    """A tenth of its way further, or back when it is at its end. Enough to see how the design moves with it."""

    step, low, high = float(size["step"]), float(size["min"]), float(size["max"])
    by = max(1, round((high - low) / 10 / step)) * step
    return round(value + by if value + by <= high else max(low, value - by), 4)


def slopes(engine: Engine, program: str, schema: dict[str, dict[str, Any]], sizes: dict[str, float]) -> dict[str, list[float]]:
    """How much longer, deeper and higher it gets when a size grows by 1. For the list of our own designs."""

    def measured(sizes: dict[str, float]) -> list[float]:
        shape = engine.rough(program, sizes)
        if shape is None:
            raise MakerError(500, "not_measured", "Nothing came back.")
        return size_mm(shape.triangles)

    before, said = measured(sizes), {}
    for name, size in schema.items():
        if "choices" in size or "text" in size:
            continue  # another choice or other words are another thing, not a longer one: nothing to stretch
        value = a_little_more(size, sizes[name])
        after = measured({**sizes, name: value})
        said[name] = [round((b - a) / (value - sizes[name]), 3) + 0.0 for a, b in zip(before, after, strict=True)]
    return said


class Moving:
    def __init__(self, engine: Engine, designs: Designs) -> None:
        self._engine, self._designs = engine, designs
        self._asked = 0
        self._counting = threading.Lock()
        self._finely = threading.Lock()
        self._last: tuple[tuple[str, dict[str, float]], Drawing] | None = None

    def draw(self, given: dict[str, Any]) -> dict[str, Any]:
        """The mesh, or none when newer sizes came in the meantime. ``fine``: the hand let go, so it is drawn as a version would be."""

        design = self._designs.open(given.get("design"))
        before = may_run(self._designs.version(design, given.get("number")))
        sizes = given.get("sizes")
        if not isinstance(sizes, dict) or not all(name in before.sizes and given_well(before.schema.get(name, {}), value) for name, value in sizes.items()):
            raise MakerError(422, "bad_sizes", "Give each size as a number, and each text as words.")
        with self._counting:
            self._asked += 1
            mine = self._asked

        def newer() -> bool:
            return mine != self._asked

        if given.get("fine") is True:
            try:
                drawn = self.drawn(before.code, {**before.sizes, **sizes}, newer)
            except MakerError as exc:
                if exc.code != "stopped":
                    raise
                return {"mesh": None}
            return {"mesh": named.with_bought(drawn.triangles, named.kept(drawn.parts), drawn.bought, design.title), "size_mm": size_mm(drawn.triangles)}
        shape = self._engine.rough(before.code, {**before.sizes, **sizes}, newer)
        if shape is None:
            return {"mesh": None}
        return {"mesh": named.mesh(shape.triangles, named.kept(named.divided(shape.parts, shape.triangles))), "size_mm": size_mm(shape.triangles)}

    def drawn(self, code: str, sizes: dict[str, float], stopped: Callable[[], bool] = never) -> Drawing:
        """As a version has it. The last one stays here: what somebody looks at is saved without drawing it again."""

        with self._finely:  # whoever saves while it is still being drawn waits for that one
            if self._last is None or self._last[0] != (code, sizes):
                self._last = ((code, dict(sizes)), self._engine.draw(code, sizes, stopped))
            return self._last[1]

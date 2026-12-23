"""While somebody moves a slider: the design with the sizes of this moment, to look at and not to keep.

The sizes come faster than anything can be drawn. So only the last ones count, and those before them are not drawn at all.
"""

from __future__ import annotations

import threading
from typing import Any

from .designs import Designs
from .engine import Engine
from .engine.errors import MakerError
from .engine.geometry import is_number, size_mm
from .parts import named
from .turn import may_run


class Moving:
    def __init__(self, engine: Engine, designs: Designs) -> None:
        self._engine, self._designs = engine, designs
        self._asked = 0
        self._counting = threading.Lock()

    def draw(self, given: dict[str, Any]) -> dict[str, Any]:
        """The mesh, or none when newer sizes came in the meantime."""

        before = may_run(self._designs.version(self._designs.open(given.get("design")), given.get("number")))
        sizes = given.get("sizes")
        if not isinstance(sizes, dict) or not all(name in before.sizes and is_number(value) for name, value in sizes.items()):
            raise MakerError(422, "bad_sizes", "Give each size as a number.")
        with self._counting:
            self._asked += 1
            mine = self._asked
        shape = self._engine.rough(before.code, {**before.sizes, **sizes}, lambda: mine != self._asked)
        if shape is None:
            return {"mesh": None}
        return {"mesh": named.mesh(shape.triangles, named.kept(named.divided(shape.parts, shape.triangles))), "size_mm": size_mm(shape.triangles)}

"""What supports add when the same design is sliced twice."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from .slicers.bambu import Measures
    from .slicers.settings import Presets


class Cost(TypedDict):
    seconds: int
    grams: float
    part: str


def warned(rows: Iterable[Mapping[str, str]]) -> bool:
    return any(row["id"] == "hangs" and row["status"] == "look" for row in rows)


def compare(presets: Presets, measure: Callable[[Presets], Measures], part: str) -> Cost | None:
    without = measure(presets)
    with_supports = measure(replace(presets, process={**presets.process, "enable_support": "1"}))
    if without["version"] != with_supports["version"]:
        return None
    weight = Decimal(str(with_supports["grams"])) - Decimal(str(without["grams"]))
    seconds = with_supports["seconds"] - without["seconds"]
    if seconds < 0 or weight < 0:
        return None
    return {"seconds": seconds, "grams": float(weight), "part": part}

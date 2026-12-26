"""Which size of a design moves it, and at which of its values it is drawn for that."""

from __future__ import annotations

import math
import re
from typing import Any

from .ways import SOON, STEPS

# What people call a size that a machine is moved by. The first kind goes round and round, the second to and fro.
_ROUND = re.compile(r"\b(crank|turn(s|ed)?|rotat\w*|spin\w*|wind\w*|wheel|revol\w*)\b", re.I)
_SWINGS = re.compile(r"\b(open\w*|clos\w*|fold\w*|lift\w*|swing\w*|tilt\w*|angle|slid\w*|apart|raise\w*|lever|swivel\w*)\b", re.I)
_FULL_TURN = 360


def movers(schema: dict[str, dict[str, Any]]) -> list[str]:
    """The sizes that a design may be moved by, the likeliest first."""

    def likely(name: str) -> int:
        size = schema[name]
        if "choices" in size or "text" in size:
            return 9  # a choice or a text changes what it is, and doesn't move it
        says, far = f"{name} {size['label']}".replace("_", " "), float(size["max"]) - float(size["min"])
        if far == _FULL_TURN:
            return 0 if _ROUND.search(says) else 1
        return 2 if _ROUND.search(says) or _SWINGS.search(says) else 9

    return [name for name in sorted(schema, key=likely) if likely(name) < 9]


def places(size: dict[str, Any]) -> dict[float, float]:
    """Where in the round which value is drawn, in the order of drawing: every third place first, then those between."""

    order = [0.0, SOON, *(at / STEPS for at in [*range(3, STEPS, 3), *(at for at in range(STEPS) if at % 3)])]
    return {at: value_at(size, at) for at in order}


def value_at(size: dict[str, Any], share: float) -> float:
    """A full turn goes on where it ends. Anything else swings to and fro, slowly at both ends, so its way back is its way there."""

    low, high = float(size["min"]), float(size["max"])
    if goes_round(size):
        return round(low + (high - low) * share, 6)
    return round(low + (high - low) * (1 - math.cos(2 * math.pi * share)) / 2, 6)


def stands(size: dict[str, Any], value: float) -> float:
    """Where in the round the design is with this value."""

    low, high = float(size["min"]), float(size["max"])
    share = min(1.0, max(0.0, (value - low) / (high - low))) if high > low else 0.0
    return share if goes_round(size) else math.acos(1 - 2 * share) / (2 * math.pi)


def goes_round(size: dict[str, Any]) -> bool:
    return float(size["max"]) - float(size["min"]) == _FULL_TURN

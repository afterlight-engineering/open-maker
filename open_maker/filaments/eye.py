"""How far two colours lie apart for somebody who looks at them: CIEDE2000. In RGB a green and a grey can be neighbours.

Under 2 nobody sees it. At 5 one sees it when both lie side by side. From about 10 on, people call it another colour.
"""

from __future__ import annotations

from functools import lru_cache
from math import atan2, cos, degrees, exp, hypot, radians, sin, sqrt

Lab = tuple[float, float, float]


@lru_cache(maxsize=20_000)
def lab(value: str) -> Lab:
    """``#f2d43a`` as lightness, green to red, and blue to yellow, in the light of the day."""

    red, green, blue = (_linear(int(value[at : at + 2], 16) / 255) for at in (1, 3, 5))
    x = _root((0.4124564 * red + 0.3575761 * green + 0.1804375 * blue) / 0.95047)
    y = _root(0.2126729 * red + 0.7151522 * green + 0.0721750 * blue)
    z = _root((0.0193339 * red + 0.1191920 * green + 0.9503041 * blue) / 1.08883)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def _linear(part: float) -> float:
    return part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4


def _root(part: float) -> float:
    return part ** (1 / 3) if part > 216 / 24389 else (24389 / 27 * part + 16) / 116


def apart(one: str, other: str) -> float:
    return between(lab(one), lab(other))


def between(one: Lab, other: Lab) -> float:
    """The formula as Sharma, Wu and Dalal wrote it down in 2005. The tests have their numbers."""

    (l1, a1, b1), (l2, a2, b2) = one, other
    much = ((hypot(a1, b1) + hypot(a2, b2)) / 2) ** 7
    stretch = 1.5 - 0.5 * sqrt(much / (much + 25**7))
    a1, a2 = a1 * stretch, a2 * stretch
    c1, c2 = hypot(a1, b1), hypot(a2, b2)
    h1, h2 = (degrees(atan2(b, a)) % 360 if a or b else 0.0 for a, b in ((a1, b1), (a2, b2)))
    turn = h2 - h1 if c1 * c2 else 0.0
    turn -= 360 * round(turn / 360) if abs(turn) > 180 else 0
    hue = 2 * sqrt(c1 * c2) * sin(radians(turn) / 2)
    light, full = (l1 + l2) / 2, (c1 + c2) / 2
    mean = h1 + h2 if not c1 * c2 else (h1 + h2) / 2 if abs(h1 - h2) <= 180 else ((h1 + h2 + 360) / 2 if h1 + h2 < 360 else (h1 + h2 - 360) / 2)
    t = 1 - 0.17 * cos(radians(mean - 30)) + 0.24 * cos(radians(2 * mean)) + 0.32 * cos(radians(3 * mean + 6)) - 0.2 * cos(radians(4 * mean - 63))
    of_light = 1 + 0.015 * (light - 50) ** 2 / sqrt(20 + (light - 50) ** 2)
    of_full, of_hue = 1 + 0.045 * full, 1 + 0.015 * full * t
    twist = -2 * sqrt(full**7 / (full**7 + 25**7)) * sin(radians(60 * exp(-(((mean - 275) / 25) ** 2))))
    dl, dc, dh = (l2 - l1) / of_light, (c2 - c1) / of_full, hue / of_hue
    return sqrt(max(0.0, dl * dl + dc * dc + dh * dh + twist * dc * dh))

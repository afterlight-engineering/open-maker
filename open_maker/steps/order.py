"""From which side a part comes and how far away it begins. And an order for a design whose steps nobody has written."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from ..parts import apart, rays
from ..parts.measure import Measured
from ..parts.named import Part, said_as, toward, towards, vector
from .said import Step


def ways(steps: Sequence[Step], parts: Sequence[Part], measured: Measured) -> list[str]:
    """Says from where each part comes that was left out, and gives back what a hand would run into on the ways that were not."""

    at, there, says = {part.name: one for one, part in enumerate(parts)}, list[int](), []
    for number, step in enumerate(steps, 1):
        if step["do"] == "fasten":
            continue
        for name in step["parts"] if there else ():
            wanted, opens = towards(step["from"])[0] if step["from"] else None, apart.wanted(parts[at[name]])
            free = apart.best_way(measured.how, measured.corners, at[name], there, opens if wanted is None else wanted, opens)[0]
            step["from"] = step["from"] or toward(free, 0.0)
            if wanted not in (None, free):
                says.append(f"Step {number}: “{name}” can't come from {said_as(wanted)}, because a part that is there already is in its way. From {said_as(free)} there is less in its way.")
        there += [at[name] for name in step["parts"]]
    return says


def worked_out(parts: Sequence[Part], measured: Measured) -> list[Step]:
    """It is taken apart in the mind, one part after the other, and put together the other way round. Equal parts that come from the same side go in together."""

    # What is bought is never what the rest is built on, also when it touches nothing.
    base = {one for one, step in enumerate(measured.steps) if not any(step.move) and not parts[one].bought}
    left, found = set(range(len(parts))), [(base, None)]
    while loose := left - base:
        # What carries another one waits until that is off, and so does what holds another one up.
        free = [one for one in loose if not apart.carried(parts, one) & left - {one}] or list(loose)
        free = [one for one in free if _hangs_together(left - {one}, base, measured)] or free
        ways = {one: apart.best_way(measured.how, measured.corners, one, sorted(left - {one}), apart.wanted(parts[one])) for one in free}
        # Of those that nothing holds, what is bought goes first, then the highest. So it goes in last: what is printed is put together, and then
        # the light or the charger goes into it. Unless something closes over it: then that is in its way, and it goes in before.
        first = min(free, key=lambda one: (ways[one][1], parts[one].bought is None, -measured.corners[one][..., 2].max(), one))
        equal = {one for one in free if ways[one] == ways[first] and _kind(measured, one) == _kind(measured, first)}
        found.append((equal, ways[first][0]))
        left -= equal
    return [{"do": "put", "parts": [parts[one].name for one in sorted(some)], "from": toward(way, 0.0) if way else None, "says": "", "careful": "", "needs": []} for some, way in [found[0], *found[:0:-1]]]


def _hangs_together(left: set[int], base: set[int], measured: Measured) -> bool:
    """Whether each of them is held by another one, down to what everything stands on."""

    held = set(base)
    while more := {one for pair in measured.fits for one in pair if one in left and set(pair) & held} - held:
        held |= more
    return held >= left


def _kind(measured: Measured, one: int) -> tuple[Any, ...]:
    low, high = rays.box_of(measured.corners[one])
    return len(measured.corners[one]), *(high - low).round(1).tolist()


def fitted(steps: Sequence[Step], parts: Sequence[Part], measured: Measured) -> list[Step]:
    """Steps that were written for another version. What is gone is left out, and what is new comes at the end."""

    names, there = {part.name for part in parts}, set[str]()
    found = [{**step, "parts": its} for step in steps if (its := [name for name in step["parts"] if name in names])]
    for step in found:
        there |= set(step["parts"])
    # What everything else is built on can only come from below when the rest is there already.
    more = [{**step, "parts": new, "from": step["from"] or {"down": 0.0}} for step in worked_out(parts, measured) if (new := [name for name in step["parts"] if name not in there])]
    return [*found, *more]


def placed(steps: Sequence[Step], parts: Sequence[Part], measured: Measured) -> list[dict[str, Any]]:
    """For the page: the parts by their numbers, and the place beside the design where they begin, clear of all that is there by then."""

    at, boxes, there, found = {part.name: one for one, part in enumerate(parts)}, [rays.box_of(one) for one in measured.corners], list[int](), []
    whole = np.max([high for _, high in boxes], axis=0) - np.min([low for low, _ in boxes], axis=0)
    air = float(np.clip(0.16 * np.linalg.norm(whole), 5, 40))  # as when the parts are pulled apart
    for step in steps:
        its, begins = [at[name] for name in step["parts"]], None
        if step["do"] != "fasten":
            if there and step["from"]:
                way, by = towards(step["from"])
                to = np.array(vector(way), dtype=np.float64)
                far = max(apart.until_clear(boxes[one], boxes[other], np.zeros(3), to) for one in its for other in there)
                begins = (np.round(to * round(max(by, max(far, 0) + air), 1), 3) + 0.0).tolist()
            there += its
        found.append({**step, "parts": its, "from": begins})
    return found

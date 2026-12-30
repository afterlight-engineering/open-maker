"""Small, explicit optimization domains. Never guess the objective or relax a protection."""

import re

from ..designs import Version
from ..edits import percent
from ..engine.program import params_for
from ..engine.stl import Triangle
from .edit import _results
from .intent import Request
from .planning import _AXES, _control

_NUMBER = r"[0-9]{1,5}(?:\.[0-9]{1,4})?"


def plan(text: str, before: Version, mesh: list[Triangle]) -> Request | None:
    if len(text) > 512 or not text.isascii():
        return None
    words = " ".join(text.lower().split()).removesuffix(".")
    fit = re.fullmatch(rf"fit (width|height|depth) to ({_NUMBER}) ?mm", words)
    choices = re.fullmatch(rf"minimize volume at widths ({_NUMBER}(?:, ?{_NUMBER}){{1,3}}) ?mm", words)
    if not fit and not choices:
        if words.startswith("minimize volume"):
            raise ValueError("Which two to four distinct widths should I compare in mm?")
        return None
    if before.parts:
        raise ValueError("Which single solid should be measured?")
    feature = fit[1] if fit else "width"
    key, _ = _control(before, feature)
    metric = "size_" + _AXES[feature]
    scale = percent(before.edits) / 100
    observed = _results([{"metric": metric, "min": 0}], mesh, ())[0]["measured"]
    if fit:
        target = float(fit[2])
        if target <= 0 or abs(target - observed) < 1e-5:
            raise ValueError(f"The current {feature} is {observed:g} mm. What different positive size should I use?")
        initial = target / scale
        if initial == before.sizes[key]:
            initial = initial + (target - observed) / scale
        return Request(
            {key: initial}, [{"metric": metric, "min": target, "max": target}], source="measured fit", fit=True, origin=observed
        )
    if not choices:
        return None
    values = tuple(map(float, choices[1].split(",")))
    if len(set(values)) != len(values) or min(values) <= 0 or scale != 1 or abs(before.sizes[key] - observed) > 1e-5:
        raise ValueError("Which distinct positive widths should I try on an unscaled solid with a direct width control?")
    for value in values:
        params_for(before.schema, {**before.sizes, key: value})
    return Request(
        {key: values[0]}, [{"metric": metric, "min": values[0], "max": values[0]}], source="minimum mesh volume", widths=values
    )

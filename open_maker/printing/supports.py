"""How much time and filament supports add on this physical plate."""

from decimal import Decimal
from typing import Any


def compare(before: dict[str, Any], after: dict[str, Any], part: str) -> dict[str, Any] | None:
    if before["version"] != after["version"] or before.get("profile") != after.get("profile"):
        return None
    weight = Decimal(str(after["grams"])) - Decimal(str(before["grams"]))
    return {"seconds": after["seconds"] - before["seconds"], "grams": float(weight), "part": part}

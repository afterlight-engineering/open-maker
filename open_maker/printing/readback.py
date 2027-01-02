"""Compare the requested process with what a native slicer actually exported."""

import math
import re
from itertools import pairwise
from typing import Any

from ..engine.errors import MakerError
from . import toolpaths

_FIELDS = ("layer_height", "wall_loops", "sparse_infill_density")
_SETTING = re.compile(rb";\s*(layer_height|wall_loops|sparse_infill_density|raft_layers|spiral_mode|enable_support)\s*=\s*(.*)")
_NUMBER = re.compile(rb"(?:[0-9]{1,4}(?:\.[0-9]{1,8})?|\.[0-9]{1,8})")
_FEATURE = re.compile(rb";\s*(?:TYPE|FEATURE):\s*(.*)")
_HEIGHT = re.compile(rb";\s*(?:Z_HEIGHT|Z):\s*(.*)")


def _settings(config: dict[str, bytes]) -> dict[str, float]:
    result = {}
    for key in _FIELDS:
        raw = config.get(key, b"")
        if key == "sparse_infill_density":
            raw = raw.removesuffix(b"%")
        if _NUMBER.fullmatch(raw):
            value = float(raw)
            if key == "layer_height" or value.is_integer():
                result[key] = value if key == "layer_height" else int(value)
    return result


def _deposits(position: toolpaths.Plot, move: bytes) -> bool | None:
    """Follow the preview's coordinate and extrusion modes, including absolute E resets."""
    if move in (b"G90", b"G91"):
        position.relative = position.relative_e = move == b"G91"
    elif move in (b"M82", b"M83"):
        position.relative_e = move == b"M83"
    elif move == b"G20":
        return None
    elif motion := toolpaths.MOTION.match(text := move.decode("ascii", "replace")):
        words = {key: float(value) for key, value in toolpaths.WORD.findall(text[motion.end():])}
        if any(abs(value) > 1_000_000 for value in words.values()):
            return None
        start = position.xyz
        delta = words.get("E", 0) - (0 if position.relative_e else position.e)
        try:
            position.move(motion[1], words)
        except MakerError:
            return None
        return (motion[1] in ("G1", "G2", "G3") and "E" in words and delta > 0
                and (start[:2] != position.xyz[:2] or "I" in words or "J" in words))
    return False


def check(data: bytes, name: str, summary: dict[str, Any]) -> dict[str, Any]:
    """A file that is too large for that stays what it is: one that was sliced well, and only isn't compared."""
    try:
        return _check(data, name, summary)
    except MakerError as exc:
        if exc.code != "preview_size":
            raise
        return {"status": "incomplete", "issues": ["too_large"], "settings": {}, "layers": summary["layers"], "extruding_layers": 0}


def _check(data: bytes, name: str, summary: dict[str, Any]) -> dict[str, Any]:
    """Read the whole plate for CRC. Retain only numeric settings and one deposition height per layer."""
    config: dict[str, bytes] = {}
    in_block = finished = uncertain = False
    layers = extruding = 0
    heights: list[float] = []
    # A Plot without a layer tracks coordinates and E resets without allocating preview paths.
    position = toolpaths.Plot()
    deposited = support = False
    support_layers = last_support = 0
    with toolpaths.plate(data, name) as (stream, _):
        while raw := stream.readline(toolpaths.MAX_LINE + 1):
            if len(raw) > toolpaths.MAX_LINE:
                uncertain = True
                continue
            line = raw.strip()
            if line == b"; CONFIG_BLOCK_START":
                in_block = True
            elif line == b"; CONFIG_BLOCK_END":
                in_block = False
            elif in_block:
                if match := _SETTING.fullmatch(line):
                    key = match[1].decode("ascii")
                    config[key] = match[2] if key not in config and len(match[2]) <= 16 else b""
            elif line in (b"; MACHINE_END_GCODE_START", b"; EXECUTABLE_BLOCK_END"):
                finished = True
            elif finished:
                continue
            elif marker := _HEIGHT.fullmatch(line):
                layers += 1
                deposited = support = False
                if not _NUMBER.fullmatch(marker[1]) or layers > toolpaths.MAX_LAYERS:
                    uncertain = True
            elif feature := _FEATURE.fullmatch(line):
                support = feature[1].lower() in (b"support", b"support interface", b"support material", b"support material interface")
            elif line.startswith((b"G", b"M")):
                moving = _deposits(position, line.partition(b";")[0].strip())
                if moving is None:
                    uncertain = True
                if moving and support and layers > last_support:
                    support_layers += 1
                    last_support = layers
                if moving and layers and not deposited:
                    deposited = True
                    extruding += 1
                    if layers <= toolpaths.MAX_LAYERS:
                        heights.append(round(position.xyz[2], 5))

    settings = _settings(config) if not in_block else {}
    requested = summary.get("process", {})
    different = [key for key in _FIELDS if key in settings and key in requested and settings[key] != requested[key]]
    missing = []
    if any(key not in settings or key not in requested for key in _FIELDS):
        missing.append("settings_missing")
    if not layers:
        missing.append("layers_missing")
    elif layers != summary["layers"]:
        different.append("layer_count")
    if not extruding or extruding != layers:
        missing.append("extrusion_missing")

    measured: dict[str, float] = {}
    if "supports" in summary:
        enabled = config.get("enable_support") if not in_block else None
        if enabled not in (b"0", b"1"):
            missing.append("support_setting_missing")
        elif (enabled == b"1") != summary["supports"]:
            different.append("enable_support")
        if not uncertain and layers:
            measured["support_layers"] = support_layers
            if summary["supports"] and not support_layers:
                missing.append("support_paths_missing")
            elif not summary["supports"] and support_layers:
                different.append("unexpected_support")
        elif summary["supports"]:
            missing.append("support_paths_unknown")
    if heights and heights[0] > 0 and not uncertain and len(heights) == layers:
        measured["first_layer_mm"] = heights[0]
    # A different first layer is normal. Rafts, support and adaptive layers need not have a fixed step.
    steps = {round(b - a, 5) for a, b in pairwise(heights)}
    if ("first_layer_mm" not in measured or len(steps) != 1 or min(steps) <= 0
            or any(config.get(key, b"0") != b"0" for key in ("raft_layers", "spiral_mode"))):
        missing.append("spacing_unknown")
    else:
        step = steps.pop()
        measured["layer_step_mm"] = step
        if "layer_height" in requested and not math.isclose(step, requested["layer_height"], abs_tol=0.0001):
            different.append("layer_spacing")
    return {"status": "mismatch" if different else "incomplete" if missing else "match",
            "settings": settings, "layers": layers, "extruding_layers": extruding, **measured, "issues": different + missing}

"""What an AI says about its models: their names with the version, what they are for, and how hard each one can think.

Nothing here is a list of ours. A model that came out this morning is offered as soon as its makers' own program knows it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

MOST = 300


@dataclass(frozen=True)
class How:
    """With which model, and how hard it thinks. Empty is as its makers set it, or the person there."""

    model: str = ""
    thinking: str = ""


def model(id_: str, name: str, about: str = "", *, older: bool = False, thinking: Iterable[str] = ()) -> dict[str, Any]:
    """One of them. The first of a list has no ``id``: it is the one that works when none is chosen."""

    return {"id": id_, "name": name[:120], "about": about[:200], "older": older, "thinking": [str(level) for level in thinking]}


def from_claude_code(said: str) -> list[dict[str, Any]]:
    """Its opening answer. There is much more in it, about the account too, and none of that is looked at."""

    for line in said.splitlines():
        try:
            answer = json.loads(line)
            if answer["type"] != "control_response":
                continue
            rows = answer["response"]["response"]["models"]
            usual = next((row for row in rows if row["value"] == "default"), {})
            names = {row["resolvedModel"]: row["displayName"] for row in reversed(rows) if row["value"] != "default"}
            first = model("", names.get(usual.get("resolvedModel"), ""), thinking=usual.get("supportedEffortLevels") or ())
            others = (model(row["value"], row["displayName"], row.get("description", ""), older=bool(row.get("overflow")), thinking=row.get("supportedEffortLevels") or ()) for row in rows if row["value"] != "default")
            return [first, *others][:MOST]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return []


def from_codex(said: str) -> list[dict[str, Any]]:
    """What ``codex debug models`` prints, the makers' first one on top."""

    try:
        rows = [row for row in json.loads(said)["models"] if row.get("visibility") == "list"]
        found = [model(row["slug"], row["display_name"], row.get("description") or "", older="legacy" in (row.get("description") or "").lower(), thinking=[level["effort"] for level in row.get("supported_reasoning_levels") or ()]) for row in rows]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []
    return [{**found[0], "id": ""}, *found][:MOST] if found else []  # Open Maker takes the first one then, and says so to Codex


def from_agent(usual: str, offered: dict[str, str], levels: Iterable[str]) -> list[dict[str, Any]]:
    """What an agent offers over the Agent Client Protocol. Some fix how hard a model thinks in its value: then that stands beside
    the name, and there is no step to choose."""

    steps = list(levels)
    found = [model(value, readable(name), _fixed(value), thinking=steps) for value, name in offered.items()]
    first = next((one for one in found if one["id"] == usual), None) or model("", "", thinking=steps)
    return [{**first, "id": ""}, *found][:MOST]


def readable(name: str) -> str:
    """``claude-opus-5-6`` as people write it. A name that is one already stays as it is."""

    if not re.fullmatch(r"[a-z][a-z0-9.]*(-[a-z0-9.]+)+", name):
        return name
    words = re.sub(r"(?<=\d)-(?=\d)", ".", name).split("-")
    return " ".join(word.upper() if word in ("gpt", "glm", "ai") else word if word[0].isdigit() else word.capitalize() for word in words)


def _fixed(value: str) -> str:
    how = dict(part.split("=", 1) for part in value.partition("[")[2].rstrip("]").split(",") if "=" in part)
    level = next((how[name] for name in ("reasoning_effort", "effort", "reasoning") if name in how), "")
    says = [f"{ {'xhigh': 'Very high'}.get(level, level.capitalize()) } thinking" if level else "", "fast" if how.get("fast") == "true" else ""]
    return ", ".join(part for part in says if part).capitalize()


def usual_level(levels: Iterable[str]) -> str:
    """How hard it thinks when nobody chose: in the middle, which is what their makers recommend for most work."""

    steps = list(levels)
    return "medium" if "medium" in steps else steps[len(steps) // 2] if steps else ""


def from_openai(rows: Iterable[Any]) -> list[dict[str, Any]]:
    """Those that an OpenAI-compatible address lists itself. Many write their own names, so they are kept; the first is the one that works when none is chosen."""

    found, seen = [], set()
    for row in rows:
        if isinstance(row, dict) and isinstance(id_ := row.get("id"), str) and id_ and len(id_) <= 400 and id_ not in seen:  # one line at most, like what one can type in
            seen.add(id_)
            found.append(model(id_, readable(id_)))
    return [{**found[0], "id": ""}, *found][:MOST] if found else []


def from_anthropic(rows: Iterable[Any], usual: str) -> list[dict[str, Any]]:
    """Those of its list that think the way Open Maker asks for, and see pictures. The newest come first there."""

    found = []
    for row in rows:
        can = row.capabilities
        if can and can.image_input.supported and can.effort.supported and can.thinking.types.adaptive.supported:
            levels = [level for level in ("low", "medium", "high", "xhigh", "max") if getattr(getattr(can.effort, level, None), "supported", False)]
            more: dict[str, Any] = {name: value[:200] for name in ("about", "maker", "good_for", "pot", "sign") if isinstance(value := getattr(row, name, None), str) and value}  # only where somebody stands before it who offers others, too
            if type(takes := getattr(row, "takes", None)) is int and takes > 0:
                more["takes"] = takes
            found.append({**model(row.id, row.display_name, thinking=levels), **more})
    first = next((one for one in found if one["id"] == usual), None)
    return [{**first, "id": ""}, *found][:MOST] if first else found[:MOST]


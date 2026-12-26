"""The one tool that an AI has for the steps."""

from __future__ import annotations

from typing import Any

from ..designs import Design, Designs, Version
from ..engine.errors import MakerError
from ..parts.measure import measured
from ..parts.named import WAYS, of
from .kept import keep
from .order import ways
from .said import DOES, MOST, MOST_NEEDS, read

TOOL: dict[str, Any] = {
    "name": "steps",
    "description": "Say how a hand puts the shown version together, when it has several named parts. The person sees each step move in 3D, with your sentence beside it, and a list of all that they need. Give all steps, in the order in which they are done: every printed part comes in exactly one of them. The first step is what the rest is built on. A bought part, like a light, may have a step of its own, so that the person sees it go in; leave it out and it goes in where its shape says.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["steps"],
        "properties": {
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": MOST,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["do", "parts", "says"],
                    "properties": {
                        "do": {"enum": list(DOES), "description": "With screw the part itself turns. With fasten no part moves: something bought, such as a screw, holds parts that are there already."},
                        "parts": {"type": "array", "minItems": 1, "items": {"type": "string"}, "description": "The part, by its name. Several only if they are alike and go in together."},
                        "from": {"type": "object", "additionalProperties": {"anyOf": [{"type": "number"}, {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}]}, "description": f"From where it comes, with millimetres: {{\"up\": 40}}. One of {', '.join(WAYS)}, as the design is drawn. A part that goes in slanted, as its program's opens says: {{\"along\": [x, y, z], \"by\": 40}}. Its way has to be free by then. Not for the first step, and not with fasten."},
                        "says": {"type": "string", "description": "One short sentence in their language, as you would say it beside them: “Slide the shaft into the foot until it stops.”"},
                        "careful": {"type": "string", "description": "Only where something is easily done wrong: one short sentence on how to tell that it is right."},
                        "needs": {
                            "type": "array",
                            "maxItems": MOST_NEEDS,
                            "description": "What this step uses up or what it takes: screws, nuts, magnets, lights, glue, tools. The numbers of all steps are added up, so name a tube of glue only once.",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": ["what"],
                                "properties": {"what": {"type": "string", "description": "One of it: Screw."}, "size": {"type": "string", "description": "So that one can buy it: M3 × 12, countersunk."}, "number": {"type": "integer", "minimum": 1}, "tool": {"type": "boolean", "description": "true for a tool, which is there again afterwards."}},
                            },
                        },
                    },
                },
            }
        },
    },
}  # fmt: skip


def use(designs: Designs, design: Design, version: Version, given: dict[str, Any]) -> str:
    """What the AI is told. The steps are kept, also when a hand would run into something: then it may send them again."""

    parts = of(version.posed, designs.triangles(design, version)) if version.parts else ()
    if not parts:
        raise MakerError(422, "no_parts", "This design is in one part, so there is nothing to put together. What they need to buy for it belongs into your answer.")
    bought = version.bought_parts()
    steps = read(given.get("steps"), [part.name for part in parts], [part.name for part in bought])
    in_the_way = ways(steps, [*parts, *bought], measured(design.id, version.number, parts, bought))
    keep(designs, design, version.number, steps)
    if in_the_way:
        return f"Kept, but look at this and send all steps once more: {' '.join(in_the_way)}"
    return f"The person sees these {len(steps)} steps when they press “Put it together”, with the list of what they need."

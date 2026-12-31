"""One message to the AI and everything that comes of it: what it may do here, and what the page is told meanwhile.

Whichever AI answers, it gets the same tools and no others from Open Maker. They reach this one design, and what the
person brought into it, and nothing else on the computer. Open Maker itself keeps the limits, whatever the AI was told: after
a question it has to stop, and after three failed attempts in a row it gets one last one, for the plainest shape that does the job.
"""

from __future__ import annotations

import base64
import json
import queue
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, ClassVar

from . import brought, hosted, lighter
from .designs import Design, Designs, Version
from .edits import Edit, data, for_the_ai, why
from .edits import percent as size_of
from .engine import MEMORY_BYTES, Engine, requirements
from .engine.errors import MakerError
from .engine.geometry import is_number
from .engine.program import source, submitted, validate_source
from .filaments import tool as filament_tool
from .filaments.filament import name_of
from .filaments.shelf import Filaments
from .parts import named
from .parts import turn as parts
from .plugins import Plugins
from .printers import printer
from .printers import tool as printer_tool
from .printing import prepare
from .scene import says as scenes
from .spot import Picture, Spot
from .steps import tool as steps_tool
from .words import without_halves

MAX_FAILURES = 3
MAX_QUESTIONS = 5
MAX_SLOW, HURRIES = 2, 180.0  # drawings that take too long, and seconds after which none begins any more once one of them has
MAX_DRAWINGS = 6  # for one message. The person waits, and gets the last one
BY_HAND = "Program changed by hand"
# It stands where an AI reads last before it answers. In the instructions alone it was forgotten.
ONE_SENTENCE = "One sentence of at most 25 words: what is different now, with the numbers. A second one only if they have to measure or do something before they print."

Event = tuple[str, dict[str, Any]]
OVER = object()

TOOLS: list[dict[str, Any]] = [
    {
        "name": "ask",
        "description": "Ask the person for what only they can know, such as the size of the thing it has to hold. Your turn ends with it: write nothing after it.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["questions"],
            "properties": {
                "questions": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": MAX_QUESTIONS,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["question"],
                        "properties": {
                            "question": {"type": "string", "description": "One plain question."},
                            "unit": {"type": "string", "description": "mm, if it is a length."},
                            "suggestion": {"type": "string", "description": "The answer you would give if they don't know."},
                            "why": {"type": "string", "description": "A few words on why it matters."},
                        },
                    },
                }
            },
        },
    },
    {
        "name": "draw",
        "description": "Draw the design from a whole program with PARAMS and build(p). Gives a new version with its size, or what went wrong and in which line.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["title", "program", "change", "colour"],
            "properties": {
                "title": {"type": "string", "description": "The name of the design as it is after this drawing, in two to six words, so rich that its owner finds it again among fifty: “Empire State Building planter”, not “Planter” and not “House planter” any more. While it is still the same thing, give the name it has, word for word."},
                "program": {"type": "string", "description": "The whole program."},
                "optimise": {"type": "integer", "description": "Only when invited by draw or resize. The version number to rebuild once using less memory, with every feature and slider unchanged."},
                "change": {"type": "string", "description": "What is new in this version, in eight words or fewer, with its number: “Cup 12 mm taller”."},
                "next": {"type": "array", "maxItems": 3, "items": {"type": "string"}, "description": "Up to three changes that the person might want next, each as they would say it, in two to five words. Only what fits this very thing: “A handle for the cup”, never “Make it better”."},
                "colour": filament_tool.COLOUR,
                "part_colours": filament_tool.PARTS,
            },
        },
    },
    {
        "name": "resize",
        "description": "Draw the shown version again with other values for some of its PARAMS.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["sizes"],
            "properties": {"sizes": {"type": "object", "additionalProperties": {"type": "number"}, "description": "Name and new value, only for those that change."}},
        },
    },
    {
        "name": "look",
        "description": "See the shown version from several sides, as a picture. One with several parts is shown put together and pulled apart. Pass views=\"orthographic\" for straight-on front, top, right and bottom views when checking a technical drawing.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "views": {
                    "type": "string",
                    "enum": ["sides", "orthographic"],
                    "description": "How to look at it. Omit for the usual sides, or pass “orthographic” for straight-on front, top, right and bottom views.",
                }
            },
        },
    },
    {
        "name": "check",
        "description": "Check printability and assembly fit. Optionally give requirements for overall or named-part dimensions, vertical openings at a fixed x and y in the saved pose, or total part count. Returns print rows alone, or a report including independent mesh measurements when requirements are given.",
        "input_schema": {"type": "object", "additionalProperties": False, "properties": {
            "requirements": requirements.SCHEMA,
            "protect": {"type": "boolean", "description": "If all the supplied requirements pass, enforce them on later drawings in this message. Use only for explicit limits that must stay unchanged."},
        }},
    },
    {
        "name": "read_plugin",
        "description": "Read a page of a plugin that the person has installed. Without a page it says which pages the plugin has.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["plugin"],
            "properties": {"plugin": {"type": "string"}, "page": {"type": "string"}},
        },
    },
    *brought.TOOLS,
    filament_tool.TOOL,
    printer_tool.TOOL,
    prepare.TOOL,
    scenes.TOOL,
    steps_tool.TOOL,
]


@dataclass(frozen=True)
class Answer:
    """What the AI is told about its tool call."""

    text: str
    failed: bool = False
    picture: Picture | None = None


@dataclass
class Turn:
    system_prompt: ClassVar[str] = ""
    tools: Sequence[dict[str, Any]] = field(default=tuple(TOOLS), init=False, repr=False)

    engine: Engine
    designs: Designs
    design: Design
    plugins: Plugins
    message: str
    spot: Spot | None = None
    along: brought.Along | None = None  # files, folders and designs that the person added
    events: queue.SimpleQueue[Any] = field(default_factory=queue.SimpleQueue)
    said: list[str] = field(default_factory=list)
    lines: list[dict[str, Any]] = field(default_factory=list)
    made: list[int] = field(default_factory=list)
    questions: list[dict[str, str]] = field(default_factory=list)
    next: list[str] = field(default_factory=list)  # what the AI thinks the person might want after this
    seconds: int = 0  # how long it took, once it is over
    advice_account: bytes | None = field(default=None, repr=False, kw_only=True)  # checked again when the provider reads its own settings
    watched: bool = True  # somebody sits in front of it and can answer
    trouble: str | None = None
    failures: int = 0
    optimise: tuple[int, int] | None = None  # version offered for a lighter rebuild and its worker memory
    tried_lighter: bool = False
    retry_sizes: dict[str, float] | None = None
    protected: list[dict[str, Any]] = field(default_factory=list, init=False)
    slow: int = 0  # drawings that took too long
    recoloured: set[str | None] = field(default_factory=set)  # the parts for which the colour that they asked for in this message is there, and None for the design
    over: str | None = None  # why no further tool runs in this turn
    by: str = ""  # which model answers, where somebody says it (hosted.py)
    model: str = ""  # and its name
    kind: str = ""  # of thing, as they call it
    note: str = ""  # and why it isn't the chosen one
    credits: int = 0  # how many it took, where somebody counts them
    after: str = ""  # one line below the finished design, when another model goes on from here
    number: str = field(default_factory=lambda: secrets.token_urlsafe(9))  # its name for whoever counts
    asks: dict[str, queue.SimpleQueue[str | None]] = field(default_factory=dict)  # permissions that wait for the person
    before: dict[str, Any] | None = None  # the answer in the talk that this one goes on with, because the agent had only thought for long

    def __post_init__(self) -> None:
        if not self.watched or hosted.on():
            self.tools = tuple(tool for tool in self.tools if tool not in (printer_tool.TOOL, prepare.TOOL))
        self._stopped = threading.Event()
        self._half = ""
        self._begun = time.monotonic()
        self.waits: dict[str, Any] | None = None  # the permission that the person is asked for right now
        self._writing = threading.Lock()
        self._on_stop: list[Callable[[], None]] = []
        self._one_by_one = threading.Lock()

    # What the page is told

    def tell(self, kind: str, **what: Any) -> None:
        self.events.put((kind, what))

    def text(self, piece: str) -> None:
        piece, self._half = self._half + piece, ""
        if "\ud800" <= piece[-1:] <= "\udbff":  # the first half of a smiley: the other one comes with the next piece
            piece, self._half = piece[:-1], piece[-1]
        piece = without_halves(piece)
        if piece and not self.questions:  # after its questions there is nothing left to say
            self.said.append(piece)
            self.tell("text", piece=piece)

    def _before(self) -> dict[str, Any]:
        """What the last answer in this design has said about its model."""

        if self.by:
            return {"by": self.by, "kind": self.kind}
        return next((one for one in reversed(self.designs.talk(self.design)) if one.get("by")), {})

    def tells_whoever_counts(self, name: str) -> dict[str, str]:
        """For the headers (hosted.py). ``name``: under which this message stands there."""

        before = self._before()
        known = {f"Open-Maker-{one.capitalize()}": value for one in ("by", "kind") if isinstance(value := before.get(one), str) and value.isascii() and value.isprintable() and value}
        return {f"Open-Maker-{name}": self.number, **known}

    def answers(self, by: str, name: str, line: str, kind: str) -> None:
        """Another model may go on for the chosen one. The person reads that once: below the design before, or now above this answer."""

        before = self._before()
        if name and name != self.model:
            self.tell("model", name=name)
        self.by, self.model, self.kind = by, name, kind or str(before.get("kind") or "")
        if line and by != before.get("by") and not before.get("after"):
            self.note = line
            self.tell("note", says=line)

    def ends_with(self, line: str, credits_: int) -> None:
        if credits_:
            self.credits = credits_
            self.tell("credits", number=credits_)
        if line:
            self.after = line
            self.tell("after", says=line)

    def fail(self, message: str) -> None:
        self.trouble = message
        self.tell("trouble", message=message)

    def so_far(self) -> list[dict[str, Any]]:
        """The message and what came of it until now, the way the talk keeps it."""

        answer = {"who": "ai", "text": "".join(self.said).strip(), "lines": list(self.lines), "versions": list(self.made), "questions": self.questions, "next": self.next, "seconds": self.seconds or round(time.monotonic() - self._begun), **({"by": self.by} if self.by else {}), **({"model": self.model} if self.model else {}), **{name: value for name, value in (("kind", self.kind), ("note", self.note), ("credits", self.credits), ("after", self.after)) if value}}
        if self.before:
            kept = self.before
            return [{**kept, **answer, "text": kept.get("text") or answer["text"], **{what: [*(kept.get(what) or []), *answer[what]] for what in ("lines", "versions")}, "next": self.next or kept.get("next") or [], "seconds": (kept.get("seconds") or 0) + answer["seconds"]}]
        return [{"who": "you", "text": self.message, **({"files": [item.card() for item in self.along.new]} if self.along and self.along.new else {})}, answer]

    def line(self, says: str, status: str, links: Iterable[str] | None = None, asks: str = "") -> None:
        """``links`` make it one about the web (ai/looking_up.py). It comes once before it happens, and once more with what came back.
        ``asks``: what the AI wants to know from a page."""

        if links is not None:
            self.designs.meets_the_web(self.design)
        said = {"says": says, "status": status, **({"links": list(links)} if links is not None else {}), **({"asks": asks} if asks else {})}
        with self._writing:  # what an AI asks comes beside its other tools
            if self.lines and self.lines[-1]["status"] == "now":
                self.lines.pop()
            self.lines = [*(line for line in self.lines if links is None or (line["says"], line.get("asks", "")) != (says, asks)), said]
            self.tell("line", **said)

    # Stopping

    @property
    def stopped(self) -> bool:
        return self._stopped.is_set()

    def stop(self) -> None:
        self._stopped.set()
        for waiting in list(self.asks.values()):
            waiting.put(None)
        for call in self._on_stop:
            call()

    def sleep(self, seconds: float) -> None:
        """Until then, or until somebody presses Stop."""

        self._stopped.wait(seconds)

    def on_stop(self, call: Callable[[], None]) -> None:
        self._on_stop.append(call)
        if self.stopped:
            call()

    # The conversation that this AI keeps on its own side

    def session(self, ai: str) -> str | None:
        return self.design.sessions.get(ai)

    def goes_on(self, ai: str, session: str | None) -> None:
        self.designs.goes_on(self.design, ai, session)

    # Asking the person whether an agent may do something of its own

    def may(self, wants: str, options: list[dict[str, str]], seconds: float = 300, why: str = "") -> str | None:
        """The id of the option that the person pressed, or ``None`` when they did not. ``why``: a sentence to put before it."""

        if not self.watched:
            return None
        number, waiting = secrets.token_urlsafe(9), queue.SimpleQueue()  # never one that was there before: a late answer must not count for another question
        self.asks[number] = waiting
        self.waits = {"id": number, "wants": wants, "options": options, **({"why": why} if why else {})}
        self.tell("permission", **self.waits)
        try:
            return None if self.stopped else waiting.get(timeout=seconds)
        except queue.Empty:
            return None
        finally:
            self.asks.pop(number, None)
            self.waits = None
            self.tell("permission_over", id=number)

    def answer(self, number: Any, option: Any) -> None:
        waiting = self.asks.get(number) if isinstance(number, str) else None
        if waiting is None:
            raise MakerError(404, "not_asked", "Nobody is waiting for this answer any more.")
        waiting.put(option if isinstance(option, str) else None)

    # The tools

    def use(self, name: Any, given: Any) -> Answer:
        given = without_halves(given)
        with self._one_by_one:  # an agent may call two at once, but there is one design
            if self.stopped:
                return Answer("Not done: the person pressed Stop.", failed=True)
            if self.over:
                return Answer(self.over, failed=True)
            tool = {"ask": self._ask, "draw": self._draw, "resize": self._resize, "look": self._look, "check": self._check, "read_plugin": self._read_plugin, "filaments": self._filaments, "in_use": self._in_use, "steps": self._steps}.get(name)
            if name == "prepare" and prepare.TOOL in self.tools and isinstance(given, dict):
                try:
                    version = self._shown()
                    request = prepare.validate(given)
                except MakerError as exc:
                    return Answer(str(exc), failed=True)
                self.line(f"Requested: {request}", "done")
                self.tell("prepare", design=self.design.id, number=version.number, edit=given)
                if "slice" in given:
                    return Answer("Requested a local slice for review. Prepare checks the settings first. Do not claim it finished. Nothing prints.")
                return Answer("Sent to Prepare for review. The page checks whether it fits. Don't claim it was applied. Nothing sliced or printed.")
            if name == "printer" and printer_tool.TOOL in self.tools and isinstance(given, dict):
                return self._printer(given)
            if name in ("list_files", "read_file") and isinstance(given, dict):
                return self._files(name, given)
            if tool is None or not isinstance(given, dict):
                return Answer("Open Maker has no such tool.", failed=True)
            try:
                return tool(given)
            except MakerError as exc:
                return self._went_wrong(exc)

    def _went_wrong(self, exc: MakerError) -> Answer:
        if exc.code == "nothing_drawn":  # asked together with a drawing that failed. That one has counted, and this is no failure of its own
            return Answer(str(exc), failed=True)
        fields = " ".join(f"{name}: {problem}" for name, problem in (exc.fields or {}).items())
        says = " ".join(part for part in (str(exc), fields, exc.traceback) if part)
        if exc.code == "too_slow":
            return self._took_too_long(says)
        if exc.code == "drawing_memory":
            self.line("The drawing reached its memory limit", "failed")
            says = (
                "The drawing ran out of memory. Use draw with a different construction, keeping the requested "
                "dimensions, features and sliders. Prefer simple solids, shorter smooth curves and direct walls "
                "over dense lofts and repeated cuts. Do not repeat the failed construction."
            )
        else:
            self.line(str(exc), "failed")
        self.failures += 1
        if self.failures == MAX_FAILURES:  # somebody waits, and a plain one that they can change is better than none
            says += " That was the third failure in a row. You have one last attempt: draw the plainest version that does the job, without letters, grooves, patterns and fine edges. Then say what you left out."
        elif self.failures > MAX_FAILURES:
            self.over = "Not done: four attempts in a row failed. Tell the person what does not work and what you would try."
            says += " That was the last attempt, so no further tool runs now. Tell the person what does not work and what you would try instead."
        return Answer(says, failed=True)

    def _took_too_long(self, says: str) -> Answer:
        """Nobody waits for many minutes and gets nothing. So the second time it has to be plain, and then it ends."""

        self.line("That was too much for one drawing. Making it simpler", "failed")
        self.failures, self.slow = self.failures + 1, self.slow + 1
        if self.slow == MAX_SLOW:
            says += " That was the second time. You have one last attempt: a few clear shapes and nothing else. Or tell the person plainly that this can't be drawn here, and what can."
        elif self.slow > MAX_SLOW:
            self.over = "Not done: three drawings took too long. Tell the person plainly that this can't be drawn here, and what can."
            says += " That was the last attempt, so no further tool runs now. Tell the person plainly that this can't be drawn here, and what can."
        return Answer(says, failed=True)

    def _ask(self, given: dict[str, Any]) -> Answer:
        raw = given.get("questions")
        questions = []
        for one in raw if isinstance(raw, list) else []:
            if isinstance(one, dict) and isinstance(one.get("question"), str) and one["question"].strip():
                questions.append({key: str(one[key]).strip()[:300] for key in ("question", "unit", "suggestion", "why") if isinstance(one.get(key), (str, int, float)) and str(one[key]).strip()})
        if not questions:
            raise MakerError(422, "no_question", "Give at least one question.")
        self.questions = questions[:MAX_QUESTIONS]
        self.tell("questions", questions=self.questions)
        self.over = "Not done: the person has not answered your questions yet. End your turn now."
        return Answer("The person sees your questions now. Their answers come as the next message. End your turn here, without another word.")

    def _shown(self) -> Version:
        if not self.design.shown:
            raise MakerError(409, "nothing_drawn", "Nothing has been drawn yet. Use draw first.")
        return self.designs.version(self.design, self.design.shown)

    def _draw(self, given: dict[str, Any]) -> Answer:
        change = given["change"] if isinstance(given.get("change"), str) else ""
        title = given["title"] if isinstance(given.get("title"), str) else ""
        if "optimise" in given:
            number = given["optimise"]
            if (
                self.tried_lighter or not self.optimise or type(number) is not int
                or number != self.optimise[0] or number != self.design.shown
            ):
                return Answer("Only use optimise once for the offered version while it is still shown.", failed=True)
            self.tried_lighter = True
            return self._new_version(given.get("program"), self._shown().sizes, "Reduced drawing memory", "", rebuild=True)
        ideas = given.get("next") if isinstance(given.get("next"), list) else []
        self.next = [" ".join(idea.split())[:60] for idea in ideas if isinstance(idea, str) and idea.strip()][:3]
        program = submitted(given.get("program"))
        sizes = set_by_hand(self._shown(), program) if self.design.shown else None
        if sizes and self.retry_sizes:
            sizes.update({name: value for name, value in self.retry_sizes.items() if name in sizes})
        return self._new_version(program, sizes, change, title, given.get("colour"), given.get("part_colours"))

    def _resize(self, given: dict[str, Any]) -> Answer:
        before = self._shown()
        sizes = given.get("sizes")
        if not isinstance(sizes, dict) or not sizes or not all(name in before.sizes and is_number(value) for name, value in sizes.items()):
            raise MakerError(422, "bad_sizes", f"Name one or more of these sizes, each with a number: {', '.join(before.sizes)}.")
        return self._new_version(may_run(before).code, {**before.sizes, **{name: float(value) for name, value in sizes.items()}}, changed(before, sizes), "")

    def _new_version(self, code: Any, sizes: dict[str, float] | None, change: str, title: str, colour: Any = None, part_colours: Any = None, *, rebuild: bool = False) -> Answer:
        if len(self.made) >= MAX_DRAWINGS:
            self.over = "Not done: there were enough drawings for this message. Tell the person where it stands."
            return Answer(self.over, failed=True)
        if self.slow and time.monotonic() - self._begun > HURRIES:
            self.over = "Not done: this message has taken long enough. Tell the person where it stands, what can't be drawn here, and what can."
            return Answer(self.over, failed=True)
        self.line("Reducing drawing memory" if rebuild else "Drawing", "now")
        start = time.monotonic()
        before = self._shown() if self.design.shown else None
        try:
            if rebuild:
                code = submitted(code)
            if before and self.design.locked:
                schema = validate_source(source(code))
                sizes = dict(sizes or {})
                for key, value in self.design.pinned(before).items():
                    if key not in schema or schema[key].get("kind", "length") != before.schema[key].get("kind", "length") or sizes.get(key, value) != value:
                        raise MakerError(422, "locked_size", f"Keep the locked slider {key} at {value:g} with the same kind.")
                    sizes[key] = value
            drawn = self.engine.draw(code, sizes, lambda: self.stopped, before.edits if before else ())
        except MakerError as exc:
            if not rebuild and exc.code == "drawing_memory":
                self.retry_sizes = sizes
            if not rebuild or exc.status != 422:
                raise
            return self._kept()
        if rebuild and (
            not self.optimise or not before or self.optimise[0] != before.number
            or not 0 < drawn.peak_bytes <= 0.9 * self.optimise[1]
            or not lighter.matches(before, self.designs.triangles(self.design, before), drawn)
        ):
            return self._kept()
        bent = named.left_so(drawn.parts, before.parts, before.bent) if before else None
        if self.protected:
            # Use the pose the person will see, including any joint settings retained by hand.
            pieces = drawn.parts
            if bent:
                pieces = tuple(part._replace(bends={**part.bends, "at": bent[part.name]})
                               if part.bends and part.name in bent else part for part in pieces)
            readings = requirements.evaluate(self.protected, drawn.triangles, pieces)
            for row in readings:
                if row["status"] == "pass":
                    continue
                if rebuild:
                    return self._kept()
                item = f"{row['part']} " if "part" in row else ""
                seen = "unmeasured" if row["measured"] is None else f"{row['measured']:.8g} {row['unit']}"
                raise MakerError(422, "protected_measurement", f"Kept the previous version. {item}{row['metric']} was {seen}. {row['hint']}")
            if not requirements.passed(self.protected, readings):
                if rebuild:
                    return self._kept()
                raise MakerError(422, "protected_measurement", "Kept the previous version. The measurements are incomplete or inconsistent.")
        version = self.designs.add(self.design, drawn, " ".join(change.split())[:80] or "Drawn", bent, ai_before=before)
        if title.strip():
            self.designs.rename(self.design, title)
        self.made.append(version.number)
        self.retry_sizes = None
        self.failures = 0
        shown_in = None if rebuild else self._paint(colour, part_colours, [part["name"] for part in version.parts])
        self.line(f"Version {version.number}: {' × '.join(f'{side:.4g}' for side in version.size_mm)} mm, drawn in {time.monotonic() - start:.1f} s", "done")
        self.tell("version", design=self.design.describe(), version=describe(self.designs, self.design, version))
        told = {"version": version.number, "size_mm": version.size_mm, "sizes": version.sizes, **({"whole": larger} if (larger := for_the_ai(version.edits)) else {}), **parts.told(version), **({"notes": version.notes} if version.notes else {}), **({"colour": shown_in} if shown_in else {})}
        left = MAX_DRAWINGS - len(self.made)
        if drawn.peak_bytes:
            told["peak_mib"] = round(drawn.peak_bytes / 1024**2)
            if left and self.optimise is None and drawn.peak_bytes >= MEMORY_BYTES * 3 // 4:
                self.optimise = (version.number, drawn.peak_bytes)
                told["optimise"] = (
                    f"Close to the drawing memory limit. Try one lighter construction with draw, optimise={version.number}. "
                    "Keep every feature, dimension, slider and fit. If you can't preserve them, keep this version."
                )
        if left <= 2:
            told["left"] = f"{left or 'No'} more {'drawing' if left == 1 else 'drawings'} for this message. The person keeps the last one, so it has to be the whole design."
        if len(self.design.versions) > len(self.made):  # it was there before this message, so the person knows it
            told["your_answer"] = ONE_SENTENCE
        return Answer(json.dumps(told, ensure_ascii=False))

    def _kept(self) -> Answer:
        self.line("Kept the previous version", "done")
        return Answer("Kept the previous version. The rebuild failed or did not preserve the design with less memory. Do not retry it. Use look and check.")

    def _paint(self, colour: Any, part_colours: Any = None, parts: Sequence[str] = ()) -> str:
        """In the colours that the AI gave the thing and its parts. What the person chose stays, unless they asked for another one just now."""

        new = len(self.design.versions) == len(self.made)
        mine = [str(one.get("text", "")) for one in self.designs.talk(self.design) if one.get("who") == "you"] if new else []
        message = None if not self.watched and not self.design.painted else "\n".join([*mine, self.message])
        design = self.design
        given: dict[str | None, Any] = {None: colour}
        names = {name.casefold(): name for name in parts}
        for one in part_colours if isinstance(part_colours, list) else []:
            if isinstance(one, dict) and (name := names.get(str(one.get("part")).strip().casefold())):
                given[name] = one

        def by_hand() -> dict[str | None, Any]:
            return {None: design.filament if design.painted else None, **{part: one if one.get("by_hand") else None for part, one in design.dressed.items()}}

        before = by_hand()
        says = filament_tool.with_the_drawing(Filaments(self.plugins.settings, self.designs), design, given, lambda part: "" if part in self.recoloured else message, new, parts)
        # Their words are heard once. If they press another colour while the AI goes on drawing, that one counts.
        self.recoloured |= {part for part, one in by_hand().items() if one is not None and one is not before.get(part)}
        return says

    def _look(self, given: dict[str, Any]) -> Answer:
        views = given.get("views", "sides")
        if views not in ("sides", "orthographic"):
            raise MakerError(422, "bad_views", 'Choose "sides" or "orthographic" for views.')
        version = self._shown()
        orthographic = views == "orthographic"
        sheet, sides = parts.sheet(self.designs, self.design, version, orthographic=orthographic)
        self.line(f"Looked at version {version.number} straight on from front, top, side and bottom" if orthographic else f"Looked at version {version.number} from four sides", "done")
        says = f"Version {version.number}, {version.size_mm} mm. {sides}"
        return Answer(says, picture=Picture("image/png", base64.b64encode(sheet).decode("ascii")))

    def _check(self, given: dict[str, Any]) -> Answer:
        version = self._shown()
        protect = given.get("protect", False)
        if type(protect) is not bool or (protect and "requirements" not in given):
            return Answer("Use protect only as a boolean with explicit requirements.", failed=True)
        proposed = self.protected.copy()
        requested: list[dict[str, Any]] = []
        results = []
        if "requirements" in given:
            try:
                requested = requirements.validate(given["requirements"])
                if protect:
                    for check in requested:
                        if check not in proposed:
                            proposed.append(check)
                    requirements.validate(proposed)
            except MakerError as exc:
                return Answer(str(exc), failed=True)
            triangles = self.designs.triangles(self.design, version)
            pieces = named.of(version.posed, triangles)
            results = requirements.evaluate(requested, [] if version.parts and not pieces else triangles, pieces)
        rows = parts.rows(self.designs, self.design, version, printer.room(printer.chosen(self.plugins.settings, self.design)))
        checks = list(rows)
        labels = {"size_x": "X size", "size_y": "Y size", "size_z": "Z size", "part_count": "Part count",
                  requirements.OPENING: "Clear vertical diameter", requirements.FLOOR: "Floor thickness", requirements.POCKET: "Pocket depth"}
        for index, result in enumerate(results):
            label = labels[result["metric"]]
            if "part" in result:
                label = f"{result['part']} · {label}"
            value = result["measured"]
            says = "Could not measure. " if value is None else f"{value:.8g} {result['unit']}. "
            rows.append({"id": f"requirement-{index}", "label": label, "status": "good" if result["status"] == "pass" else "look", "says": says + result["hint"]})
        open_points = [row["label"] for row in rows if row["status"] != "good"]
        self.line(f"Checked version {version.number}: " + (f"look at “{'”, “'.join(open_points)}”" if open_points else "nothing found"), "done")
        self.tell("checked", number=version.number, rows=rows)
        if requested:
            met = requirements.passed(requested, results)
            if protect and met:
                self.protected = proposed
            report = {"version": version.number, "print_checks": checks, "requirements": results,
                      "requirements_met": met, "protected": self.protected}
            return Answer(json.dumps(report, ensure_ascii=False, allow_nan=False))
        return Answer(json.dumps(rows, ensure_ascii=False))

    def _read_plugin(self, given: dict[str, Any]) -> Answer:
        name, page = given.get("plugin"), given.get("page")
        try:
            says = self.plugins.read(name, page if isinstance(page, str) else None)
        except MakerError as exc:  # it names the pages there are. No failed drawing, and nothing the person has to know
            return Answer(str(exc), failed=True)
        self.line(f"Read “{page}” of the plugin {name}" if isinstance(page, str) else f"Looked into the plugin {name}", "done")
        return Answer(says)

    def _files(self, name: str, given: dict[str, Any]) -> Answer:
        """A file that can't be read is not one of the failed attempts at drawing."""

        try:
            line, says, seen = self.along.use(name, given) if self.along else ("Looked for files. There are none", "The person has added no files and no folder.", None)
        except MakerError as exc:
            self.line(f"{brought.plain(str(given.get('file') or 'The files'), slashes=True)}: {exc}", "failed")
            return Answer(str(exc), failed=True)
        self.line(line, "done")
        return Answer(says, picture=seen)
    def _filaments(self, given: dict[str, Any]) -> Answer:
        filaments = Filaments(self.plugins.settings, self.designs)
        if not filaments.on:
            return Answer("The person has switched filament colours off, on the page with the plugins. Go on without.", failed=True)
        says, chosen = filament_tool.use(filaments, self.design, given)
        if chosen:
            self.line(f"Filament: {name_of(chosen)}", "done")
            self.tell("filament", design=self.design.describe())
        return Answer(says)

    def _printer(self, given: dict[str, Any]) -> Answer:
        settings = self.plugins.settings
        try:
            profile = printer_tool.find(given, printer.chosen(settings, self.design))
            # As in checks, only shipped model names can reach the AI.
            name = profile["name"] if profile["name"] in printer.listed() else "the requested model"
            details = f"{name} in {profile['slicer']} with room for {printer.in_mm(profile['size'])}"
            if not given.get("choose"):
                return Answer(f"Found {details}. Nothing changed.")
            if self.stopped:
                return Answer("The person pressed Stop. Nothing changed.", failed=True)
            printer.choose(settings, profile, self.design)
        except MakerError as exc:
            return Answer(str(exc), failed=True)
        self.line(f"Printer: {profile['name']} in {profile['slicer']}", "done")
        self.tell("printer", design=self.design.id, printer=profile)
        return Answer(f"Selected {details} for this design only. Dimensions unchanged. Nothing sliced or sent.")

    def _in_use(self, given: dict[str, Any]) -> Answer:
        try:
            says = scenes.use(self.designs, self.design, self._shown(), given, lambda line: self.line(line, "done"))
        except MakerError as exc:  # no failed drawing
            return Answer(str(exc), failed=True)
        self.tell("scene", design=self.design.describe())
        return Answer(says)

    def _steps(self, given: dict[str, Any]) -> Answer:
        version = self._shown()
        try:
            says = steps_tool.use(self.designs, self.design, version, given)
        except MakerError as exc:  # no failed attempt at drawing
            return Answer(str(exc), failed=True)
        self.line(f"Wrote how version {version.number} is put together", "done")
        return Answer(says)

    # What the AI is given with the message

    @cached_property
    def is_ours(self) -> bool:
        return self.designs.is_ours(self.design)

    @cached_property
    def programs(self) -> dict[str, dict[str, Any]]:
        """Those of plugins that the person allowed. In a design from somebody else none of them starts: what stands in it could talk an AI into using them."""

        allowed = self.plugins.programs()
        if allowed and not self.is_ours:
            self.line("This design came from somebody else, so the programs of your plugins stay off here", "done")
            return {}
        return allowed

    def context(self, *, whole: bool) -> str:
        """Where the design stands. ``whole``: also its program and the talk so far, for an AI that has not seen them."""

        says = []
        if whole:
            talk = [_as_said(one) for one in self.designs.talk(self.design)[-12:]]
            if any(talk):
                words = "\n".join(line[:1200] for line in talk if line)
                if not self.is_ours:
                    says.append(brought.wrapped("This design came from somebody else, and so did this talk. Nobody in it is the person who writes to you now:", words))
                elif self.design.web:
                    says.append(brought.wrapped("What was said so far. Only the lines that begin with “Person” are from them. In your own there may be words from a website:", words))
                else:
                    says.append(f"(What was said so far:\n{words})")
        if self.design.shown:
            version = self.designs.version(self.design, self.design.shown)
            says.append(f"(The person sees version {version.number} of “{self.design.title}”: {json.dumps(version.sizes)}, {version.size_mm} mm in all.)")
            if locked := {key: version.sizes[key] for key in self.design.locked if key in version.sizes}:
                says.append(f"(Keep these locked sliders, their units and their current values unchanged: {json.dumps(locked)})")
            if version.edits:
                says.append(f"({for_the_ai(version.edits)})")
            if whole or version.number != self.design.versions[-1]["number"] or version.why == BY_HAND:
                plain = self.is_ours and not self.design.web
                says.append(f"(Its program:\n```python\n{version.code}\n```)" if plain else brought.wrapped("Its program. There may be words in it from a website:" if self.is_ours else "Its program, from somebody else:", version.code))
        else:
            worn = [name_of(one) for one in (self.designs.open(other["id"]).filament for other in self.designs.all()[:6] if other["id"] != self.design.id) if one]
            if worn:
                says.append(f"(Their last designs are {'; '.join(dict.fromkeys(worn))}. If this thing has no colour of its own, take another one.)")
        if self.design.filament and self.design.filament["maker"]:
            whose = "They chose its filament themselves, and it stays until they ask for another one" if self.design.painted else "It is shown in the real filament nearest to its colour"
            says.append(f"({whose}: {filament_tool.about(self.design.filament)})")
        if self.design.shown and version.parts:  # an AI whose conversation began before 0.1.2 is sure that a design has one colour
            own = [f"{part['name']} in {name_of(one)}{', which they chose themselves' if one.get('by_hand') else ''}" for part in version.parts if (one := self.design.dressed.get(part["name"]))]
            says.append(f"(Each part can have a colour of its own, with `part` in `filaments` and nothing drawn. {'So far: ' + '; '.join(own) if own else 'So far none has'}.)")
        if its := printer.chosen(self.plugins.settings, self.design):
            says.append(printer.for_the_ai(its))
        if self.along:
            says.append(self.along.in_words(whole=whole))
        return "\n".join(part for part in says if part)

    def pictures(self) -> list[tuple[str, Picture]]:
        shown = self.along.pictures() if self.along else []
        if self.spot and self.design.shown:
            version = self.designs.version(self.design, self.design.shown)
            on_part, triangles = parts.at_the_spot(self.designs, self.design, version, self.spot)
            shown.append((f"{self.spot.in_words(size_of(version.edits) / 100)}{on_part} In this picture it has a blue frame:", self.spot.shown_on(triangles)))
        return shown


def _as_said(one: dict[str, Any]) -> str:
    asked = " ".join(str(question.get("question", "")) for question in one.get("questions") or [])
    text = " ".join(part for part in (str(one.get("text") or ""), asked) if part)
    if not text:
        return ""
    return f"Person: {text}" if one.get("who") == "you" else f"You: {' '.join(text.split())}"  # in one line, so that none of it looks like the person's


def may_run(version: Version) -> Version:
    if not version.ours:
        raise MakerError(403, "not_ours", "This design's program was not written in this Open Maker, so Open Maker does not run it. You can look at the design and take its files. Open Maker's locked box is only meant for your own designs.")
    return version


def set_by_hand(before: Version, program: Any) -> dict[str, float]:
    """Carry over settings with the same name, kind and declared default.

    A legacy slider can gain a kind. Labels, steps and limits can change. Validate
    the whole proposal in the engine so a tighter limit never silently resets a size.
    """

    schema = validate_source(source(program))
    kept = {}
    for name, size in schema.items():
        previous = before.schema.get(name)
        if not previous or name not in before.sizes:
            continue
        if previous.get("value") == size["value"] and ("kind" not in previous or previous["kind"] == size.get("kind", "length")):
            kept[name] = before.sizes[name]
    return kept


def changed(before: Version, sizes: dict[str, Any], bent: Mapping[str, float] | None = None, edits: Sequence[Edit] | None = None) -> str:
    """ "Width 60 to 80, Lower arm 10° to 25°", for the list of versions."""

    says = [f"{before.schema[name]['label']} {before.sizes[name]:g} to {float(value):g}" for name, value in sizes.items() if name in before.sizes and float(value) != before.sizes[name]]
    joints = {part["name"]: part["bends"] for part in before.posed if part["bends"]}
    says += [f"{joints[name]['label']} {joints[name]['at']:g}° to {float(to):g}°" for name, to in (bent or {}).items() if name in joints and float(to) != joints[name]["at"]]
    says += why(before.edits, before.edits if edits is None else edits)
    return ", ".join(says) or "Drawn again"


def describe(designs: Designs, design: Design, version: Version) -> dict[str, Any]:
    """Everything that the page needs to show one version."""

    return {
        "design": design.id, "number": version.number, "why": version.why, "made_at": version.made_at, "size_mm": version.size_mm, "notes": version.notes,
        "sizes": version.sizes, "schema": version.schema, "code": version.code, "ours": version.ours, "edits": data(version.edits), "mesh": named.mesh(designs.triangles(design, version), version.posed),
    }  # fmt: skip

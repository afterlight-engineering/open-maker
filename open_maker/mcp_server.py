"""Open Maker for somebody who sits in another agent: Codex, Cursor, Claude Desktop, or any other that speaks MCP.

They say "design me a stand" over there, that agent uses the tools below, and the design is in Open Maker's window and
folder. There are two halves:

* ``serve`` is ``open-maker mcp``, the small program that the agent starts. It speaks the Model Context Protocol on its
  input and output, and hands each call to the Open Maker that runs on this computer. If none runs, it starts one. It
  holds nothing, draws nothing and decides nothing.
* ``let_in`` belongs to the Open Maker that runs. It makes a word that opens the tools, the same kind that each message
  gets (``ai/tools.py``), and keeps it in a file that only this person can read, for as long as this Open Maker runs.

What an agent does here is a ``Turn`` like any other: the same tools, the same limits, the same locked box. So the window
shows it at work, its Stop button works, and no two AIs change one design at the same time.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import __version__, hosted, mcp_slices, outside, system
from .ai import INSTRUCTIONS, always
from .designs import Design, as_json
from .engine.errors import MakerError
from .printers import printer
from .server import Handler, Maker, Server
from .settings import private, usual_folder
from .turn import TOOLS as IN_THE_WINDOW
from .turn import Answer, Turn
from .updates import ROOT

NAME = "open-maker"
# The revisions that begin with `initialize`. A client of a later one asks `server/discover` first, hears that there is no
# such thing here, and then speaks one of these: https://modelcontextprotocol.io/specification/2026-07-28/changelog
SPOKEN = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
HOLD_SECONDS = 60.0  # so long an agent may think between two calls before the window gets the design back
RESIZED_SECONDS = 10.0  # the same when it only changed sizes: that is mostly all, and nobody should wait a minute for their sliders
GOES_ON_SECONDS = 30 * 60.0  # and so long after that, what it does still belongs to what it was asked for
ALONE_SECONDS = 2 * 60 * 60.0  # after which an Open Maker that an agent started ends, if nobody used it
ALONE_LOOKS_SECONDS = 5.0  # how often it looks whether that is so
BEGIN_SECONDS, AGAIN_SECONDS = 90.0, 15.0
APP_SECONDS = 30.0  # so long an agent waits for the app to start
AT_ONCE_SECONDS, SHOW_SECONDS = 3.0, 20.0  # for the window's answer: when it is open, and when it has to come first
BACKGROUND = "OPEN_MAKER_BACKGROUND"
# What a started Open Maker gets of the agent's environment. The rest, keys among it, belongs to the agent.
PASSED_ON = re.compile(r"(HOME|USER|LOGNAME|PATH|SHELL|TMPDIR|LANG|LC_\w+|BROWSER|(HTTPS?|ALL|NO)_PROXY|SSL_CERT_(FILE|DIR))\Z", re.IGNORECASE)
if system.WINDOWS:  # nothing starts there without the first ones, and the others say where a person's folders are
    PASSED_ON = re.compile(rf"{PASSED_ON.pattern[:-2]}|(SYSTEMROOT|WINDIR|SYSTEMDRIVE|COMSPEC|PATHEXT|TEMP|TMP|USERPROFILE|USERNAME|APPDATA|LOCALAPPDATA|PROGRAMFILES(\(X86\))?|PROGRAMDATA)\Z", re.IGNORECASE)
_OPEN = re.compile(r"/open/([a-z0-9-]+?)(\.js)?\Z")

GUIDE = "open-maker://how-to-draw"
# The first 2,000 letters are all that some agents read of this, so it stays below that. A test looks after it.
ABOUT = """\
Open Maker is a program on this person's computer in which one designs a thing to 3D print. With these tools you draw in it. A design is a small Python program with sizes that can be changed. Each version is kept in the person's folder and shown in Open Maker's window, where they can change the sizes themselves.

- Before your first drawing in a conversation, read `how_to_draw`. It says what a program has to look like here.
- For a new thing, use `draw` without `design`. The answer names the design. Give that name with every later call about it.
- To change one that exists, find it with `list_designs`, read it with `read_design`, then use `resize` for a size, or `draw` with the whole new program.
- After drawing, `look` at it once and mend what looks wrong, then `check` it.
- Only when asked for a sliced file, use `plan_slice`, then `slice` once and poll `slice_status` with its ticket. Read open-maker://how-to-slice if available. Keep existing geometry unless asked to edit it. Slicing uses a local native program. Nothing is sent to a printer.
- To show a completed slice, use `open_window` with its review, never a plain design open. Otherwise open the finished design once. Report the actual answer.
- If a size matters that only they can measure, ask them yourself before you draw.
- These tools are all that a drawing needs: no files to write, and nothing to install.
- Say in a few sentences what it is and what you assumed. Don't call it strong, safe or tested: nobody has tested it. Don't design weapons or parts of weapons."""
INSIDE = "This agent was started by Open Maker itself, so these tools are not needed here. Use the ones of the MCP server “maker”."
FROM_OUTSIDE = """\
You are not in Open Maker's window but in a program of your own, and the person talks with you there. So there is no `ask`: where it is mentioned below, ask them yourself, in your own conversation. The other tools take the name of the `design`. When you have finished, use `open_window`.

"""


# What the agent sees


# What a person reads when their agent asks whether it may use one of them
TITLES = {
    "how_to_draw": "Read how to draw",
    "list_designs": "List your designs",
    "read_design": "Read a design",
    "draw": "Draw a design",
    "resize": "Change sizes",
    "look": "Look at a design",
    "check": "Check whether it prints",
    "read_plugin": "Read a page of a plugin",
    "filaments": "Choose its colour and filament",
    "in_use": "Show it in use",
    "steps": "Say how it is put together",
    "open_window": "Open it in Open Maker",
    "plan_slice": "Check the local print setup",
    "slice": "Slice locally for preview",
    "slice_status": "Read slicing progress and estimates",
}
# What was there before is gone after these. `draw` and `resize` only ever add a version, and every one before it stays.
REPLACES = ("filaments", "in_use", "steps")


def _tools() -> list[dict[str, Any]]:
    design = {"design": {"type": "string", "description": "Which one: the name that `draw` or `list_designs` gave."}}
    request = {"request": {"type": "string", "description": "What this is for, in one short sentence, such as “A tray for my pens”. It stands beside the design in Open Maker's window."}}
    ours = {tool["name"]: tool for tool in IN_THE_WINDOW}

    def taken_over(name: str, more: dict[str, Any], needs: list[str], says: str = "") -> dict[str, Any]:
        """As it is in the window, only that here it has to be said which design is meant."""

        schema = ours[name]["input_schema"]
        return _tool(name, ours[name]["description"] + says, {**more, **schema["properties"]}, [*needs, *schema.get("required", [])], reads=name in ("look", "check", "read_plugin"))

    return [
        _tool("how_to_draw", "How to design something that prints well, and what the program behind a design has to look like. For use before the first drawing in a conversation.", {}, [], reads=True),
        _tool("list_designs", "The person's designs in Open Maker, the newest first.", {}, [], reads=True),
        _tool("read_design", "One design as it stands: its program, its sizes, and what was said about it.", design, ["design"], reads=True),
        taken_over("draw", {"design": {"type": "string", "description": "Leave it out for a new design. To change one: its name."}, **request}, [], " For a new design leave out `design`, and the answer names it."),
        taken_over("resize", {**design, **request}, ["design"]),
        taken_over("look", design, ["design"]),
        taken_over("check", design, ["design"]),
        taken_over("read_plugin", {}, []),
        taken_over("filaments", design, ["design"]),
        taken_over("in_use", design, ["design"]),
        taken_over("steps", design, ["design"]),
        _tool("plan_slice", "For an explicit slice request, check the saved design and printer using automatic placement. May probe a local slicer. Only a ready plan can be sliced. Never edit geometry without permission.", {
            **design, "number": {"type": "integer", "minimum": 1, "description": "Expected shown design version."},
            "expected_printer": {"type": "string", "description": "Check the saved printer name without changing it."},
            "slicer": {"type": "string", "enum": ["OrcaSlicer", "Bambu Studio"]},
            "use": {"type": "string", "enum": ["looks", "every_day", "strong"]},
            "nozzle": {"type": "number", "exclusiveMinimum": 0, "description": "Nozzle diameter in mm."},
            **{k: {"type": "string"} for k in ("material", "filament_profile", "plate_type")},
            **{k: {"type": "boolean"} for k in ("supports", "brim")},
        }, ["design"], reads=True),
        _tool("slice", "Run the local slicer once. Choose exactly one of plate or all_plates=true. Files are temporary. Never sends to a printer.", {
            "plan": {"type": "string"}, "plate": {"type": "integer", "minimum": 1}, "all_plates": {"type": "boolean", "enum": [True]},
        }, ["plan"], reads=False),
        _tool("slice_status", "Poll the same ticket for progress, estimates, warnings and the review. Do not submit a new job while waiting.",
              {"ticket": {"type": "string"}}, ["ticket"], reads=True),
        _tool("open_window", "Show a design, or pass the exact review from slice_status to show its sliced files. Report whether it opened.", {
            **design, "review": {"type": "string"},
        }, ["design"], reads=False),
    ]


def _tool(name: str, says: str, properties: dict[str, Any], needs: list[str], *, reads: bool) -> dict[str, Any]:
    schema = {"type": "object", "additionalProperties": False, "properties": properties, **({"required": needs} if needs else {})}
    title = TITLES[name]  # older agents look for it among the hints
    return {"name": name, "title": title, "description": says, "inputSchema": schema, "annotations": {"title": title, "readOnlyHint": reads, "destructiveHint": name in REPLACES, "openWorldHint": False}}


TOOLS = _tools()


# What an AI in our own window may say, and an agent from outside not: there it would be an advertisement in somebody else's program
_ONLY_IN_THE_WINDOW = re.compile(r"^- .*(?:prints things to order|you know no dates).*\n", re.MULTILINE)


def how_to_draw() -> str:
    """The same page that every AI in the window gets, and what is different from outside."""

    page = INSTRUCTIONS.read_text(encoding="utf-8")
    return FROM_OUTSIDE + _ONLY_IN_THE_WINDOW.sub(_without_offers, page[page.index("# How to work") :])


def _without_offers(line: re.Match[str]) -> str:
    """The files to download are worth knowing from outside, too."""

    files = line[0].partition(" “Order a print”")[0]
    return f"{files}\n" if files != line[0] else ""


# In the Open Maker that runs


class _Work:
    """What one agent does with one design, from its first drawing until it has finished or falls silent."""

    def __init__(self, maker: Maker, turn: Turn, by: str, caller: str) -> None:
        self.caller = caller
        self.stopped = threading.Event()
        turn.on_stop(self.stopped.set)
        self.maker, self.turn, self.by = maker, turn, by
        self.finished = False  # the agent said so
        self.over = False  # the window has the design back
        self.silent = False  # it is over only because nothing was heard for a while. The agent may still be thinking
        self._calls, self._until, self._begun = 0, time.monotonic() + HOLD_SECONDS, time.monotonic()
        self._drew = False
        self._changed = threading.Condition()
        turn.text(f"Made by {by}, which you asked in its own window.")
        self._holding = threading.Thread(target=self._hold, name="maker-visitor", daemon=True)
        self._holding.start()
        maker.outside.changed(turn.design.id)

    @property
    def refuses(self) -> bool:
        """After Stop, or after too many attempts, nothing more is done for a while, also if the agent goes on asking."""

        return self.turn.stopped or self.turn.over is not None

    def goes_on(self) -> bool:
        return not self.over or (self.refuses and time.monotonic() < self._until)

    def use(self, name: str, given: dict[str, Any]) -> Answer | None:
        """``None`` when it is over: then this call belongs to a new one."""

        with self._changed:
            if not self.goes_on():
                return None
            self._calls += 1
            self._drew = self._drew or name == "draw"
            refused = self.refuses
        try:
            return self.turn.use(name, given)
        finally:
            with self._changed:
                self._calls -= 1
                if not refused:
                    self._until = time.monotonic() + (HOLD_SECONDS if self._drew else min(HOLD_SECONDS, RESIZED_SECONDS))
                    self.turn.seconds = max(1, round(time.monotonic() - self._begun))
                self._changed.notify_all()
            self.maker.outside.changed(self.turn.design.id)

    def was_only_silent(self, caller: str) -> bool:
        return self.caller == caller and self.over and self.silent and time.monotonic() - self._until < GOES_ON_SECONDS

    def finish(self) -> None:
        with self._changed:
            self.finished = True
            self._changed.notify_all()
        self._holding.join(10)

    def _hold(self) -> None:
        with self._changed:
            while self._calls or not (self.finished or self.refuses or time.monotonic() >= self._until):
                self._changed.wait(0.5)
            self.silent = not (self.finished or self.refuses)
            try:
                self.maker._keep(self.turn, self.by)
            finally:
                self.over = True
        self.maker.outside.changed(self.turn.design.id)


class Visitors:
    """What an agent from outside may do here. ``ToolDoor`` hands it the calls that come with the word."""

    def __init__(self, server: Server) -> None:
        self.server, self.maker = server, server.maker
        self.slices = mcp_slices.SliceCalls(self.maker)
        self._works: dict[str, _Work] = {}
        self._last: dict[str, _Work] = {}  # the last one for each design, also when it is over
        self._lock, self._showing = threading.Lock(), threading.Lock()
        self._hands_over = 0.0  # to the app, until then: this one may not end before the agent has its answer

    def use(self, name: Any, given: Any) -> Answer:
        given = dict(given) if isinstance(given, dict) else {}
        by = _one_line(given.pop("by", None)) or "another agent"
        caller = _one_line(given.pop("_bridge", None)) or by
        if mcp_slices.handles(name, given):
            return self._slice(name, given, by, caller)
        request = _one_line(given.pop("request", None), 2000)
        try:
            if name == "how_to_draw":
                return self._how_to_draw()
            if name == "list_designs":
                return self._list()
            if name == "read_plugin":
                page = given.get("page")
                return Answer(self.maker.plugins.read(given.get("plugin"), page if isinstance(page, str) else None))
            if not any(name == tool["name"] for tool in TOOLS):
                return Answer("Open Maker has no such tool.", failed=True)
            design = None if name == "draw" and not given.get("design") else self.maker.designs.open(given.pop("design", None))
            given.pop("design", None)
            if name == "open_window":
                return self._open(design, by, caller)  # type: ignore[arg-type]
            if name in ("draw", "resize"):
                return self._change(name, given, design, by, request, caller)
            work = self._works.get(design.id)  # type: ignore[union-attr] - only `draw` goes without one
            if name != "read_design" and work and work.caller == caller and (said := work.use(name, given)):
                return said  # so it stands in the talk as well
            turn = Turn(self.maker.engine, self.maker.designs, design, self.maker.plugins, "", watched=False)
            if name == "read_design":
                version = f"Version: {design.shown}" if design and design.shown else "Nothing has been drawn yet."
                return Answer(version + "\n" + turn.context(whole=True))
            return turn.use(name, given)
        except MakerError as exc:
            return Answer(str(exc), failed=True)

    def _guard(self, design: str, caller: str) -> Callable[[], None]:
        # Never hold a drawing or maker lock while the slicer runs.
        with self._lock:
            work = self._works.get(design)
            stopped = work.stopped if work and work.caller == caller and work.goes_on() else None
            if stopped and work and work.refuses:
                raise MakerError(409, "stopped", "Stopped.")

        def check() -> None:
            if stopped and stopped.is_set():
                raise MakerError(409, "stopped", "Stopped.")
            active = self.maker.turns.get(design)
            if active:
                writer = self._works.get(design)
                if not writer or writer.turn is not active or writer.caller != caller or writer._calls:
                    raise MakerError(409, "busy", "The design is changing.")
                if writer.refuses:
                    raise MakerError(409, "stopped", "Stopped.")

        return check

    def _slice(self, name: str, given: dict[str, Any], by: str, caller: str) -> Answer:
        try:
            if hosted.on():
                raise mcp_slices.expired()
            mcp_slices.validate(name, given)
            if name == "plan_slice":
                reply = self.slices.plan(caller, given, self._guard(given["design"], caller))
            elif name == "slice":
                reply = self.slices.submit(caller, given)
            elif name == "slice_status":
                reply = self.slices.status(caller, given["ticket"])
            else:
                key = self.slices.review(caller, given)
                design = self.maker.designs.open(given["design"])
                reply = self._show_review(design, by, caller, key)
            if name in ("slice", "slice_status"):
                self._hands_over = time.monotonic() + 60
            return Answer(json.dumps(reply, ensure_ascii=False, allow_nan=False))
        except MakerError as exc:
            return mcp_slices.failed(exc.code)
        except (KeyError, OSError, TypeError, ValueError):
            return mcp_slices.failed("unconfirmed")

    def _show_review(self, design: Design, by: str, caller: str, key: str) -> dict[str, str]:
        work = self._works.get(design.id)
        if work and work.caller == caller:
            work.finish()
        with self._showing:
            # An ordinary design can move to another app. Temporary slices belong to this process.
            self._hands_over = time.monotonic() + SHOW_SECONDS + 5
            if self.server.secret:
                if app := outside.the_app():
                    outside.to_front(app)
            elif not self.maker.outside.is_seen and not webbrowser.open(self.server.way_in(once=True)):
                return {"state": "unconfirmed", "message": "The browser could not open. Keep this session open."}
            went = self.maker.outside.show(design.id, design.title, by, SHOW_SECONDS, review=key)
            return {"state": "opened" if went else "pending" if went is False else "unconfirmed"}

    def _how_to_draw(self) -> Answer:
        reason = self.maker.engine.why_not()
        if reason:
            return Answer(reason, failed=True)
        self.maker.engine.soon()  # the library loads while the agent reads and thinks
        theirs = printer.chosen(self.maker.settings)
        return Answer(how_to_draw() + self.maker.plugins.for_the_ai() + always(self.maker.designs.knows()) + (f"\n{printer.for_the_ai(theirs)}\n" if theirs else ""))

    def _list(self) -> Answer:
        found = [{"design": one["id"], **{key: one[key] for key in ("title", "versions", "changed_at")}} for one in self.maker.designs.all() if not one["archived"]]
        return Answer(json.dumps(found[:100], ensure_ascii=False) if found else "There are no designs yet.")

    def _change(self, name: str, given: dict[str, Any], design: Design | None, by: str, request: str, caller: str) -> Answer:
        said = None
        while said is None:
            with self._lock:
                self._works = {one: work for one, work in self._works.items() if work.goes_on()}
                if design is None:  # its first attempt may have failed. Then the next one is about the same design
                    work = next((work for work in self._works.values() if work.caller == caller and not work.turn.design.versions), None)
                else:
                    work = self._works.get(design.id)
                    if work and work.caller != caller:
                        if not work.over:
                            raise MakerError(409, "busy", f"{work.by} is working on this design right now. Try again when it has finished.")
                        work = None
                if work is None:
                    work = self._begin(design, given, by, request, caller)
            said = work.use(name, given)
        return Answer(f"Design: {work.turn.design.id}\n{said.text}", said.failed, said.picture)

    def _begin(self, chosen: Design | None, given: dict[str, Any], by: str, request: str, caller: str) -> _Work:
        maker = self.maker
        design: Design = chosen or maker.designs.new(_one_line(given.get("title")) or request or "New design")
        turn = Turn(maker.engine, maker.designs, design, maker.plugins, request or f"(Asked in {by})", watched=False)
        last = self._last.get(design.id)
        if not request and last and last.was_only_silent(caller):  # it had not finished, and says nothing of a new wish
            said = maker.designs.talk(design)[-1:]
            turn.before = said[0] if said and said[0].get("who") == "ai" and said[0].get("ai") == by else None
        with maker._lock:
            if design.id in maker.turns:
                raise MakerError(409, "busy", "An AI is working on this design in Open Maker's window right now. Try again when it has finished.")
            maker.designs.brings(design)  # it may have read files of theirs with tools of its own. First, because it can fail
            maker.turns[design.id] = turn
        work = self._works[design.id] = self._last[design.id] = _Work(maker, turn, by, caller)
        return work

    def _open(self, design: Design, by: str, caller: str) -> Answer:
        work = self._works.get(design.id)
        if work and work.caller == caller:
            work.finish()
        # With folders of its own, the app would show other designs than this one does.
        app = None if self.maker.given or self.maker.settings.folder != usual_folder().resolve() else outside.the_app()
        if self.server.secret:  # it belongs to an app, and a browser would be refused
            return Answer(self._in_our_window(design, by, app))
        # Somebody who is at work in their browser on this one stays there: the app would end it.
        if app and os.environ.get(BACKGROUND) and not self.maker.outside.is_seen:
            self._hands_over = float("inf")
            try:
                if said := self._in_the_app(design, by, app):
                    return said
            finally:
                self._hands_over = time.monotonic() + 2
        address = self.server.way_in(f"open/{design.id}", once=True)
        if not webbrowser.open(address):
            return Answer(f"No browser could be opened. Give the person this address: {address}")
        return Answer(f"“{design.title}” is open in Open Maker's window, in their browser.")

    def _in_our_window(self, design: Design, by: str, app: Path | None) -> str:
        """This Open Maker belongs to the app. Its window goes to the design and comes to the front, unless the person is in the middle of something."""

        with self._showing:  # one after the other: the window can only go to one
            went = self.maker.outside.show(design.id, design.title, by, AT_ONCE_SECONDS)
            if went is not False and app:  # the window may be closed. Then this opens it
                outside.to_front(app)
            if went is None:
                went = self.maker.outside.show(design.id, design.title, by, SHOW_SECONDS)
        if went:
            return f"“{design.title}” is open in the window of the Open Maker app."
        if went is None:
            return f"“{design.title}” is in the Open Maker app, at the top of its list. The window did not go there by itself. Tell the person to look there."
        return f"The person is in the middle of something else in the Open Maker app, so the window stayed where it is. A line in it says that “{design.title}” is ready, with a button to open it. Tell them so."

    def _in_the_app(self, design: Design, by: str, app: Path) -> Answer | None:
        """The app is on this computer, and closed. It brings an Open Maker of its own, which is asked to show the design. This one here ends then,
        because two would write into the same folder (``end_when_alone``). ``None``: the app can't be started, so the browser has to do."""

        folder, until, begun = self.maker.settings.folder, time.monotonic() + APP_SECONDS, time.time() - 1
        if not outside.to_front(app):
            return None
        wants = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "open_window", "arguments": {"design": design.id, "by": by}}}).encode()
        while time.monotonic() < until:
            for file in _files(folder):
                about = _about(file)
                its = about and about.get("app", _when(file) > begun)  # until 0.1.6 it didn't say whose it is. Such a one says where its list is
                try:
                    said = Link(None, folder)._ask(about, wants) if about and its else None
                except NotThere:
                    return Answer(f"“{design.title}” is in the Open Maker app, at the top of its list. Tell the person to look there.")
                if said:
                    return Answer(said["content"][0]["text"], bool(said.get("isError")))
            time.sleep(0.3)
        # No browser now: its page would stop as soon as the app is there. The first start of an app takes longest.
        address = self.server.way_in(f"open/{design.id}", once=True)
        return Answer(f"The Open Maker app has been started, and isn't ready yet. “{design.title}” is at the top of its list as soon as it is. Tell the person so. Only if the app doesn't come at all, this address shows the design in their browser: {address}")

    def end_when_alone(self) -> None:
        """For one that an agent started: nobody would think of ending it."""

        mine = _file(self.maker.settings.folder, os.getpid())
        while True:
            time.sleep(ALONE_LOOKS_SECONDS)
            if self.maker.turns or self.maker.slicing.jobs.busy or self.maker.engine.at_work or self.maker.designs.moving or time.monotonic() < self._hands_over:
                continue
            # The person started one themselves. Two would write into the same folder, so this one goes.
            newer = any(file != mine and _about(file) and file.stat().st_mtime > mine.stat().st_mtime for file in _files(self.maker.settings.folder)) if mine.is_file() else False
            if newer or time.monotonic() - _Pages.asked > ALONE_SECONDS:
                return self.server.shutdown()


class _Pages(Handler):
    """The pages as they are, and one more address: ``/open/<design>`` lets the page begin with that design."""

    asked = time.monotonic()  # when somebody last wanted something

    def parse_request(self) -> bool:
        _Pages.asked = time.monotonic()
        return super().parse_request()

    def _get(self, path: str) -> None:
        found = _OPEN.match(path)
        if not found:
            return super()._get(path)
        design = self.server.maker.designs.open(found[1]).id  # what doesn't exist is refused here
        if found[2]:  # a file of its own, because no page here may hold a script
            script = f'try {{ localStorage.setItem("open-maker.design", "{design}"); }} catch {{}}\nlocation.replace("/");\n'
            return self._send(200, "text/javascript; charset=utf-8", script.encode())
        return self._send(200, "text/html; charset=utf-8", f'<!doctype html><title>Open Maker</title><script src="/open/{design}.js"></script>'.encode())


def let_in(server: Server) -> None:
    """From now on, and until this Open Maker ends, a connected agent finds it."""

    visitors, file = Visitors(server), _file(server.maker.settings.folder, os.getpid())
    word = server.maker.door.open(visitors)  # type: ignore[arg-type] - it is used like a turn
    server.RequestHandlerClass = _Pages
    private(file, as_json({"tools": server.maker.door.address, "word": word, "version": __version__, "app": bool(server.secret), "slice_owner": visitors.slices.instance}))
    atexit.register(file.unlink, missing_ok=True)
    if os.environ.get(BACKGROUND) and not server.secret:
        threading.Thread(target=visitors.end_when_alone, name="maker-alone", daemon=True).start()


# Which Open Maker runs


def _file(settings: Path, pid: int) -> Path:
    return settings / f"running-{pid}.json"


def _when(file: Path) -> float:
    with contextlib.suppress(OSError):
        return file.stat().st_mtime
    return 0.0


def _files(settings: Path) -> list[Path]:
    return sorted(settings.glob("running-*.json"), key=_when, reverse=True)


def _about(file: Path) -> dict[str, Any] | None:
    """Where it is and the word that opens it, or ``None`` if that Open Maker has ended."""

    try:
        system.runs(_pid(file))
        about = json.loads(file.read_text(encoding="utf-8"))
        return about if about["tools"].startswith("http://127.0.0.1:") and isinstance(about["word"], str) else None
    except ProcessLookupError:  # it could not tidy up itself
        with contextlib.suppress(OSError):
            file.unlink()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def _pid(file: Path) -> int:
    return int(file.stem.removeprefix("running-"))


def _started_by_open_maker(settings: Path) -> bool:
    """Is the agent that started this program one that works in Open Maker's window? Then it has its tools already."""

    makers = {_pid(file) for file in _files(settings) if _about(file)}
    if not makers:
        return False
    parents = system.parents()
    at = os.getpid()
    for _ in range(40):
        at = parents.get(at, 0)
        if at in makers:
            return True
    return False


# The program that the agent starts


class NotThere(Exception):
    """Open Maker could not be reached. The message says what to do."""


class Link:
    """To the Open Maker that runs, or to one that is started for it."""

    def __init__(self, designs: Path | None, settings: Path) -> None:
        self.designs, self.settings = designs, settings  # no folder for the designs: the one that the person chose on the page
        self._bridge = secrets.token_urlsafe(24)
        self._direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy: it is this computer

    def call(self, name: Any, given: dict[str, Any]) -> dict[str, Any]:
        slicing = mcp_slices.handles(name, given)
        if slicing:
            public = {k: v for k, v in given.items() if k != "by"}
            mcp_slices.validate(name, public)

        def ask(about: dict[str, Any]) -> dict[str, Any] | None:
            if slicing and not about.get("slice_owner"):
                raise MakerError(409, "update_required", "Update Open Maker.")
            arguments = {**given, "_bridge": self._bridge} if about.get("slice_owner") else given
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}).encode()
            return self._ask(about, body)

        if slicing and name != "plan_slice":
            # Only existing local records can supply an address. Never start another app for a handle.
            handle = given[{"slice": "plan", "slice_status": "ticket", "open_window": "review"}[name]]
            owner = handle.partition(".")[0]
            for file in _files(self.settings):
                peer = _about(file)
                if peer and owner and peer.get("slice_owner") == owner and (reply := ask(peer)):
                    return reply
            raise mcp_slices.expired()
        until = time.monotonic() + AGAIN_SECONDS
        while running := [file for file in _files(self.settings) if _about(file)]:
            for file in running:  # the newest first: it is the one that the person started last
                about = _about(file)
                if about and (said := ask(about)):
                    return said
            if time.monotonic() > until:
                for file in running:  # they are gone, and something else has their number now
                    file.unlink(missing_ok=True)
            time.sleep(0.5)  # it may be starting again, with a new version
        if said := ask(self._start()):
            return said
        raise NotThere("Open Maker started, but does not answer. Start it in the Terminal with open-maker, and try again.")

    def _ask(self, about: dict[str, str], body: bytes) -> dict[str, Any] | None:
        """``None`` if nobody is there who knows the word: then nothing was done, and it can be asked again."""

        request = urllib.request.Request(about["tools"], data=body, headers={"Content-Type": "application/json", "X-Maker-Word": about["word"]}, method="POST")
        try:
            with self._direct.open(request, timeout=900) as answer:
                said = json.loads(answer.read())
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404, 405, 501):
                return None
            raise NotThere("Open Maker could not take this. The program may be too long.") from exc
        except (OSError, ValueError) as exc:
            if isinstance(getattr(exc, "reason", exc), ConnectionRefusedError):
                return None
            raise NotThere("Open Maker ended in the middle of this. What was drawn before is saved. Try it once more.") from exc
        if not isinstance(said, dict) or not isinstance(said.get("result"), dict):
            raise NotThere("Open Maker gave an answer that can't be read.")
        return said["result"]

    def _of(self, started: int) -> dict[str, str] | None:
        """The one that was started with this number. On Windows a small program stands before it, so it has another one."""

        if not system.WINDOWS:
            return _about(_file(self.settings, started))
        files = _files(self.settings)
        above = system.parents() if files else {}
        return next(filter(None, (_about(file) for file in files if started in (_pid(file), above.get(_pid(file))))), None)

    def _start(self) -> dict[str, str]:
        self.settings.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.settings / "starting.lock").open("w") as lock:
            system.lock(lock.fileno(), alone=True, wait=True)  # two agents may want it at once, and one Open Maker is enough
            running = next(filter(None, map(_about, _files(self.settings))), None)
            if running:
                return running
            told = self.settings / "background.log"
            private(told, "")
            hidden = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if system.WINDOWS else {}
            with told.open("ab") as out:
                command = [sys.executable, "-I", "-m", "open_maker", "--no-browser", *(["--designs", str(self.designs)] if self.designs else []), "--settings", str(self.settings)]
                process = subprocess.Popen(command, env=_environment(), cwd=self.settings, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True, **hidden)
            until = time.monotonic() + BEGIN_SECONDS
            while time.monotonic() < until and process.poll() is None:
                if about := self._of(process.pid):
                    return about
                time.sleep(0.1)
            last = next((line.strip() for line in reversed(told.read_text(encoding="utf-8", errors="replace").splitlines()) if line.strip()), "nothing")
            if system.WINDOWS:
                system.end(process)  # a small program stands before it, which would leave it running
            else:
                process.terminate()
            raise NotThere(f"Open Maker could not be started. It says: {last[:300]}")


def _environment() -> dict[str, str]:
    passed = {name: value for name, value in os.environ.items() if PASSED_ON.match(name)}
    # As the installer's own command does it, so that this one can be updated as well.
    home = ROOT.parent.parent
    if (ROOT / ".release").is_file() and (home / "open-maker").is_file():
        passed |= {"OPEN_MAKER_HOME": str(home), "OPEN_MAKER_SHARED": str(home / "shared")}
    return {**passed, BACKGROUND: "yes"}


def serve(designs: Path | None, settings: Path) -> int:
    """Until the agent closes the line. Several calls may be under way at once, and none of them holds up the others."""

    link, inside = Link(designs, settings), _started_by_open_maker(settings)
    who, one_by_one = {"name": "another agent"}, threading.Lock()

    def say(number: Any, **what: Any) -> None:
        with one_by_one, contextlib.suppress(BrokenPipeError):
            sys.stdout.buffer.write(json.dumps({"jsonrpc": "2.0", "id": number, **what}, ensure_ascii=False).encode() + b"\n")
            sys.stdout.buffer.flush()

    def call(number: Any, name: Any, given: Any) -> None:
        try:
            arguments = given if isinstance(given, dict) else {}
            if mcp_slices.handles(name, arguments):
                mcp_slices.validate(name, arguments)
            result = link.call(name, {**arguments, "by": who["name"]})
        except MakerError as exc:
            result = {"content": [{"type": "text", "text": mcp_slices.failed(exc.code).text}], "isError": True}
        except Exception as exc:  # the agent has to hear of it, whatever it is  # noqa: BLE001
            says = str(exc) if isinstance(exc, NotThere) else f"Open Maker could not be reached: {type(exc).__name__}: {exc}"
            if mcp_slices.handles(name, given if isinstance(given, dict) else {}):
                says = mcp_slices.failed("unconfirmed").text
            result = {"content": [{"type": "text", "text": says}], "isError": True}
        say(number, result=result)

    with ThreadPoolExecutor(4, "maker-call") as calls:
        for line in sys.stdin.buffer:
            try:
                message = json.loads(line)
            except ValueError:
                if line.strip():
                    say(None, error={"code": -32700, "message": "That was not readable."})
                continue
            if not isinstance(message, dict) or "id" not in message or "method" not in message:
                continue  # a notification, which needs no answer
            number, method, given = message["id"], message["method"], message.get("params")
            given = given if isinstance(given, dict) else {}
            if method == "initialize":
                client = given.get("clientInfo")
                who["name"] = _called(client if isinstance(client, dict) else {}) or who["name"]
            if method == "tools/call" and not inside:
                calls.submit(call, number, given.get("name"), given.get("arguments"))
            elif (result := _answer(method, given, inside=inside)) is not None:
                say(number, result=result)
            else:
                say(number, error={"code": -32601, "message": f"Open Maker does not know {json.dumps(method)[:80]}."})
    return 0


def _answer(method: Any, given: dict[str, Any], *, inside: bool) -> dict[str, Any] | None:
    """What needs no Open Maker. So an agent that only starts up does not start one."""

    if method == "initialize":
        asked = given.get("protocolVersion")
        return {
            "protocolVersion": asked if asked in SPOKEN else SPOKEN[0],
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": NAME, "title": "Open Maker", "version": __version__},
            "instructions": INSIDE if inside else ABOUT,
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [] if inside else TOOLS}
    if method == "resources/list":
        return {"resources": [] if inside else [
            {"uri": GUIDE, "name": "how-to-draw", "title": "How to draw in Open Maker", "mimeType": "text/markdown"},
            {"uri": mcp_slices.GUIDE, "name": "how-to-slice", "title": "Slice a saved design locally", "mimeType": "text/markdown"},
        ]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and not inside and given.get("uri") == mcp_slices.GUIDE:
        page = INSTRUCTIONS.with_name("how-to-slice.md").read_text(encoding="utf-8")
        return {"contents": [{"uri": mcp_slices.GUIDE, "mimeType": "text/markdown", "text": page}]}
    if method == "resources/read" and not inside and given.get("uri") == GUIDE:
        return {"contents": [{"uri": GUIDE, "mimeType": "text/markdown", "text": how_to_draw()}]}
    return None


def _called(client: dict[str, Any]) -> str:
    """The agent's name, as it stands beside a design. The Claude app says "local-agent-mode-plugin:open-maker:open-maker" of itself."""

    name = _one_line(client.get("title")) or _one_line(client.get("name"))
    return "Claude" if name.startswith("local-agent-mode") else name


def _one_line(text: Any, longest: int = 60) -> str:
    return " ".join("".join(letter if letter.isprintable() else " " for letter in text).split())[:longest] if isinstance(text, str) else ""

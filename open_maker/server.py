"""The page and its few addresses, for this computer alone.

It listens on 127.0.0.1 only. A request that comes from another website, or under another name for this computer, is
refused, and the page itself may load and call nothing but this server.
"""

from __future__ import annotations

import contextlib
import hmac
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlsplit

from . import SOURCE, __version__, brought, files, relief, spot
from .ai import AIs
from .ai.tools import ToolDoor
from .designs import Design, Designs, Version, is_link, now
from .engine import Drawing, Engine
from .engine.errors import MakerError, envelope, error_payload
from .engine.geometry import is_number
from .engine.native import Native
from .engine.program import given_well
from .filaments.ours import dress
from .filaments.shelf import CARD, Filaments
from .filaments.tool import as_the_program_says
from .folder import WHICH, Folder, shown, usual
from .lithophanes import Lithophanes
from .moving import Moving
from .ours import OurDesigns
from .parts import named
from .parts import page as several
from .parts import turn as parts
from .plugins import Plugins
from .product_lines import ProductLines
from .roots import FIRST, Roots
from .scene import says as scenes
from .scene.plays import Plays
from .settings import Settings
from .steps import page as steps
from .turn import BY_HAND, OVER, Turn, changed, describe, may_run, set_by_hand
from .updates import SIX_HOURS, Updates

API = 1  # goes up only when an older page or app could not work with this server any more
PRINT_PAGE = "https://afterlight.engineering/custom"  # where "Have it printed" leads. Empty, and there is no button
APP_HEADER = "X-Afterlight-App"
PAGE = Path(__file__).with_name("page")
MAX_BODY, MAX_MESSAGE = 7_500_000, 4_000
STOP_SECONDS = 15
_SHAPE_FILE = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)\.(stl|3mf|step|py|stands)\Z")
_ONE_VERSION = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)\Z")
_OUR_PICTURE = re.compile(r"/api/ours/([a-z0-9-]+)/([a-z]+)\Z")
_LINE_PICTURE = re.compile(r"/api/lines/([a-z0-9-]+)/([a-z]+)\Z")
_ONE_DESIGN = re.compile(r"/api/designs/([a-z0-9-]+)\Z")
_LITHOPHANE = re.compile(r"/api/lithophanes/([0-9a-f]{12})(\.png|/photo)\Z")
_CHOICE_PICTURE = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)/choices/([A-Za-z][A-Za-z0-9_]{0,63})/(\d{1,2})\.png\Z")
SAFE = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}


def _some(given: Any) -> list[str]:
    if not isinstance(given, list) or not 0 < len(given) <= 1000 or not all(isinstance(one, str) for one in given):
        raise MakerError(422, "none_chosen", "Choose one or more designs.")
    return list(dict.fromkeys(given))


class Maker:
    """Everything that outlives one request. ``designs`` is only for who starts it with a folder of their own choice: else it is the one that was chosen on the page, or the usual one."""

    def __init__(self, designs: Path | None, settings: Path) -> None:
        self.engine: Engine = Native()
        self.settings = Settings(settings)
        kept = self.settings.get("designs")
        kept = kept if isinstance(kept, dict) and isinstance(kept.get("folder"), str) else {}
        self.given = designs is not None
        where = designs or (Path(kept["folder"]) if kept else usual())
        self.designs = Designs(where, self.settings.mark_key(), kept.get("mark") if kept.get("folder") == str(where) else None)
        self.moving = Moving(self.engine, self.designs)
        self.plays = Plays(self.engine, self.designs)
        self.brought = brought.Brought(self.designs, self.settings.folder)
        self.lithophanes = Lithophanes(self.settings.folder / "lithophanes", self.brought)
        self.engine.photos = self.lithophanes.grey
        self.plugins = Plugins(self.settings)
        self.filaments = Filaments(self.settings, self.designs)
        self.plugins.build_in(CARD, lambda: self.filaments.on, self.filaments.switch)
        self.updates = Updates(self.settings, idle=lambda: not self.turns and not self.engine.at_work)
        self.ours = OurDesigns(self.settings)
        self.lines = ProductLines()
        self.door = ToolDoor()
        self.ais = AIs(self.settings, self.plugins, self.door, self.engine)
        self.turns: dict[str, Turn] = {}  # one for each design that an AI is working on
        self._lock = threading.Lock()
        self.folder = Folder(self.settings, self.designs, self._stand_still, given=self.given)
        self.roots = Roots(self.settings, self.designs, shown)
        self.folder.sweep()

    def about(self) -> dict[str, Any]:
        reason = self.engine.why_not()
        if self.ours.state() == "missing":
            self.ours.soon()
        return {
            "version": __version__, "source": SOURCE, "api": API, "busy": bool(self.turns) or self.engine.at_work, "draws": reason is None, "why_not": reason, "designs_folder": shown(self.designs.folder), "designs": self.folder.describe(), "knows": self.designs.knows(), "knows_chars": Designs.MAX_KNOWS,
            "ais": self.ais.describe(), "facings": spot.FACINGS, "message_chars": MAX_MESSAGE, "takes": self.brought.limits(),
            "update": self.updates.describe(), "plugins_busy": self.plugins.at_work, "print_page": PRINT_PAGE or None, "lines": self.lines.all(), "examples": [one for one in self.ours.all() if one["name"] not in self.lines.names()], "examples_state": self.ours.state(), "examples_on": self.ours.on, "filaments": self.filaments.on,
        }  # fmt: skip

    def whole(self, design: Design) -> dict[str, Any]:
        """A design as the page opens it."""

        version = self.designs.shown(design)
        shown = describe(self.designs, design, version) if version else None
        turn = self.turns.get(design.id)  # before the talk is read: at its end a turn is kept there first
        talk = [*self.designs.talk(design), *(turn.so_far() if turn else [])]
        return {"design": design.describe(), "version": shown, "talk": talk, "busy": turn is not None, "permission": turn.waits if turn else None}

    def step(self, design: Design, version: Version) -> bytes:
        """The exact shape. It is made when somebody wants it for the first time, and then it lies beside the STL."""

        file = version.folder / "part.step"
        if file.is_file() and not is_link(file):
            return file.read_bytes()
        name = files.file_name(design.title, version.number, "step").removesuffix(".step")
        step = self.engine.step(may_run(version).code, version.sizes, name)
        with contextlib.suppress(MakerError):  # the designs are being moved: then it is made anew the next time
            self.designs.keep_with(design, version.number, "part.step", step)
        return step

    # One message

    def say(self, given: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
        message = given.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE:
            raise MakerError(422, "bad_message", f"Write a message of 1 to {MAX_MESSAGE} letters.")
        (ai, how), where = self.ais.for_a_turn(), spot.spot(given.get("spot"))
        items = self.brought.check(given.get("files"))
        design = self.designs.new(message, *_folder(given)) if given.get("design") is None else self.designs.open(given["design"])
        if given.get("shown") is not None:
            self.designs.show(design, given["shown"])
        turn = Turn(self.engine, self.designs, design, self.plugins, message.strip(), where)
        with self._lock:
            if self.designs.moving:
                raise MakerError(409, "moving", "Your designs are being moved right now. Try it again in a moment.")
            if design.id in self.turns:
                raise MakerError(409, "busy", "Your AI is still working on this design.")
            turn.along = self.brought.along(design, items)
            self.turns[design.id] = turn
        if self.engine.why_not() is None:
            self.engine.soon()  # the library loads while the AI thinks

        begun = time.monotonic()

        def work() -> None:
            try:
                self.ais.work(ai, how, turn)
            except MakerError as exc:
                turn.fail(str(exc))
            except Exception as exc:  # what went wrong stays on this computer, in the Terminal
                print(f"[open-maker] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                turn.fail("Your AI stopped unexpectedly. Send the message again. The Terminal shows why.")
            finally:
                turn.seconds = round(time.monotonic() - begun)
                if turn.stopped and not turn.trouble:
                    turn.fail("You stopped it.")
                self._keep(turn, ai.id)
                turn.events.put(OVER)

        # Its first words go out before anything can fail, so the page knows which design this is.
        turn.tell("begun", design=design.describe())
        threading.Thread(target=work, name="maker-turn", daemon=True).start()
        return self._events(turn)

    @staticmethod
    def _events(turn: Turn) -> Iterator[tuple[str, dict[str, Any]]]:
        """As it happens. When the page goes away the AI goes on, and the page finds its work when it comes back."""

        while (event := turn.events.get()) is not OVER:
            yield event
        yield "over", {"design": turn.design.describe(), "seconds": turn.seconds, "next": turn.next}

    def _keep(self, turn: Turn, ai: str) -> None:
        asked, answer = turn.so_far()
        kept = {**answer, "ai": ai, "at": now(), "lines": [line for line in turn.lines if line["status"] != "now"]}
        trouble = "You stopped it." if turn.stopped and not turn.trouble else turn.trouble
        try:
            self.designs.say(turn.design, {**asked, "at": now()}, {**kept, **({"trouble": trouble} if trouble else {})})
        except MakerError as exc:
            turn.fail(str(exc))
        finally:
            with self._lock:
                self.turns.pop(turn.design.id, None)

    def listed(self) -> dict[str, Any]:
        return {"designs": self._with_turns(self.designs.all()), "roots": self.roots.describe(), "deleted_ones": self.designs.deleted_ones(), "reading": self.designs.reading}

    def _with_turns(self, listed: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{**one, "busy": one["id"] in self.turns} for one in listed]

    def _stand_still(self) -> None:
        """For a move: nobody is in the middle of something, and nobody begins anything before it is over."""

        with self._lock:
            if self.turns or self.engine.at_work:
                raise MakerError(409, "busy", "Something is being drawn right now. Wait until it is done, and try again.")
            self.designs.moving = True

    def _several(self, given: dict[str, Any]) -> list[Design]:
        return [self.designs.open(one) for one in _some(given.get("designs"))]

    def _put(self, designs: list[Design], root: Any, inside: Any) -> dict[str, Any]:
        """All of them or none, as far as one can know before. A disk may still get full in the middle: then it says which ones have
        gone, so that the page can say so, and take them back."""

        def rests(design: Design) -> None:
            if design.id in self.turns:
                raise MakerError(409, "busy", f"Your AI is still working on “{design.title}”. Move it when it is done.")

        for design in designs:
            rests(design)
        self.designs.may_put(designs, root, inside)
        moved: list[str] = []
        for design in designs:
            try:
                rests(design)  # to another disk it takes a while
                self.designs.put(design, root, inside)
            except MakerError as exc:
                if not moved:
                    raise
                return {"moved": moved, "trouble": str(exc)}
            moved.append(design.id)
        return {"moved": moved, "trouble": ""}

    def _delete(self, designs: list[Design]) -> dict[str, Any]:
        """An AI that works on one of them is stopped first."""

        at_work = [design.id for design in designs if design.id in self.turns]
        for one in at_work:
            if turn := self.turns.get(one):
                turn.stop()
        until = time.monotonic() + STOP_SECONDS
        while any(one in self.turns for one in at_work):
            if time.monotonic() > until:
                raise MakerError(409, "busy", "Your AI is still working on it and does not stop. Try it again in a moment.")
            time.sleep(0.05)
        return {"deleted": [self.designs.delete(design) for design in designs], "stopped": len(at_work)}

    def _turn(self, given: dict[str, Any]) -> Turn:
        turn = self.turns.get(str(given.get("design")))
        if turn is None:
            raise MakerError(404, "nobody_works", "No AI is working on this design.")
        return turn

    def _panel(self, given: dict[str, Any]) -> relief.Lithophane:
        """The panel that the photo ``given["photo"]`` of a version goes into."""

        design = self.designs.open(given.get("design"))
        version = self.designs.version(design, given.get("number") or design.shown)
        into = version.schema.get(str(given.get("photo")), {}).get("lithophane")
        held = given.get("sizes")  # changed on the page and not saved yet, as a larger lamp: its panel is that of their drawing
        if isinstance(held, dict) and any(version.sizes.get(name) != value for name, value in held.items()):
            sizes, _bent = _by_hand(may_run(version), {"sizes": held})
            drawing = self.moving.drawn(version.code, {**version.sizes, **sizes})
            reliefs = [part.relief for part in drawing.parts if into and part.name.casefold() == into.casefold()]
        else:
            reliefs = [part.get("relief") for part in version.parts if into and part["name"].casefold() == into.casefold()]
        said = next(iter(reliefs), None)
        if not said:
            raise MakerError(422, "no_panel", "This design has no panel for a photo.")
        return relief.lithophane(said)

    # What the page asks for

    def post(self, path: str, given: dict[str, Any]) -> dict[str, Any]:
        if path == "/api/stop":
            self._turn(given).stop()
            return {}
        if path == "/api/permission":
            self._turn(given).answer(given.get("id"), given.get("option"))
            return {}
        if path.startswith("/api/files/"):
            return self.brought.post(path, given)
        if path == "/api/lithophanes":
            return {"lithophanes": self.lithophanes.cards(self._panel(given))}
        if path == "/api/lithophanes/add":
            shape = self._panel(given)
            return {"lithophane": self.lithophanes.add(str(given.get("file")), shape, _size_of(given)), "lithophanes": self.lithophanes.cards(shape)}
        if path == "/api/lithophanes/look":
            return self.lithophanes.look(given.get("id"), given.get("framing"), self._panel(given))
        if path == "/api/lithophanes/change":
            shape = self._panel(given)
            return {"lithophane": self.lithophanes.change(given.get("id"), given.get("framing"), shape, anew=given.get("anew") is True, size=_size_of(given)), "lithophanes": self.lithophanes.cards(shape)}
        if path == "/api/lithophanes/remove":
            self.lithophanes.remove(given.get("id"))
            return {"lithophanes": self.lithophanes.cards(self._panel(given))}
        if path == "/api/examples":
            title, drawn = self.ours.drawn(given.get("name"))
            untouched = self.designs.untouched(drawn.program)
            if untouched:
                return self.whole(untouched)
            design = self.designs.new(title, *_folder(given))
            self.designs.add(design, drawn, "A design of ours to start from")
            dress(self.filaments, design, next((one["colour"] for one in self.ours.all() if one["name"] == given["name"]), ""))
            return self.whole(design)
        if path == "/api/lines":
            title, program, colour = self.lines.program(given.get("name"))
            untouched = self.designs.untouched(program)
            if untouched:
                return self.whole(untouched)
            design = self.designs.new(title, *_folder(given))
            version = self.designs.add(design, self.engine.draw(program, None), "A product line of ours to start from")
            as_the_program_says(self.filaments, design, version.parts)  # the colours its program gives its parts, and those it locks
            dress(self.filaments, design, colour)  # and, if its line says one, the colour of the rest
            return self.whole(design)
        if path in ("/api/resize", "/api/unsaved"):
            design = self.designs.open(given.get("design"))
            before = may_run(self.designs.version(design, given.get("number")))
            sizes, bent = _by_hand(before, given)
            if path == "/api/resize":
                return self._added(design, self._resized(design, before, sizes, bent))
            self.designs.change(design, before.number, sizes, bent)
            return {}
        if path == "/api/settle":
            design = self.designs.open(given.get("design"))
            self._settle(design)
            return {"number": design.shown}
        if path == "/api/moving":
            return self.moving.draw(given)
        if path == "/api/in-use":
            return self.plays.ask(given)
        if path == "/api/in-use/scene":
            return {"scene": scenes.kept(self.designs, self.designs.open(given.get("design")))}
        if path == "/api/moves":
            return {"slopes": self.ours.moves(self.designs.version(self.designs.open(given.get("design")), given.get("number")).code)}
        if path == "/api/program":
            design = self.designs.open(given.get("design"))
            code = given.get("code")
            before = self.designs.version(design, design.shown) if design.shown else None
            drawn = self.engine.draw(code, set_by_hand(before, code) if before else None)
            version = self.designs.add(design, drawn, BY_HAND, named.left_so(drawn.parts, before.parts, before.bent) if before else None)
            as_the_program_says(self.filaments, design, version.parts)
            return self._added(design, version)
        if path == "/api/show":
            design = self.designs.open(given.get("design"))
            return self._added(design, self.designs.show(design, given.get("number")))
        if path == "/api/check":
            design = self.designs.open(given.get("design"))
            return {"rows": parts.rows(self.designs, design, self.designs.version(design, given.get("number")))}
        if path == "/api/rename":
            design = self.designs.open(given.get("design"))
            self.designs.rename(design, given.get("title"), by_hand=True)
            return {"design": design.describe()}
        if path == "/api/designs/duplicate":
            design = self.designs.open(given.get("design"))
            self._settle(design)
            return {"design": self.designs.duplicate(design).id, **self.listed()}
        if path == "/api/designs/archive":
            for design in self._several(given):
                self.designs.archive(design, given.get("archived") is not False)
            return self.listed()
        if path == "/api/designs/delete":
            return {**self._delete(self._several(given)), **self.listed()}
        if path == "/api/deleted":
            return {"deleted": self.designs.deleted()}
        if path == "/api/deleted/back":
            return {"back": [self.designs.bring_back(key) for key in _some(given.get("deleted"))], **self.listed()}
        if path == "/api/deleted/remove":
            for key in _some(given.get("deleted")):
                self.designs.remove(key)
            return {"deleted": self.designs.deleted()}
        if path.startswith(("/api/folders/", "/api/roots/")):
            return self._explore(path, given)
        if path == "/api/folder/ask":
            chosen = self.folder.ask()
            return {"plan": self.folder.plan(chosen) if chosen else None}
        if path == "/api/folder/plan":  # an app has asked with a window of its own
            return {"plan": self.folder.plan(given.get("folder"))}
        if path == "/api/folder/use":
            return {**self.folder.use(given.get("folder"), given.get("move")), "designs": self.folder.describe()}
        if path == "/api/knows":
            return {"knows": self.designs.know(given.get("text"))}
        if path == "/api/folder/noted":
            self.folder.note = None
            return {}
        if path == "/api/folder":
            self.designs.has_to_be_there()
            self.designs.folder.mkdir(parents=True, exist_ok=True)
            _in_finder(self.designs.open(given["design"]).folder if given.get("design") else self.designs.folder)
            return {}
        if path == "/api/ai":
            self.ais.change(given)
            return {"ais": self.ais.describe()}
        if path == "/api/ai/look":
            self.ais.look()
            return {"ais": self.ais.describe()}
        if path == "/api/ai/test":
            self.ais.test(given.get("id"))
            return {"ais": self.ais.describe()}
        if path == "/api/plugins/install":
            return {"plugins": self.plugins.install(given.get("name"), given.get("repo"))}
        if path == "/api/plugins/remove":
            return {"plugins": self.plugins.remove(given.get("name"))}
        if path == "/api/plugins/stop":
            return {"plugins": self.plugins.stop(given.get("name"))}
        if path == "/api/plugins/allow":
            return {"plugins": self.plugins.allow(given.get("name"), given.get("yes"))}
        if path == "/api/plugins/switch":
            return {"plugins": self.plugins.switch(given.get("name"), given.get("yes"))}
        if path.startswith("/api/filaments"):
            return self.filaments.post(path.removeprefix("/api/filaments"), given)
        if path == "/api/updates":
            self.updates.switch(given.get("on"))
            return self.updates.describe()
        if path == "/api/ours":
            self.ours.switch(given.get("on"))
            return {"on": self.ours.on}
        if path == "/api/updates/look":  # somebody pressed the button, or the page is open for long
            self.updates.soon(0 if given.get("now") is True else SIX_HOURS)
            return self.updates.describe()
        raise MakerError(404, "not_found", "Open Maker has no such address.")

    def _explore(self, path: str, given: dict[str, Any]) -> dict[str, Any]:
        """The folders on the page "My projects"."""

        root, inside, name = given.get("root"), given.get("path"), given.get("name")
        if path == "/api/folders/look":
            here = self.designs.look(root, inside)
            return {**here, "designs": self._with_turns(here["designs"])}
        if path == "/api/folders/new":
            return {"path": self.designs.new_folder(root, inside, name), **self.listed()}
        if path == "/api/folders/rename":
            return {"path": self.designs.rename_folder(root, inside, name), **self.listed()}
        if path == "/api/folders/remove":
            self.designs.remove_folder(root, inside)
            return self.listed()
        if path == "/api/folders/show":
            _in_finder(self.designs.folder_of(root, inside))
            return {}
        if path == "/api/folders/put":
            return {**self._put(self._several(given), root, inside), **self.listed()}
        if path in ("/api/roots/ask", "/api/roots/add"):
            chosen = self.folder.ask(WHICH) if path == "/api/roots/ask" else given.get("folder")
            return {"added": self.roots.add(chosen) if chosen else None, **self.listed()}
        if path == "/api/roots/remove":
            self.roots.remove(root)
            return self.listed()
        raise MakerError(404, "not_found", "Open Maker has no such address.")

    def _resized(self, design: Design, before: Version, sizes: dict[str, float], bent: dict[str, float]) -> Version:
        """One version with everything that somebody changed by hand. Bending alone changes no shape, so nothing is drawn for it."""

        if sizes:
            drawn = self.moving.drawn(before.code, {**before.sizes, **sizes})
        else:
            triangles = self.designs.triangles(design, before)
            drawn = Drawing(before.code, before.schema, before.sizes, triangles, before.stl, tuple(before.notes), named.of(before.parts, triangles), before.bought_parts())
        left = named.left_so(drawn.parts, before.parts, {**before.bent, **bent})
        stand = {part.name: left.get(part.name, part.bends["at"]) for part in drawn.parts if part.bends and part.name in bent}  # with other sizes a joint may go less far
        version = self.designs.add(design, drawn, changed(before, sizes, stand), left, saves=before.number)
        as_the_program_says(self.filaments, design, version.parts)  # another pick may show a part that is printed in another colour
        return version

    def _settle(self, design: Design) -> None:
        """Whoever takes a design along takes it as they saw it last. What they had not saved becomes a version."""

        change = design.unsaved.get(str(design.shown))
        if change:
            before = may_run(self.designs.version(design, design.shown))
            self._resized(design, before, *_by_hand(before, change))

    def _added(self, design: Design, version: Any) -> dict[str, Any]:
        return {"design": design.describe(), "version": describe(self.designs, design, version)}


def _folder(given: dict[str, Any]) -> tuple[Any, Any]:
    """Where a new design belongs: into the folder that is open, or else into the first one."""

    return given.get("root", FIRST), given.get("path", "")


def _in_finder(folder: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", str(folder)], check=False)
    elif sys.platform == "win32":
        os.startfile(folder)  # noqa: S606 - a folder of the designs, in the Explorer


COLOURS_SEEN = "-colours"  # what the page saw of the colours, so that a picture's address changes with them. Nothing reads it


def _colours(design: Design) -> dict[str, str]:
    """What the person chose to print parts in: the filament of each part that has one of its own, by name, and the design's as "".
    A part without either is in the colour its program says (``Native.picture_of_choice``)."""

    found = {name: one["hexes"][0] for name, one in design.dressed.items() if one.get("hexes")}
    return {**found, **({"": design.filament["hexes"][0]} if design.filament and design.filament.get("hexes") else {})}


def _size_of(given: dict[str, Any]) -> float | None:
    """The size a lithophane is made at, as the page says it: what the choice that sets its panel stands at (``sized_by``)."""

    size = given.get("size")
    return float(size) if is_number(size) else None


def _held(version: Version, query: str) -> dict[str, float | str]:
    """The sizes that the page holds and hasn't saved yet, as its address carries them: words for a text, numbers for the rest."""

    held: dict[str, float | str] = {}
    for name, said in parse_qsl(query, keep_blank_values=True):
        if name == COLOURS_SEEN:
            continue
        spec = version.schema.get(name)
        if spec is None or "picks" in spec:
            raise MakerError(422, "validation_error", f"This design has no size called {name[:64]} that changes its parts.")
        try:
            held[name] = said if "text" in spec else float(said)
        except ValueError:
            raise MakerError(422, "validation_error", f"{name[:64]} needs a number.") from None
    return held


def _by_hand(before: Version, given: dict[str, Any]) -> tuple[dict[str, float], dict[str, float]]:
    """The sizes and the joints that somebody set, as long as this version has them."""

    sizes, bent, joints = given.get("sizes"), given.get("bent", {}), {part["name"] for part in before.parts if part["bends"]}
    if not isinstance(sizes, dict) or not all(name in before.sizes and given_well(before.schema.get(name, {}), value) for name, value in sizes.items()):
        raise MakerError(422, "bad_sizes", "Give each size as a number, and each text as words.")
    if not isinstance(bent, dict) or not all(name in joints and is_number(value) for name, value in bent.items()):
        raise MakerError(422, "bad_joints", "Give each joint as a number of degrees.")
    return sizes, bent


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"

    def log_message(self, _format: str, *_given: Any) -> None:
        return

    def _send(self, status: int, kind: str, body: bytes, **more: str) -> None:
        self.send_response(status)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in {**SAFE, "Cache-Control": "no-store", **{name.replace("_", "-"): value for name, value in more.items()}}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))

    def _from_here(self) -> None:
        """Only this computer, under its own name, and no other website that is open in the same browser."""

        if self.server.secret and self.path != "/tools" and not hmac.compare_digest(self.headers.get(APP_HEADER) or "", self.server.secret):
            raise MakerError(403, "not_from_the_app", "This Open Maker belongs to an app and answers only to it.")
        names = {f"{name}:{self.server.server_port}" for name in (("127.0.0.1",) if self.server.secret else ("127.0.0.1", "localhost"))}
        if (self.headers.get("Host") or "").lower() not in names:
            raise MakerError(403, "not_here", "Open Open Maker at http://127.0.0.1.")
        origin = self.headers.get("Origin")
        if (origin is not None and origin.lower() not in {f"http://{name}" for name in names}) or self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            raise MakerError(403, "not_from_here", "Only Open Maker's own page may ask for this.")

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._from_here()
            self._get(unquote(self.path.split("?", 1)[0]))
        except MakerError as exc:
            self._json(exc.status, error_payload(exc))

    def _get(self, path: str) -> None:
        maker = self.server.maker
        if path == "/api/health":
            self._json(200, envelope(data=maker.about()))
        elif path == "/api/designs":
            self._json(200, envelope(data=maker.listed()))
        elif path == "/api/plugins":
            self._json(200, envelope(data={"plugins": maker.plugins.all()}))
        elif found := _OUR_PICTURE.match(path):
            self._send(200, "image/webp", maker.ours.picture(found[1], found[2]), Cache_Control="private, max-age=31536000, immutable")  # its address holds what is in it
        elif found := _LINE_PICTURE.match(path):
            self._send(200, "image/webp", maker.lines.picture(found[1], found[2]), Cache_Control="private, max-age=31536000, immutable")
        elif found := _LITHOPHANE.match(path):
            self._send(200, "image/png", maker.lithophanes.picture(found[1])) if found[2] == ".png" else self._send(200, *maker.lithophanes.photo(found[1]))
        elif found := brought.ADDRESS.match(path):
            got = maker.brought.get(found["design"], found["id"])
            self._json(200, envelope(data=got)) if isinstance(got, dict) else self._send(200, *got)
        elif path == "/api/filaments":
            self._json(200, envelope(data=maker.filaments.about()))
        elif found := _ONE_DESIGN.match(path):
            self._json(200, envelope(data=maker.whole(maker.designs.open(found[1]))))
        elif found := _ONE_VERSION.match(path):
            design = maker.designs.open(found[1])
            self._json(200, envelope(data=describe(maker.designs, design, maker.designs.version(design, int(found[2])))))
        elif found := _SHAPE_FILE.match(path):
            design = maker.designs.open(found[1])
            version = maker.designs.version(design, int(found[2]))
            kind, content = {
                "stl": lambda: ("model/stl", version.stl),
                "stands": lambda: ("model/stl", parts.stands(maker.designs, design, version)),
                "3mf": lambda: ("model/3mf", parts.three_mf(maker.designs, design, version)),
                "step": lambda: ("model/step", maker.step(design, version)),
                "py": lambda: ("text/x-python; charset=utf-8", version.code.encode("utf-8")),
            }[found[3]]()
            name = files.file_name(design.title, version.number, found[3])
            whose = {"Open_Maker_Parts": quote(json.dumps([[part["name"], part["triangles"]] for part in version.parts]))} if found[3] == "stands" and version.parts else {}  # so that the small picture knows which colour goes where
            self._send(200, kind, content, **whose, Content_Disposition=f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}")
        elif found := _CHOICE_PICTURE.match(path):
            design = maker.designs.open(found[1])
            version = may_run(maker.designs.version(design, int(found[2])))
            held = _held(version, urlsplit(self.path).query)
            picture = maker.engine.picture_of_choice(version.code, {**version.sizes, **held}, found[3], int(found[4]), _colours(design))
            self._send(200, "image/png", picture, Cache_Control="private, max-age=3600") if picture else self._send(204, "image/png", b"")  # its address names the version and the sizes that are not saved yet, so it stays what it is
        elif found := several.answer(maker.designs, path) or steps.answer(maker.designs, path):
            self._send(200, found[0], found[1], **found[2])
        elif path.startswith("/api/") or path == "/tools":
            raise MakerError(404, "not_found", "Open Maker has no such address.")
        else:
            self._page(path)

    def _page(self, path: str) -> None:
        root = PAGE.resolve()
        file = (root / path.lstrip("/")).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            file = root / "index.html"
        if not file.is_file():
            raise MakerError(404, "no_page", "The page was not built. See CONTRIBUTING.md.")
        if file.name == "index.html":  # somebody is here
            self.server.maker.updates.soon()
            self.server.maker.ours.soon()
            if self.server.maker.engine.why_not() is None:
                self.server.maker.engine.soon()  # the drawing library is loaded while they read
        lasts = "public, max-age=31536000, immutable" if "assets" in file.parts else "no-cache"
        self._send(200, mimetypes.guess_type(file.name)[0] or "application/octet-stream", file.read_bytes(), Cache_Control=lasts)

    def _body(self) -> dict[str, Any]:
        if (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower() != "application/json":
            raise MakerError(415, "not_json", "Send it as application/json.")
        length = self.headers.get("Content-Length") or ""
        if not length.isascii() or not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            raise MakerError(413, "too_large", "That is more than Open Maker takes at once.")
        try:
            given = json.loads(self.rfile.read(int(length)))
        except ValueError as exc:
            raise MakerError(400, "not_json", "That was not readable.") from exc
        if not isinstance(given, dict):
            raise MakerError(400, "not_json", "That was not readable.")
        return given

    def _file(self) -> None:
        """A file as it is. Another website can't send this type without asking first, and it would be refused."""

        if self.headers.get("Content-Type") != "application/octet-stream":
            raise MakerError(415, "not_a_file", "Send it as application/octet-stream.")
        self._json(200, envelope(data=self.server.maker.brought.take_in(self.headers.get("X-File-Name"), self.headers.get("Content-Length"), self.rfile)))

    def do_POST(self) -> None:  # noqa: N802
        maker, path = self.server.maker, self.path.split("?", 1)[0]
        try:
            self._from_here()
            if path == "/api/files":
                return self._file()
            word = self.headers.get("X-Maker-Word")
            given = self._body()
            if path == "/tools":
                if not maker.door.knows(word):
                    raise MakerError(403, "wrong_word", "These tools belong to a message that is over.")
                answer = maker.door.hear(str(word), given)
                self._json(200, answer) if answer else self._send(202, "application/json", b"")
            elif path == "/api/update":
                if given.get("relaunch") is True:
                    maker.updates.relaunch(self.server.start_again)
                else:
                    maker.updates.bring(pressed=True)
                self._json(200, envelope(data=maker.updates.describe()))
            elif path == "/api/say":
                self._stream(maker.say(given))
            else:
                self._json(200, envelope(data=maker.post(path, given)))
        except MakerError as exc:
            self.close_connection = True  # what was refused may not have been read to its end, and nothing may follow it
            self._json(exc.status, error_payload(exc))
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:
            print(f"[open-maker] {path}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            self._json(500, error_payload(MakerError(500, "went_wrong", "Something went wrong in Open Maker. The Terminal shows what.")))

    def _stream(self, events: Iterator[tuple[str, dict[str, Any]]]) -> None:
        self.close_connection = True
        self.send_response(200)
        for name, value in {**SAFE, "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store", "Connection": "close"}.items():
            self.send_header(name, value)
        self.end_headers()
        try:
            for kind, what in events:
                self.wfile.write(f"event: {kind}\ndata: {json.dumps(what, separators=(',', ':'), ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            events.close()  # type: ignore[attr-defined]


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # so many may knock at once. With the usual five, a busy Mac turned some away, and a window came up without its styles

    def __init__(self, port: int, maker: Maker, secret: str = "") -> None:
        self.maker = maker  # first: when the port is taken, the line below closes the server again
        super().__init__(("127.0.0.1", port), Handler)
        self.again = False  # after it has ended: start once more, with the version that was just installed
        self.secret = secret  # set when an app started it: then every request has to carry it
        maker.door.address = f"http://127.0.0.1:{self.server_port}/tools"

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/"

    def start_again(self) -> None:
        """As soon as nobody is in the middle of something."""

        while self.maker.turns or self.maker.engine.at_work or self.maker.designs.moving or self.maker.plugins.at_work:
            time.sleep(0.5)
        self.again = True
        self.shutdown()

    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exception(), ConnectionError):  # a browser that goes away is no error of ours
            super().handle_error(request, client_address)

    def server_close(self) -> None:
        super().server_close()
        # Everything that it started ends with it: the AI's program, its helpers and the box.
        self.maker.ais.close()
        for turn in list(self.maker.turns.values()):
            turn.stop()
        self.maker.engine.close()
        self.maker.brought.close()
        until = time.monotonic() + 6
        while self.maker.turns and time.monotonic() < until:
            time.sleep(0.05)

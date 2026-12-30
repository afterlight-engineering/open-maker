"""The page and its few addresses, for this computer alone.

It listens on 127.0.0.1 only. A request that comes from another website, or under another name for this computer, is
refused, and the page itself may load and call nothing but this server. Only ``phone.py`` listens in the local network, and
only while somebody shows a design on their phone.
"""

from __future__ import annotations

import contextlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from array import array
from collections.abc import Iterator, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote

from . import SOURCE, __version__, brought, files, hosted, outside, spot
from .ai import AIs, looking_up
from .ai.api_key import ApiKey
from .ai.ours_ai import Session
from .ai.tools import ASKED_AT, ToolDoor
from .designs import Design, Designs, Version, is_link, now
from .edits import Edit, wanted
from .engine import Drawing, Engine
from .engine.errors import MakerError, envelope, error_payload
from .engine.geometry import is_number
from .engine.native import Native
from .engine.program import ROUNDED_LOFT, params_for, submitted, validate_source
from .filaments.ours import dress
from .filaments.shelf import CARD, Filaments
from .folder import WHICH, Folder, shown, usual
from .moving import Moving
from .ours import OurDesigns
from .parts import named
from .parts import page as several
from .parts import turn as parts
from .phone import Phone
from .plugins import Plugins
from .printers import covers, printer, slicers
from .printing.registry import Registry
from .printing.saved import SavedSlice
from .printing.slicing import Slicing, factories
from .roots import FIRST, Roots
from .scene import says as scenes
from .scene.plays import Plays
from .settings import Settings
from .signing_in import BACK, DOOR
from .steps import page as steps
from .turn import BY_HAND, OVER, Turn, changed, describe, may_run, set_by_hand
from .updates import SIX_HOURS, Updates
from .words import understood

API = 1  # goes up only when an older page or app could not work with this server any more
PRINT_PAGE = "https://afterlight.engineering/custom"  # where "Order a print" leads. Empty, and there is no button
APP_HEADER = "X-Afterlight-App"
FOR_AN_AI = ("/tools", ASKED_AT)  # its own program comes there, with the word of one message (ai/tools.py)
WORD = "word="  # in an address, for a browser that isn't known yet
KNOWN_SECONDS = 365 * 24 * 3600
REST_SECONDS = 2.0  # so long the rest of something that was refused may still come in
_MAY_OPEN = re.compile(r"/(open/[a-z0-9-]+)?\Z")  # where one may arrive with a word
PAGE = Path(__file__).with_name("page")
# Said here, and not asked of the system: on Windows another program may have changed what it says of .js, and the page stayed empty.
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".webp": "image/webp", ".png": "image/png", ".txt": "text/plain; charset=utf-8"}
MAX_BODY, MAX_MESSAGE = 7_500_000, 4_000
STOP_SECONDS = 15
_SHAPE_FILE = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)\.(stl|3mf|step|py|stands)\Z")
_ONE_VERSION = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)\Z")
_OUR_PICTURE = re.compile(r"/api/ours/([a-z0-9-]+)/([a-z]+)\Z")
_ONE_DESIGN = re.compile(r"/api/designs/([a-z0-9-]+)\Z")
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
        self.designs.slice_files = lambda design, folder: SavedSlice.owned(self.settings.folder, design, folder)
        self.designs.one_at_a_time = self.settings.folder / "writing.lock"
        self.moving = Moving(self.engine, self.designs)
        self.plays = Plays(self.engine, self.designs)
        self.brought = brought.Brought(self.designs, self.settings.folder)
        self.plugins = Plugins(self.settings, own_computer=not hosted.on())
        self.slicers = Registry(self.plugins, discover=None if hosted.on() else factories)
        self.slicing = Slicing(self)
        self.filaments = Filaments(self.settings, self.designs)
        self.plugins.build_in(CARD, lambda: self.filaments.on, self.filaments.switch)
        self.updates = Updates(self.settings, idle=lambda: not self.turns and not self.engine.at_work and not self.slicing.jobs.busy)
        self.ours = OurDesigns(self.settings)
        self.door = ToolDoor()
        self.outside = outside.Outside()
        self.ais = AIs(self.settings, self.plugins, self.door, self.engine)
        self.turns: dict[str, Turn] = {}  # one for each design that an AI is working on
        self._lock = threading.Lock()
        self.folder = Folder(self.settings, self.designs, self._stand_still, given=self.given)
        self.roots = Roots(self.settings, self.designs, shown)
        self.phone = Phone()
        self.folder.sweep()
        self.port = 0  # the server that shows it says which one
        self.left = hosted.Left(self.ais.key.client)
        self._one = threading.Lock()  # held while the AI that is included works on a message

    def about(self) -> dict[str, Any]:
        reason = self.engine.why_not()
        if self.ours.state() == "missing":
            self.ours.soon()
        return {
            "version": __version__, "source": hosted.source(SOURCE), "api": API, "busy": bool(self.turns) or self.engine.at_work or self.slicing.jobs.busy, "draws": reason is None, "why_not": reason, "designs_folder": shown(self.designs.folder), "designs": self.folder.describe(), "knows": self.designs.knows(), "knows_chars": Designs.MAX_KNOWS,
            "ais": self.ais.describe(), "facings": spot.FACINGS, "message_chars": MAX_MESSAGE, "takes": self.brought.limits(),
            "update": self.updates.describe(), "plugins_busy": self.plugins.at_work, "plugins_when": self.plugins.when(), "print_page": PRINT_PAGE or None, "examples": self.ours.all(), "examples_state": self.ours.state(), "examples_on": self.ours.on, "filaments": self.filaments.on, **printer.about(self.settings), **({"looks_up": looking_up.is_on(self.settings)} if hosted.looks_up() else {}),
            **({"verifiedEdits": True} if os.getenv("OPEN_MAKER_VERIFIED_EDITS") == "1" and not hosted.on() else {}),
            **hosted.about(self.left.about() if self.ais.included else None), **self._ours(),
        }  # fmt: skip

    def _ours(self) -> dict[str, Any]:
        """Open Maker in the app: what is left, and where the account is, for whoever has signed in to it."""

        if hosted.on() or not (session := self.ais.ours.session()):
            return {}
        left = session.left.about() if self.ais.included else None
        return {"account": {"out": f"{DOOR}/account", "me": "/api/me", "session": session.number}, **({"left": left} if left else {})}

    def whole(self, design: Design) -> dict[str, Any]:
        """A design as the page opens it."""

        version = self.designs.shown(design)
        shown = describe(self.designs, design, version) if version else None
        turn = self.turns.get(design.id)  # before the talk is read: at its end a turn is kept there first
        talk = self.designs.talk(design)
        if turn:
            talk = [*(talk[:-1] if turn.before else talk), *turn.so_far()]
        return {"design": design.describe(), "version": shown, "talk": talk, "busy": turn is not None, "visitor": turn is not None and not turn.watched, "permission": turn.waits if turn else None}

    def step(self, design: Design, version: Version) -> bytes:
        """The exact shape. It is made when somebody wants it for the first time, and then it lies beside the STL."""

        # The earlier opt-in loft export used a different interpolation. Keep that
        # file intact and cache the matching surface separately for our own designs.
        cache = "rounded.step" if version.ours and version.code.startswith(ROUNDED_LOFT) else "part.step"
        file = version.folder / cache
        if file.is_file() and not is_link(file):
            return file.read_bytes()
        name = files.file_name(design.title, version.number, "step").removesuffix(".step")
        step = self.engine.step(may_run(version).code, version.sizes, name, version.edits)
        with contextlib.suppress(MakerError):  # the designs are being moved: then it is made anew the next time
            self.designs.keep_with(design, version.number, cache, step)
        return step

    # One message

    def say(self, given: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
        message = given.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE:
            raise MakerError(422, "bad_message", f"Write a message of 1 to {MAX_MESSAGE} letters.")
        local = os.getenv("OPEN_MAKER_VERIFIED_EDITS") == "1" and message.split()[0] == "/verify"
        if "verifiedEdit" in given and (given["verifiedEdit"] is not True or not local):
            raise MakerError(409, "local_disabled", "Local editing is unavailable. No message was sent.")
        if local and (hosted.on() or not given.get("design") or given.get("files") or given.get("spot")):
            raise MakerError(422, "local_only", "Use a local saved design without attachments or a selection.")
        selected = None if local else self.ais.for_a_turn()
        where = spot.spot(given.get("spot"))
        ai = selected[0] if selected else None
        if "session" in given and (not isinstance(ai, Session) or given["session"] != ai.number):
            raise MakerError(409, "signed_out", "Your sign-in changed. Check the account and send your message again.")
        balance = ai.left if isinstance(ai, Session) else self.left
        if getattr(ai, "included", False):
            self._not_used_up(balance)
        items = self.brought.check(given.get("files"))
        design = self.designs.new(message, *_folder(given)) if given.get("design") is None else self.designs.open(given["design"])
        if not local and given.get("shown") is not None:
            self.designs.show(design, given["shown"])
        turn = Turn(self.engine, self.designs, design, self.plugins, message.strip(), where)
        with self._lock:
            if self.designs.moving:
                raise MakerError(409, "moving", "Your designs are being moved right now. Try it again in a moment.")
            if design.id in self.turns:
                raise MakerError(409, "busy", "Your AI is still working on this design.")
            run_local = None
            if local:
                from .verified.chat import prepare

                run_local = prepare(turn, given.get("shown"))
            else:
                turn.along = self.brought.along(design, items)
            self.turns[design.id] = turn
        if not local and self.engine.why_not() is None:
            self.engine.soon()  # the library loads while the AI thinks

        included = ai if isinstance(ai, ApiKey) and ai.included else None

        def work() -> None:
            alone, begun = not included or self._alone(turn), time.monotonic()
            try:
                if run_local is not None:
                    run_local()
                elif alone and selected is not None:
                    self.ais.work(*selected, turn)
            except MakerError as exc:
                turn.fail(hosted.says(exc))
            except Exception as exc:  # what went wrong stays on this computer, in the Terminal  # noqa: BLE001
                print(f"[open-maker] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                turn.fail("Your AI stopped unexpectedly. Send the message again." + ("" if hosted.on() else " The Terminal shows why."))
            finally:
                if included and alone and selected:
                    try:
                        if not isinstance(included, Session) or included.owner.session() is included:
                            turn.ends_with(*balance.ask({**turn.tells_whoever_counts("Over"), "Open-Maker-Model": selected[1].model}))
                    finally:
                        self._one.release()
                turn.seconds = round(time.monotonic() - begun)
                if turn.stopped and not turn.trouble:
                    turn.fail("You stopped it.")
                self._keep(turn, selected[0].id if selected else "local")
                turn.events.put(OVER)

        # Its first words go out before anything can fail, so the page knows which design this is.
        turn.tell("begun", design=design.describe())
        threading.Thread(target=work, name="maker-turn", daemon=True).start()
        return self._events(turn)

    def _alone(self, turn: Turn) -> bool:
        """The AI that is included answers one message at a time. ``False``: somebody pressed Stop while it waited for the one of another design."""

        if self._one.acquire(blocking=False):
            return True
        turn.line("Waiting for your other design to finish", "now")
        while not turn.stopped:
            if self._one.acquire(timeout=0.2):
                turn.line("Thinking", "now")
                return True
        return False

    @staticmethod
    def _not_used_up(balance: hosted.Left) -> None:
        """Before anything is begun, so that the words stay where they were typed."""

        if balance.share == 0 or balance.full:
            balance.ask()  # it may have begun anew meanwhile
            if balance.full:
                raise MakerError(409, "full", balance.full)
            if balance.share == 0:
                raise MakerError(409, "used_up", "You've used all of your credits.")

    @staticmethod
    def _events(turn: Turn) -> Iterator[tuple[str, dict[str, Any]]]:
        """As it happens. When the page goes away the AI goes on, and the page finds its work when it comes back."""

        while (event := turn.events.get()) is not OVER:
            yield event
        yield "over", {"design": turn.design.describe(), "seconds": turn.seconds, "next": turn.next}

    def _keep(self, turn: Turn, ai: str) -> None:
        *asked, answer = turn.so_far()
        kept = {**answer, "ai": ai, "at": now(), "lines": [line for line in answer["lines"] if line["status"] != "now"]}
        trouble = "You stopped it." if turn.stopped and not turn.trouble else turn.trouble
        try:
            self.designs.say(turn.design, *({**one, "at": now()} for one in asked), {**kept, **({"trouble": trouble} if trouble else {})}, instead_of=turn.before)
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
            if self.slicing.jobs.busy:
                raise MakerError(409, "slicer_busy", "Wait until slicing finishes before moving the folder.")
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
        deleted: list[str] = []
        for design in designs:
            try:
                deleted.append(self.designs.delete(design))
            except MakerError as exc:
                if not deleted:
                    raise
                # Keep the keys for Undo even if a later folder was locked.
                removed = [one.id for one in designs[: len(deleted)]]
                return {"deleted": deleted, "removed": removed, "trouble": str(exc), "stopped": len(at_work)}
        return {"deleted": deleted, "stopped": len(at_work)}

    def _turn(self, given: dict[str, Any]) -> Turn:
        turn = self.turns.get(str(given.get("design")))
        if turn is None:
            raise MakerError(404, "nobody_works", "No AI is working on this design.")
        return turn

    # What the page asks for

    def post(self, path: str, given: dict[str, Any]) -> dict[str, Any]:
        hosted.may_ask(path)
        if path == "/api/outside":
            return self.outside.hear(given)
        if path == "/api/stop":
            self._turn(given).stop()
            return {}
        if path == "/api/verified-review":
            if hosted.on() or os.getenv("OPEN_MAKER_VERIFIED_EDITS") != "1":
                raise MakerError(409, "local_disabled", "Local review is unavailable.")
            from .verified.review import report

            return report(self.designs, given, getattr(self, "slicing", None))
        if path == "/api/permission":
            self._turn(given).answer(given.get("id"), given.get("option"))
            return {}
        if path.startswith("/api/files/"):
            return self.brought.post(path, given)
        if path in ("/api/sign-in", "/api/sign-out"):
            return self._signs(path, given)
        if path == "/api/examples":
            title, drawn = self.ours.drawn(given.get("name"))
            untouched = self.designs.untouched(drawn.program)
            if untouched:
                return self.whole(untouched)
            design = self.designs.new(title, *_folder(given))
            self.designs.add(design, drawn, "A design of ours to start from")
            dress(self.filaments, design, next((one["colour"] for one in self.ours.all() if one["name"] == given["name"]), ""))
            return self.whole(design)
        if path == "/api/size-lock":
            design = self.designs.open(given.get("design"))
            with self._lock:
                if design.id in self.turns:
                    raise MakerError(409, "busy", "Your AI is still working on this design.")
                self.designs.size_lock(design, given.get("number"), given.get("name"), given.get("locked"))
                return {"design": design.describe()}
        if path in ("/api/resize", "/api/unsaved"):
            design = self.designs.open(given.get("design"))
            before = may_run(self.designs.version(design, given.get("number")))
            (sizes, bent), edits = _by_hand(before, given), wanted(before, given)
            if path == "/api/resize":
                return self._added(design, self._resized(design, before, sizes, bent, edits))
            # Unsaved edits do not visit the engine. Keep an invalid pair out of the next session too.
            if sizes and any("max_from" in spec for spec in before.schema.values()):
                params_for(validate_source(before.code), {**before.sizes, **sizes})
            self.designs.change(design, before.number, sizes, bent, edits if "edits" in given else None)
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
            code = submitted(given.get("code"))
            before = self.designs.version(design, design.shown) if design.shown else None
            drawn = self.engine.draw(code, set_by_hand(before, code) if before else None, edits=before.edits if before else ())
            self.designs.brings(design)  # somebody else may have written it, and an AI reads it
            return self._added(design, self.designs.add(design, drawn, BY_HAND, named.left_so(drawn.parts, before.parts, before.bent) if before else None))
        if path == "/api/show":
            design = self.designs.open(given.get("design"))
            return self._added(design, self.designs.show(design, given.get("number")))
        if path == "/api/phone":
            design = self.designs.open(given.get("design"))
            version = self.designs.version(design, given.get("number"))
            return self.phone.show(design.title, version.number, parts.standing(self.designs, design, version), design.filament, design.dressed)
        if path == "/api/phone/stop":
            self.phone.stop()
            return {}
        if path == "/api/check":
            design = self.designs.open(given.get("design"))
            return {"rows": parts.rows(self.designs, design, self.designs.version(design, given.get("number")), self.room(design))}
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
            if given.get("credits") is not True:
                self.ais.look()
            if self.ais.included:
                if hosted.on():
                    self.left.ask()
                elif session := self.ais.ours.session():
                    session.left.ask()
            return {"ais": self.ais.describe()}
        if path == "/api/ai/looks-up":
            if not hosted.looks_up():
                raise MakerError(404, "not_here", "The AI can't look anything up on the web here.")
            self.ais.look_up(given.get("on"))
            return {"on": looking_up.is_on(self.settings)}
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
            return {"plugins": self.plugins.allow(given.get("name"), given.get("yes"), given.get("starts"))}
        if path == "/api/plugins/switch":
            return {"plugins": self.plugins.switch(given.get("name"), given.get("yes"))}
        if path.startswith("/api/filaments"):
            return self.filaments.post(path.removeprefix("/api/filaments"), given)
        if path == "/api/printing/open":
            with self.slicers.open(given.get("slicer", "")) as session:
                return session.info
        if path == "/api/printing/review":
            return self.outside.review(given)
        if path == "/api/printing/status":
            if given.keys() == {"design", "number", "saved"}:
                return self.slicing.restore(given)
            return self.slicing.status(given.get("ticket"))
        if path in ("/api/printing/slice", "/api/printing/plates", "/api/printing/filaments", "/api/printing/advice", "/api/check/supports"):
            return self.slicing.request(path.rsplit("/", 1)[1], given)
        if path == "/api/printer":  # for all designs, or for one alone. With `none` that one has the same as the others again
            one, design = printer.wanted(given), None if given.get("design") is None else self.designs.open(given["design"])
            printer.choose(self.settings, one, design)
            return printer.about(self.settings)
        if path == "/api/printer/slicers":  # only when somebody pressed the button for it
            return {"found": slicers.found(), "looked": list(slicers.NAMES)}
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

    def room(self, design: Design) -> printer.Room:
        return printer.room(printer.chosen(self.settings, design))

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

    def _signs(self, path: str, given: dict[str, Any]) -> dict[str, Any]:
        """In to Open Maker, or out of it. The page hears where the browser was sent, and never a pass."""

        ours = self.ais.ours
        if path == "/api/sign-out":
            ours.signing_in.stops()
            ours.signs_out()
            if self.settings.get("ai") == ours.id:  # the one that they had before answers again
                self.settings.set(ai=self.settings.get("ai_before"), ai_before=None)
        elif given.get("do") == "stop":
            ours.signing_in.stops()
        elif given.get("do") == "email":
            email, code = given.get("email"), given.get("code")
            if not isinstance(email, str) or not 1 <= len(email.strip()) <= 200 or (code is not None and (not isinstance(code, str) or not code.isascii() or not code.isdigit() or len(code) != 8)):
                raise MakerError(400, "bad_sign_in", "Check your email address and the eight-digit code.")
            ours.signing_in.email(email.strip(), code, self._use_ours)
        else:
            address = ours.signing_in.begins(self.port, google=given.get("do") == "google")
            return {**ours.signing_in.about(), "address": address, "opened": opens(address)}
        return ours.signing_in.about()

    def came_back(self, asked: str) -> bool:
        """The person's browser, after they signed in on our website. From now on our AI answers, for that's what they did it for."""

        return self.ais.ours.signing_in.comes(asked, self._use_ours)

    def _use_ours(self) -> None:
        ours = self.ais.ours
        if (before := self.settings.get("ai")) != ours.id:
            self.settings.set(ai_before=before)
        self.ais.change({"id": ours.id})
        self.ais.anew(ours.id)

    def _resized(self, design: Design, before: Version, sizes: dict[str, float], bent: dict[str, float], edits: Sequence[Edit]) -> Version:
        """One version with everything that somebody changed by hand. Bending alone changes no shape, so nothing is drawn for it."""

        if sizes or tuple(edits) != before.edits:
            drawn = self.moving.drawn(before.code, {**before.sizes, **sizes}, edits=edits)
        else:
            triangles = self.designs.triangles(design, before)
            drawn = Drawing(before.code, before.schema, before.sizes, triangles, before.stl, tuple(before.notes), named.of(before.parts, triangles), before.edits)
        left = named.left_so(drawn.parts, before.parts, {**before.bent, **bent})
        stand = {part.name: left.get(part.name, part.bends["at"]) for part in drawn.parts if part.bends and part.name in bent}  # with other sizes a joint may go less far
        return self.designs.add(design, drawn, changed(before, sizes, stand, edits), left, saves=before.number)

    def _settle(self, design: Design) -> None:
        """Whoever takes a design along takes it as they saw it last. What they had not saved becomes a version."""

        change = design.unsaved.get(str(design.shown))
        if change:
            before = may_run(self.designs.version(design, design.shown))
            self._resized(design, before, *_by_hand(before, change), wanted(before, change))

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
    elif sys.platform.startswith("linux") and (opens := shutil.which("xdg-open", path="/usr/bin:/usr/local/bin:/bin")):
        with contextlib.suppress(OSError):  # not waited for: some desktops keep it open as long as their window
            subprocess.Popen([opens, str(folder)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _by_hand(before: Version, given: dict[str, Any]) -> tuple[dict[str, float], dict[str, float]]:
    """The sizes and the joints that somebody set, as long as this version has them."""

    sizes, bent, joints = given.get("sizes"), given.get("bent", {}), {part["name"] for part in before.parts if part["bends"]}
    if not isinstance(sizes, dict) or not all(name in before.sizes and is_number(value) for name, value in sizes.items()):
        raise MakerError(422, "bad_sizes", "Give each size as a number.")
    if not isinstance(bent, dict) or not all(name in joints and is_number(value) for name, value in bent.items()):
        raise MakerError(422, "bad_joints", "Give each joint as a number of degrees.")
    return sizes, bent


def _moving_json(payload: dict[str, Any]) -> bytes:
    """Encode large numeric arrays directly to UTF-8. Keep the legacy JSON contract."""
    try:
        # Already bundled by the AI clients. Some stripped-down installations
        # have only the standard library serializer.
        from pydantic_core import to_json
    except ImportError:
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return to_json(payload)


_MESH = "application/vnd.open-maker.mesh-v1"


def _moving_binary(data: dict[str, Any]) -> bytes:
    """Little-endian counts, UTF-8 envelope aligned to eight, then coordinates and corner indices."""
    import numpy as np

    mesh = data["mesh"]
    head = _moving_json(envelope(data={**data, "mesh": {k: v for k, v in mesh.items() if k not in ("vertices", "indices")}}))
    # Final STL positions fit in float32. Preview rounding or other sources can require all 64 bits.
    vertices = np.frombuffer(array("d", mesh["vertices"]), dtype=np.float64)
    with np.errstate(over="ignore", under="ignore"):
        small = vertices.astype(np.float32)
    if np.array_equal(vertices, small):
        vertices = small
    indices = array("I", mesh["indices"])
    counts = struct.pack("<4I", len(head), len(vertices), len(indices), vertices.itemsize)
    return b"".join((counts, head, bytes(-len(head) % 8), vertices, indices))


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"

    def log_message(self, _format: str, *_given: Any) -> None:
        return

    def _headers(self, status: int, kind: str, length: int, **more: str) -> None:
        self.send_response(status)
        if self.close_connection:
            self.send_header("Connection", "close")
        if self.welcome and self.server.key:
            self.send_header("Set-Cookie", f"{self.server.cookie}; Path=/; Max-Age={KNOWN_SECONDS}; HttpOnly; SameSite=Strict")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length))
        for name, value in {**SAFE, "Cache-Control": "no-store", **{name.replace("_", "-"): value for name, value in more.items()}}.items():
            self.send_header(name, value)
        self.end_headers()

    def _send(self, status: int, kind: str, body: bytes, **more: str) -> None:
        self._headers(status, kind, len(body), **more)
        self.wfile.write(body)

    def _refused(self, exc: MakerError) -> None:
        payload = error_payload(exc)
        payload["error"]["message"] = hosted.says(exc)
        self._json(exc.status, payload)
        self._see_off()

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))

    welcome = False  # this browser gets the cookie with the answer, and is known from then on

    def _from_here(self, word: str = "") -> None:
        """Only this computer, under its own name, no other website that is open in the same browser, and no other user of this computer.

        An app shows its secret with every request. A browser is let in once with a word, and is known by a cookie after that.
        """

        self.welcome = False
        if self.server.secret and self.path not in FOR_AN_AI and not hmac.compare_digest(self.headers.get(APP_HEADER) or "", self.server.secret):
            raise MakerError(403, "not_from_the_app", "This Open Maker belongs to an app and answers only to it.")
        names = {f"{name}:{self.server.server_port}" for name in (("127.0.0.1",) if self.server.secret else ("127.0.0.1", "localhost"))}
        if (self.headers.get("Host") or "").lower() not in names:
            raise MakerError(403, "not_here", "Open Open Maker at http://127.0.0.1.")
        origin = self.headers.get("Origin")
        if (origin is not None and origin.lower() not in {f"http://{name}" for name in names}) or self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            raise MakerError(403, "not_from_here", "Only Open Maker's own page may ask for this.")
        taken = bool(word) and self.server.takes(word)  # before anything else: a word for one time is used up, also by a browser that is known
        if self.server.secret or self.path in FOR_AN_AI or self._is_known():
            return
        self.welcome = taken or self.server.waits_for_its_page()
        if not self.welcome:
            raise MakerError(403, "not_known", "This browser isn't known to Open Maker yet. Open the address that stands in the Terminal, or start Open Maker again.")

    def _comes_back(self, asked: str) -> None:
        """From our website, after somebody signed in there. This may be another browser than the one that shows Open Maker, so it isn't asked for its cookie. It gets
        two sentences and nothing else, and what counts is only whether its address holds the answer to our own question (`signing_in.py`)."""

        self.welcome, self.close_connection = False, True
        try:
            if (self.headers.get("Host") or "").lower() != f"127.0.0.1:{self.server.server_port}":
                return self._send(403, "text/plain; charset=utf-8", b"")
            if asked in ("done", "again"):  # without the code, so that it isn't kept among the pages that were visited
                return self._send(200, "text/html; charset=utf-8", _after(asked == "done", "" if self.server.secret else "/"))
            good = False
            try:
                good = self.server.maker.came_back(asked)
            except Exception as exc:  # noqa: BLE001 - whatever it was: the code goes out of the address in any case, and the window says that it didn't work
                print(f"[open-maker] {BACK}: {type(exc).__name__}", file=sys.stderr, flush=True)
            self._send(303, "text/plain; charset=utf-8", b"", Location=f"{BACK}?{'done' if good else 'again'}")
            if good and self.server.secret and (app := outside.the_app()):  # their browser lies over it now
                outside.to_front(app)
        except ConnectionError:
            pass

    def _is_known(self) -> bool:
        shown = (one.strip().encode("utf-8", "replace") for one in (self.headers.get("Cookie") or "").split(";"))
        return any(hmac.compare_digest(one, self.server.cookie.encode("ascii")) for one in shown)

    def do_GET(self) -> None:  # noqa: N802
        path, _, asked = self.path.partition("?")
        if path == BACK and not hosted.on():
            return self._comes_back(asked)
        word = asked.removeprefix(WORD) if asked.startswith(WORD) else ""
        try:
            self._from_here(word)
            if word:  # away with it, so that it isn't kept among the pages that were visited
                return self._send(303, "text/plain; charset=utf-8", b"", Location=hosted.below() + (path if _MAY_OPEN.match(path) else "/"))
            self._get(unquote(path))
        except MakerError as exc:
            if exc.code == "not_known" and not path.startswith("/api/"):
                return self._send(exc.status, "text/html; charset=utf-8", hosted.stranger(STRANGER))
            self._refused(exc)
        except ConnectionError:
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            self._went_wrong(path, exc)

    def _see_off(self) -> None:
        """After an answer that came before everything was read. If the line were closed at once, the system would throw away the answer
        together with the rest, and the page would only hear that nobody is there. Nothing of the rest is looked at."""

        until = time.monotonic() + REST_SECONDS
        with contextlib.suppress(OSError):
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)  # nothing more comes from here
            while (left := until - time.monotonic()) > 0:
                self.connection.settimeout(left)
                if not self.connection.recv(65536):
                    break

    def _went_wrong(self, path: str, exc: Exception) -> None:
        self.close_connection = True  # nobody knows how far it was read. What is left of it must not count as the next request
        print(f"[open-maker] {path}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        self._refused(MakerError(500, "went_wrong", "Something went wrong in Open Maker. The Terminal shows what."))

    def _get(self, path: str) -> None:
        maker = self.server.maker
        if path == "/api/health":
            self._json(200, envelope(data=maker.about()))
        elif path == "/api/designs":
            self._json(200, envelope(data=maker.listed()))
        elif path == "/api/plugins":
            self._json(200, envelope(data={"plugins": maker.plugins.all()}))
        elif path == "/api/sign-in" and not hosted.on():
            self._json(200, envelope(data=maker.ais.ours.signing_in.about()))
        elif path == "/api/me" and not hosted.on():
            self._json(200, envelope(data=maker.ais.ours.who()))
        elif found := _OUR_PICTURE.match(path):
            self._send(200, "image/webp", maker.ours.picture(found[1], found[2]), Cache_Control="private, max-age=31536000, immutable")  # its address holds what is in it
        elif found := brought.ADDRESS.match(path):
            got = maker.brought.get(found["design"], found["id"])
            self._json(200, envelope(data=got)) if isinstance(got, dict) else self._send(200, *got)
        elif path == "/api/filaments":
            self._json(200, envelope(data=maker.filaments.about()))
        elif path in ("/api/printing", "/api/printing/download"):
            hosted.may_ask(path)
            try:
                fields = parse_qs(self.path.partition("?")[2], keep_blank_values=True, max_num_fields=2)
                query = {key: value for key, (value,) in fields.items()}
            except ValueError as exc:
                raise MakerError(422, "slice_query", "Choose one slice.") from exc
            if not query and path == "/api/printing":
                self._json(200, envelope(data={"slicers": maker.slicers.available()}))
            elif path == "/api/printing" and query.keys() == {"thumbnail"}:
                self._send(200, "image/png", maker.slicing.thumbnail(query["thumbnail"]))
            elif path == "/api/printing" and "preview" in query and query.keys() <= {"preview", "layer"}:
                self._send(200, "application/json; charset=utf-8", maker.slicing.preview_bytes(query["preview"], query.get("layer")))
            elif path == "/api/printing/download" and query.keys() - {"format"} in ({"job"}, {"batch"}) and query.get("format", "gcode") == "gcode":
                download = maker.slicing.download_batch if "batch" in query else maker.slicing.download
                key = query["batch"] if "batch" in query else query["job"]
                started = False
                try:
                    with download(key, gcode="format" in query) as (name, stream, length):
                        self._headers(200, "application/zip" if name.endswith(".zip") else "application/octet-stream", length, Content_Disposition=f'attachment; filename="{name}"')
                        started = True
                        shutil.copyfileobj(stream, self.wfile)
                except (MakerError, OSError):
                    if not started:
                        raise
                    self.close_connection = True  # Never append an error response to a partial download.
            else:
                raise MakerError(422, "slice_query", "Choose one slice.")
        elif path in ("/api/printers", "/api/printers/cover"):
            hosted.may_ask(path)
            try:
                query = parse_qs(self.path.partition("?")[2], keep_blank_values=True, max_num_fields=2)
                source, = query.get("slicer", [None])
                model, = query.get("model", [""])
            except ValueError as exc:
                raise MakerError(404, "unknown_printer", "Choose one printer or slicer.") from exc
            engine, rows = printer.native(source) if source is not None else (None, list(printer.listed().values()))
            if path == "/api/printers":
                self._json(200, envelope(data={"printers": covers.offered(rows, engine)}))
            else:
                self._send(200, "image/png", covers.cover(rows, model, engine))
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
                "3mf": lambda: ("model/3mf", parts.three_mf(maker.designs, design, version, maker.room(design))),
                "step": lambda: ("model/step", maker.step(design, version)),
                "py": lambda: ("text/x-python; charset=utf-8", version.code.encode("utf-8")),
            }[found[3]]()
            name = files.file_name(design.title, version.number, found[3])
            whose = {"Open_Maker_Parts": quote(json.dumps([[part["name"], part["triangles"]] for part in version.parts]))} if found[3] == "stands" and version.parts else {}  # so that the small picture knows which colour goes where
            self._send(200, kind, content, **whose, Content_Disposition=f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}")
        elif found := several.answer(maker.designs, path, maker.room) or steps.answer(maker.designs, path):
            self._send(200, found[0], found[1], **found[2])
        elif path.startswith("/api/") or path in FOR_AN_AI:
            raise MakerError(404, "not_found", "Open Maker has no such address.")
        else:
            self._page(path)

    def _page(self, path: str) -> None:
        # Only what lies there is given, by its own name. What somebody asks for never becomes a path: on Windows one may name another computer.
        files_of_the_page = {file.relative_to(PAGE).as_posix(): file for file in PAGE.rglob("*") if file.is_file()}
        file = files_of_the_page.get(path.lstrip("/")) or files_of_the_page.get("index.html")
        if not file:
            raise MakerError(404, "no_page", "The page was not built. See CONTRIBUTING.md.")
        if file.name == "index.html":  # somebody is here
            self.welcome = True  # so that the cookie lasts as long as somebody comes back
            self.server.maker.updates.soon()
            self.server.maker.ours.soon()
            if self.server.maker.engine.why_not() is None:
                self.server.maker.engine.soon()  # the drawing library is loaded while they read
        lasts = "public, max-age=31536000, immutable" if "assets" in file.parts else "no-cache"
        content = file.read_bytes()
        self._send(200, KINDS.get(file.suffix, "application/octet-stream"), hosted.page(content) if file.name == "index.html" else content, Cache_Control=lasts)

    def _body(self) -> dict[str, Any]:
        if (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower() != "application/json":
            raise MakerError(415, "not_json", "Send it as application/json.")
        length = self.headers.get("Content-Length") or ""
        if not length.isascii() or not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            raise MakerError(413, "too_large", "That is more than Open Maker takes at once.")
        try:
            given = understood(self.rfile.read(int(length)))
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
            elif path == ASKED_AT:
                self._json(200, maker.door.ask(word, given))
            elif path == "/api/update":
                hosted.may_ask(path)
                if given.get("relaunch") is True:
                    maker.updates.relaunch(self.server.start_again)
                else:
                    maker.updates.bring(pressed=True)
                self._json(200, envelope(data=maker.updates.describe()))
            elif path == "/api/say":
                self._stream(maker.say(given))
            elif path == "/api/moving":
                data = maker.post(path, given)
                if self.headers.get("Accept") == _MESH and data.get("mesh") and sys.byteorder == "little" and array("I").itemsize == 4:
                    self._send(200, _MESH, _moving_binary(data))
                else:
                    self._send(200, "application/json; charset=utf-8", _moving_json(envelope(data=data)))
            else:
                self._json(200, envelope(data=maker.post(path, given)))
        except MakerError as exc:
            self.close_connection = True  # what was refused may not have been read to its end, and nothing may follow it
            self._refused(exc)
        except ConnectionError:
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            self._went_wrong(path, exc)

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
        except ConnectionError:
            pass
        finally:
            events.close()  # type: ignore[attr-defined]


# For a browser that nobody let in: a bookmark in another one, or another user of this computer.
STRANGER = b"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Open Maker</title>
<style>body{font:17px/1.5 system-ui,sans-serif;max-width:32em;margin:18vh auto;padding:0 1.2em;color:#232321;background:#f3f1ea}@media(prefers-color-scheme:dark){body{color:#f7f8fc;background:#060b18}}</style>
<h1>This browser isn't known yet</h1>
<p>Open Maker answers only to you, and not to other users of this computer. It has to let each browser in once.</p>
<p><b>Open the address that stands in the Terminal.</b> Or start Open Maker again: then it opens its page by itself. Your designs are as they were.</p></html>"""


def opens(address: str) -> bool:
    """In the browser that the person uses."""

    with contextlib.suppress(OSError, webbrowser.Error):
        return webbrowser.open(address)
    return False  # Keep the sign-in link available when the desktop cannot launch a browser.


def _after(good: bool, back: str) -> bytes:
    """For the browser in which somebody has signed in. ``back``: where Open Maker is, when it is in a browser as well."""

    title, says = ("You’re signed in", "You can close this page and go back to Open Maker.") if good else ("That didn’t work", "Close this page, go back to Open Maker, and press “Sign in” again.")
    link = f'<p><a href="{back}">Go to Open Maker</a></p>' if back else ""
    style = STRANGER[STRANGER.index(b"<style>") : STRANGER.index(b"<h1>")].replace(b"</style>", b"a{color:inherit}</style>")
    return b'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Open Maker</title>' + style + f"<h1>{title}</h1><p>{says}</p>{link}</html>".encode()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this would let a second program listen at the same address, also one of another user.
    allow_reuse_address = sys.platform != "win32"
    request_queue_size = 128  # so many may knock at once. With the usual five, a busy Mac turned some away, and a window came up without its styles

    def __init__(self, port: int, maker: Maker, secret: str = "") -> None:
        self.maker = maker  # first: when the port is taken, the line below closes the server again
        super().__init__(("127.0.0.1", port), Handler)
        self.again = False  # after it has ended: start once more, with the version that was just installed
        self.secret = secret  # set when an app started it: then every request has to carry it
        self.key, self.new = ("", False) if secret else maker.settings.page_key()
        self._word, self._once, self._page_until, self._words = secrets.token_urlsafe(16), set[str](), 0.0, threading.Lock()
        maker.door.address = f"http://127.0.0.1:{self.server_port}/tools"
        maker.port = self.server_port

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/"

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    @property
    def cookie(self) -> str:
        return f"open-maker-{self.server_port}={self.key}"

    def way_in(self, path: str = "", once: bool = False) -> str:
        """An address with a word that lets a browser in. ``once``: every user of this computer can see with which address a browser is
        started, so that word counts a single time."""

        if self.secret:
            return self.address + path
        word = secrets.token_urlsafe(16) if once else self._word
        if once:
            self._once.add(word)
        return f"{self.address}{path}?{WORD}{word}"

    def takes(self, word: str) -> bool:
        with self._words:
            if word in self._once:
                self._once.remove(word)
                return True
        return hmac.compare_digest(word.encode("utf-8", "replace"), self._word.encode("ascii"))

    def expects_its_page(self) -> None:
        """Until 0.1.5 no browser had to be known. When such a version was brought up to date, its page is still open and loads itself anew.
        For that one time it is let in without a word: when the version before this one has no words yet (paths.py came with them)."""

        before = (self.maker.updates.home or Path("nowhere")) / "previous" / "open_maker"
        if self.new and before.is_dir() and not (before / "paths.py").is_file():
            self._page_until = time.monotonic() + 120

    def waits_for_its_page(self) -> bool:
        now_ = time.monotonic()
        if now_ >= self._page_until:
            return False
        self._page_until = min(self._page_until, now_ + 10)  # it asks for several things at once
        return True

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
        self.maker.slicing.close()
        self.maker.ais.close()
        self.maker.phone.stop()
        for turn in list(self.maker.turns.values()):
            turn.stop()
        self.maker.engine.close()
        self.maker.brought.close()
        until = time.monotonic() + 6
        while self.maker.turns and time.monotonic() < until:
            time.sleep(0.05)
        self.maker.ais.end_all()

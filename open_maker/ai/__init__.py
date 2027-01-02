"""Open Maker and the AIs you can bring yourself.

Which ones it knows stands in ``agents``, one small file each. How it talks to them:

* ``claude_code``  starts the Claude Code that you installed and signed in to yourself
* ``codex``        the same for Codex
* ``agent``        starts any other agent that speaks the Agent Client Protocol
* ``api_key``      asks Anthropic with a key of your own
* ``openai_api``   asks any AI that answers like OpenAI does, at an address and with a key of your own

All of them get the same short instructions (``instructions.md``) and the same tools (``..turn``).
"""

from __future__ import annotations

import hashlib
import secrets
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from .. import hosted
from ..designs import Designs
from ..engine import Engine
from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..turn import Turn
from .known import Known, agents
from .models import How, model, usual_level
from .tools import ToolDoor

AdviceIdentity = tuple[str, How, bytes]
_ADVICE_SALT = secrets.token_bytes(32)
INSTRUCTIONS = Path(__file__).with_name("instructions.md")
ONLY_OURS = "Use only the tools of the MCP server “maker” for this. Don't read or write files, and don't run commands."
ON_A_SERVER = (("a program on their own computer", "a program that they use in their browser"), ("Then say in one sentence that other places are planned, and offer", "Then say in one sentence which place it is, and offer"))
NEXT = "- Only if they ask what comes next:"
TEST = "This only tests whether we understand each other. Use `draw` once: a cube with sides of 10 mm, with one size called “side”. Then say “ready” and nothing else. Don't ask, look or check."
TEST_SECONDS = 150
ADVICE_SECONDS = 60
ASK_AGAIN = 600  # seconds after which an AI is asked for its models once more
# What says that an AI itself does not work, and not only this one message.
BROKEN = {"missing", "not_signed_in", "agent_failed", "agent_silent", "agent_ended", "claude_code_failed", "key_refused", "key_empty"}
# Named in the list, so that nobody has to wonder. They can't be chosen.
LOCAL = {
    "id": "local", "name": "A model on this computer", "state": "elsewhere", "get": "https://opencode.ai/docs/providers/",
    "says": "Works through OpenCode: set the model up there, then choose OpenCode here. Small models often can't do it.",
}  # fmt: skip
OURS = "open-maker"


def advice_account(key: str | bool) -> bytes:
    """The selected key, Open Maker pass or Claude Code sign-in mode, comparable only during this run."""
    if isinstance(key, bool):
        return b"settings" if key else b"signin"
    return hashlib.pbkdf2_hmac("sha256", key.encode(), _ADVICE_SALT, 600_000)


def advice_changed() -> MakerError:
    return MakerError(409, "slicing_advice_changed", "Your AI settings changed. Ask again to use the new settings.")


class AI(Protocol):
    id: str

    def work(self, turn: Turn, how: How) -> None:
        """Answer one message. Returns when the AI has finished, or raises ``MakerError``."""


def instructions(plugins: Plugins, knows: str = "") -> str:
    """``knows``: what the person wrote in the settings, for every design."""

    ours = INSTRUCTIONS.read_text(encoding="utf-8")
    if hosted.on():
        for here, there in ON_A_SERVER:
            ours = ours.replace(here, there)
        # What comes next stands on our website, and the AI there promises nothing.
        ours = "".join(line for line in ours.splitlines(keepends=True) if not line.startswith(NEXT))
    else:
        ours += (
            "\n\n# Printer for this design\n\n"
            "Use `printer` to look up installed profiles before looking elsewhere. When asked to use a model "
            "(for example, “do it for X2D”) or switch slicers, pass `choose=true`. Give only the slicer to keep the same printer. "
            "Only say the selection changed if the tool confirms it. Keep the drawing and sizes. If a version is shown, "
            "run `check` and report any fit problem without resizing. The person can review the result in Prepare, "
            "choose Slice and download the file. For a request to change plate layout, copy a print, choose a nozzle, "
            "or adjust slice settings, use `prepare` for the shown version. Keep its shape and sizes. Use `printer` first if asked to change printer. "
            "Request changes only when asked. When explicitly asked to slice (e.g. ‘slice it’), call `prepare` with slice='selected' "
            "or slice='all' for every plate, separately after any edits. The page checks the current setup and starts local slicing. "
            "Report only that you requested it. You cannot start a print.\n"
        )
    return ours + plugins.for_the_ai() + always(knows)


def always(knows: str) -> str:
    return f"\n\n# What this person always wants you to know\n\nIt counts for every design, unless they say something else about this one.\n\n{knows}\n" if knows else ""


class AIs:
    """All of them, which one is chosen, and the true state of each:

    ``missing`` not on this computer, ``no_key``, ``signed_out``, ``untested`` it is here and nobody has tried it,
    ``testing``, ``ready`` it has drawn something here, ``failed`` the last try went wrong.
    """

    def __init__(self, settings: Settings, plugins: Plugins, door: ToolDoor, engine: Engine) -> None:
        from .agent import AcpAgent, OwnAgent
        from .api_key import ApiKey
        from .claude_code import ClaudeCode
        from .codex import Codex
        from .openai_api import OpenAI
        from .ours_ai import OursAI

        self.settings, self.plugins, self.engine = settings, plugins, engine
        self.known: dict[str, Known] = agents()
        own_way = {"claude-code": ClaudeCode, "codex": Codex}
        self.key, self.own = ApiKey(settings, plugins), OwnAgent(settings, plugins, door)
        self.openai = OpenAI(settings, plugins)
        self.all: dict[str, AI] = {id_: own_way.get(id_, AcpAgent)(known, settings, plugins, door) for id_, known in self.known.items()}
        self.ours = OursAI(settings, plugins)
        self.all |= {"api-key": self.key, "openai": self.openai, "agent": self.own, OURS: self.ours}
        if settings.damaged:  # nobody knows any more whether it was switched off
            settings.set(looks_up=False)
        if hosted.on():  # nobody has an agent there. What answers is ours, or a key of their own
            self.known, self.all = {}, {"api-key": self.key}
        self._signed_in: dict[str, bool | None] = {}
        self._versions: dict[str, str] = {}
        self._asked: dict[str, float] = {}
        self._asking: set[str] = set()  # asked for its models for the first time, and not answered yet
        self._testing: dict[str, Turn] = {}
        self._advising: dict[str, Turn] = {}
        self._one = threading.Lock()  # held while the AI that is included works on a message
        self._closed = False
        self._lock = threading.Lock()

    def is_ours(self, id_: str | None) -> bool:
        """The AI that is included: on a server, or with a pass in the app."""

        return bool(id_) and getattr(self.all[id_], "included", False)

    @property
    def included(self) -> Any:
        """The one that answers now, if it is ours."""

        chosen = self.chosen()
        return self.all[chosen] if chosen and self.is_ours(chosen) else None

    # What the page shows

    def describe(self) -> list[dict[str, Any]]:
        chosen = self.chosen()
        if hosted.on():
            return [{**self._about("api-key"), "chosen": True}]
        ordered = sorted(self.all, key=lambda id_: id_ != OURS)
        return [*({**self._about(id_), "chosen": id_ == chosen} for id_ in ordered), {**LOCAL, "chosen": False}]

    def _about(self, id_: str) -> dict[str, Any]:
        state, says = self._state(id_)
        if getattr(self.all[id_], "with_settings", False):
            says += " It signs in with your Claude Code settings, so it uses the account or gateway that they name."
        known, how = self.known.get(id_), self._how(id_)
        about = {
            "id": id_, "state": state, "says": says, "version": self._versions.get(id_, ""), "tried": known.tried if known else False,
            "models": self._models(id_), "asking": id_ in self._asking, "model": how.model, "thinking": how.thinking, "worked_at": (self._tested(id_) or {}).get("at"), "looks_up": getattr(self.all[id_], "looks_up", False),
        }  # fmt: skip
        if known:
            return {**about, "name": known.name, "get": known.get, "sign_in": known.sign_in, "logo": known.logo}
        if self.is_ours(id_):
            return {**about, "name": "Open Maker", "included": True}
        if id_ == "api-key":
            return {**about, "name": "Your own API key", "get": "https://platform.claude.com/settings/keys", "can_forget": bool(self.settings.get("api_key"))}
        if id_ == "openai":
            return {**about, "name": "An AI with its own address", "get": "https://platform.openai.com/docs/api-reference", "can_forget": bool(self.settings.get("openai_key")), "base": self.openai.base()}
        return {**about, "name": "Another agent", "get": self.own.known.get, "command": self.settings.get("agent_command", "")}

    def _state(self, id_: str) -> tuple[str, str]:
        name = self.known[id_].name if id_ in self.known else ""
        if id_ in self._testing:
            return "testing", "Testing it: it draws a small cube."
        if self.is_ours(id_):
            if (self.ours if id_ == OURS else self.key).key():
                return "ready", "It is included."
            return ("no_key", "Open Maker isn't here right now. Try it again later.") if hosted.on() else ("signed_out", "Sign in to use it.")
        if id_ == "api-key" and not self.key.key():
            return "no_key", "Needs a key from Anthropic's Console. It is kept in a file on this computer that only you can read, and Anthropic bills you. A search on the web costs one US cent more."
        if id_ == "openai" and not self.openai.ready():
            return "no_key", "Needs a key, or the address of an AI on this computer, like Ollama. Write one in the settings, under Your AI."
        if id_ == "agent" and not self.own.command():
            command = self.settings.get("agent_command")
            return "missing", f"“{command}” was not found on this computer." if command else "Any other one that speaks the Agent Client Protocol. Write the command that starts it."
        if name and not self.known[id_].command():
            return "missing", "Not on this computer."
        if self._signed_in.get(id_) is False:
            return "signed_out", self.known[id_].how_to_sign_in()
        test = self._tested(id_)
        if test is None:
            return "untested", "Not tested here yet." if hosted.on() else "On this computer, and not tested here yet."
        if test.get("failed"):
            return "failed", test["failed"]
        return "ready", "It has drawn something here, so it works."

    def _tested(self, id_: str) -> dict[str, Any] | None:
        test = (self.settings.get("tests") or {}).get(id_)
        return test if isinstance(test, dict) and test.get("with") == self._with(id_) else None

    def _with(self, id_: str) -> str:
        """What was tested. With another key or command it has to show again that it works."""

        if self.is_ours(id_):
            return "included"  # and nothing of its key is written down
        if id_ == "openai":
            return self.openai.base() + (self.openai.key() or "")[-4:]  # another address or key has to show anew that it works
        return self.settings.get("agent_command", "") if id_ == "agent" else (self.key.key() or "")[-4:] if id_ == "api-key" else ""

    def _how(self, id_: str) -> How:
        """What the person chose. How hard it thinks counts only where this model has that step."""

        chosen, thinking = ((self.settings.get(name) or {}).get(id_, "") for name in ("ai_models", "ai_thinking"))
        models = self._models(id_)
        its = next((one for one in models if one["id"] == chosen), None)
        steps = its["thinking"] if its else []
        if (hosted.on() or self.is_ours(id_)) and its and not chosen:  # the usual one may be another one there
            chosen = next((one["id"] for one in models if one["id"] and one["name"] == its["name"]), "")
        return How(chosen, thinking if thinking in steps else usual_level(steps))

    def _models(self, id_: str) -> list[dict[str, Any]]:
        """Those that it told us. The one that was typed by hand is among them, too."""

        told, chosen = (self.settings.get("models") or {}).get(id_) or [], (self.settings.get("ai_models") or {}).get(id_, "")
        told = [one for one in told if isinstance(one, dict) and {"id", "name", "thinking"} <= one.keys()] or [model("", "")]
        return told if any(one["id"] == chosen for one in told) else [*told, model(chosen, chosen)]

    # Choosing

    def chosen(self) -> str | None:
        """The one the person picked, then Open Maker if signed in, then a local choice, preferring agents we have tried.
        It stays the one as long as it can. When none can, it is one that only has to be signed in to: then the page says how."""

        picked = "api-key" if hosted.on() else self.settings.get("ai")
        if picked in self.all:
            return picked
        states = {id_: self._state(id_)[0] for id_ in self.all}
        if states.get(OURS) == "ready":
            return OURS
        able = [id_ for id_, state in states.items() if state not in ("missing", "no_key", "signed_out")]
        found = self.settings.get("ai_found")
        tried = [id_ for id_ in able if id_ in self.known and self.known[id_].tried]
        # Some are found a moment later than others. One that nobody has tried makes room then, unless it has drawn here already.
        if able and (found not in able or (tried and found not in tried and states[found] == "untested")):
            found = (tried or able)[0]
            self.settings.set(ai_found=found)
        return found if able else next((id_ for id_, state in states.items() if state == "signed_out"), None)

    def change(self, given: dict[str, Any]) -> None:
        """Any of: which AI, its model, how hard it thinks, a key, the command of another agent. An empty one is forgotten."""

        id_ = given.get("id") or self.chosen()
        if id_ not in self.all:
            raise MakerError(422, "unknown_ai", "Open Maker does not know this AI.")
        for name in ("model", "thinking", "api_key", "command", "base"):
            value = given.get(name)
            if value is not None and (not isinstance(value, str) or len(value) > 400 or any(not letter.isprintable() for letter in value)):
                raise MakerError(422, "bad_setting", "This can't be saved. It has to be one line.")
        if "base" in given and id_ == "openai":  # before its key and its model: those that come along are for the new one
            where = given["base"].strip()
            if where and not where.startswith(("http://", "https://")):
                raise MakerError(422, "bad_setting", "This is not an address that can be saved. It has to begin with http:// or https://.")
            self.openai.moves(where)
            self._asked.pop("openai", None)
        for name, kept in (("model", "ai_models"), ("thinking", "ai_thinking")):
            if name in given:
                self.settings.set(**{kept: {**(self.settings.get(kept) or {}), id_: str(given[name]).strip()}})
        if "api_key" in given:
            if hosted.on() and not hosted.own_key():
                raise MakerError(403, "no_own_key", "Here Open Maker's own AI works. In the free app you can use yours.")
            if id_ == "openai":  # its key lies beside its own address, and is not the one for Anthropic
                self.openai.takes(given["api_key"].strip())
                self._asked.pop("openai", None)
            else:
                self.settings.set(api_key=given["api_key"].strip() or None)
                self._asked.pop("api-key", None)
        if "command" in given:
            self.settings.set(agent_command=given["command"].strip() or None)
        if given.get("id"):
            self.settings.set(ai=id_)

    def for_a_turn(self) -> tuple[AI, How]:
        id_ = self.chosen()
        if id_ is None:
            raise MakerError(409, "no_ai", "Choose an AI first: an agent on this computer, or a key of yours.")
        if self._signed_in.get(id_) is False:
            self._signed_in[id_] = self.known[id_].is_signed_in()  # perhaps they did it meanwhile
        state, says = self._state(id_)
        if state in ("missing", "no_key", "signed_out"):
            raise MakerError(409, "ai_not_ready", says if state == "signed_out" or hosted.on() else f"{self._about(id_)['name']}: {says}")
        return (self.ours.for_message() if id_ == OURS else self.all[id_]), self._how(id_)

    def look_up(self, on: Any) -> None:
        """Whether an AI may look things up on the web. Claude Code asks for each search. The others don't, so they are stopped when this is switched off."""

        self.settings.set(looks_up=on is True)
        if on is not True:
            for ai in self.all.values():
                getattr(ai, "end_searches", lambda: None)()

    # Finding out

    def anew(self, id_: str) -> None:
        """It is asked for its models at once, and not only when its time has come."""

        self._asked.pop(id_, None)

    def look(self) -> None:
        """Ask those that can be asked whether somebody is signed in, and which models they have. That sends no message to any AI."""

        if OURS in self.all:
            self.ours.safe.again()
        here, now = [known for known in self.known.values() if known.command()], time.monotonic()
        ready = [*(known.id for known in here), *(["api-key"] if self.key.key() else []), *(["openai"] if self.openai.ready() else []), *([OURS] if OURS in self.all and self.ours.key() else [])]
        due = [id_ for id_ in ready if now - self._asked.get(id_, -ASK_AGAIN) >= ASK_AGAIN]
        self._asking.update(id_ for id_ in due if id_ not in (self.settings.get("models") or {}))
        with ThreadPoolExecutor(max_workers=8) as asking:
            versions = {id_: asking.submit(self.known[id_].version) for id_ in due if id_ in self.known}
            models = {id_: asking.submit(self.all[id_].models) for id_ in due if hasattr(self.all[id_], "models")}
            self._signed_in.update(zip([known.id for known in here], asking.map(Known.is_signed_in, here), strict=True))
            self._versions.update({id_: answer.result() for id_, answer in versions.items()})
            whose = {answer: id_ for id_, answer in models.items()}
            for answer in as_completed(whose):  # each is kept as it comes, and one that fails is no harm to the others
                id_ = whose[answer]
                try:
                    if found := answer.result():
                        with self._lock:
                            self.settings.set(models={**(self.settings.get("models") or {}), id_: found})
                except Exception as exc:  # noqa: BLE001 - another maker's program, and whatever it does
                    print(f"[open-maker] {id_} did not say which models it has: {type(exc).__name__}", file=sys.stderr)
                self._asking.discard(id_)
        self._asked.update(dict.fromkeys(due, now))
        self._asking.difference_update(due)

    def test(self, id_: Any) -> None:
        """Let it draw a small cube, somewhere where nobody sees it. Only then is it called ready."""

        if id_ not in self.all:
            raise MakerError(422, "unknown_ai", "Open Maker does not know this AI.")
        held = tempfile.TemporaryDirectory(prefix="open-maker-")
        designs = Designs(Path(held.name).resolve(), b"only for this test")
        turn = Turn(self.engine, designs, designs.new("Test"), self.plugins, TEST, watched=False)
        with self._lock:
            if id_ in self._testing:
                held.cleanup()
                return
            self._testing[id_] = turn
        threading.Thread(target=self._test, args=(id_, turn, held), name="maker-test", daemon=True).start()

    def _test(self, id_: str, turn: Turn, held: tempfile.TemporaryDirectory[str]) -> None:
        ends = threading.Timer(TEST_SECONDS, turn.stop)
        ends.daemon = True
        ends.start()
        try:
            known = self.known.get(id_)
            if known and known.signed_in:
                self._signed_in[id_] = known.is_signed_in()
            if self._signed_in.get(id_) is not False:
                self.work(self.all[id_], self._how(id_), turn)
        except MakerError:
            pass  # `work` has kept it
        finally:
            ends.cancel()
            with self._lock:
                self._testing.pop(id_, None)
            held.cleanup()

    def work(self, ai: AI, how: How, turn: Turn) -> None:
        """One message to this AI. What comes of it says whether the AI works here."""

        tested, start = self._with(ai.id), time.monotonic()
        if not hasattr(ai, "looks_up") or self.plugins.programs():
            turn.designs.brings(turn.design)  # another agent, or the programs of a plugin, may have read files of theirs
        try:
            ai.work(turn, how)
        except MakerError as exc:
            if exc.code == "not_signed_in" and ai.id in self.known and self.known[ai.id].signed_in:
                self._signed_in[ai.id] = False
            elif exc.code in BROKEN or not turn.watched:
                self._keep(ai.id, {"with": tested, "failed": str(exc)})
            raise
        if turn.made:
            self._signed_in.pop(ai.id, None)
            self._keep(ai.id, {"with": tested, "seconds": round(time.monotonic() - start), "at": datetime.now(UTC).isoformat(timespec="seconds")})
        elif not turn.watched:
            late = f"It did not finish within {TEST_SECONDS} seconds." if turn.stopped else "It answered, but it did not draw. It may not reach Open Maker's tools."
            self._keep(ai.id, {"with": tested, "failed": late})
        elif not turn.stopped and (self._tested(ai.id) or {}).get("failed"):
            self._keep(ai.id, None)  # it answered, so what went wrong before is over. Only a drawing says that it works

    def alone(self, turn: Turn) -> bool:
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
    def not_used_up(balance: hosted.Left) -> None:
        """Before anything is begun, so that the words stay where they were typed."""

        if balance.share == 0 or balance.full:
            balance.ask()  # it may have begun anew meanwhile
            if balance.full:
                raise MakerError(409, "full", balance.full)
            if balance.share == 0:
                raise MakerError(409, "used_up", "You've used all of your credits.")

    def finish(self, ai: AI, how: How, turn: Turn, balance: hosted.Left) -> None:
        """Close the included message on the same account before the next one starts."""
        from .ours_ai import Session

        try:
            if not isinstance(ai, Session) or ai.owner.session() is ai:
                turn.ends_with(*balance.ask({**turn.tells_whoever_counts("Over"), "Open-Maker-Model": how.model}))
        finally:
            self._one.release()

    def _advice(self) -> tuple[AI, AdviceIdentity]:
        from .api_key import ApiKey
        from .codex import Codex

        self.settings.again()
        ai, how = self.for_a_turn()
        if isinstance(ai, ApiKey):  # Includes the signed-in Open Maker session.
            account = advice_account(ai.key() or "")
        elif ai.id in ("claude-code", "codex"):
            account = advice_account(getattr(ai, "with_settings", False))
        elif ai is self.openai:  # not yet: its address would have to be part of the account, and the page to name it
            raise MakerError(409, "slicing_advice_unavailable", "Open Maker doesn't ask an AI with its own address about print settings yet. Choose them yourself.")
        else:
            raise MakerError(409, "slicing_advice_unavailable", "Open Maker can't switch off this agent's own tools. Choose print settings manually.")
        if isinstance(ai, Codex) and not how.model:
            how = How(ai._first(), how.thinking)
        return ai, (ai.id, how, account)

    def advice_identity(self) -> AdviceIdentity:
        """For comparing a queued request with the current settings. Never send or save it."""
        return self._advice()[1]

    def advise(self, turn: Turn, *, identity: AdviceIdentity | None = None) -> str:
        """Ask the selected AI a one-off question outside the design conversation."""

        from .ours_ai import Session

        if turn.tools or turn.watched:
            raise ValueError("Advice must run without tools or interactive permissions.")
        ai, current = self._advice()
        if identity is not None and identity != current:
            raise advice_changed()
        _, how, turn.advice_account = current
        with self._lock:
            if self._closed:
                raise MakerError(503, "closing", "Open Maker is closing.")
            self._advising[turn.number] = turn
        deadline = threading.Timer(ADVICE_SECONDS, turn.stop)
        deadline.daemon = True
        deadline.start()
        try:
            if isinstance(ai, Session):
                self.not_used_up(ai.left)
                if self.alone(turn):
                    try:
                        ai.work(turn, how)
                    finally:
                        self.finish(ai, how, turn, ai.left)
            else:
                ai.work(turn, how)
            if turn.stopped:
                raise MakerError(504, "slicing_advice_stopped", "The AI recommendation was stopped. Try again or choose print settings manually.")
            return "".join(turn.said).strip()
        finally:
            deadline.cancel()
            with self._lock:
                self._advising.pop(turn.number, None)

    def _keep(self, id_: str, test: dict[str, Any] | None) -> None:
        """``None`` forgets what was kept: then it is untested again."""

        with self._lock:
            tests = {**(self.settings.get("tests") or {}), id_: test}
            self.settings.set(tests={key: value for key, value in tests.items() if value})

    def close(self) -> None:
        with self._lock:
            self._closed = True
            turns = [*self._testing.values(), *self._advising.values()]
        for turn in turns:
            turn.stop()

    def end_all(self) -> None:
        """What still runs when Open Maker ends: an agent that was only asked for its models."""

        for ai in self.all.values():
            if hasattr(ai, "end_all"):
                ai.end_all()

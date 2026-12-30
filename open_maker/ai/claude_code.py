"""Starts your own Claude Code: the program that you installed, unchanged, signed in by you.

Open Maker never sees, asks for or keeps your sign-in, and never changes how you sign in. It starts ``claude`` once for each
message, tells it Open Maker's instructions, and gives it Open Maker's tools: no files and no shell. Its permission checks stay
on. Whatever would need a permission is refused, because nobody sits in front of it.

Of the web it gets its search, which runs at Anthropic, and its tool that opens a page (:mod:`looking_up`). Both are on no list of
what is allowed, so each time it needs a yes from :class:`_Asks`, which seldom has to ask the person for it. If it doesn't ask there, because it works in another way than
we know, it is started once more without them.

Your own notes, hooks and plugins for Claude Code are for your other work, so it starts without your settings. If your
sign-in comes from those settings, it is started once more with them, and with the hooks and skills switched off. Until
Open Maker ends, it then begins with them, and names the models that they allow.

Claude Code is a product of Anthropic. Open Maker is not made or endorsed by them.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ..designs import CONVERSATION
from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings, private
from ..turn import TOOLS, Turn
from . import advice_account, advice_changed, instructions, looking_up, programs
from .known import Known
from .models import How, from_claude_code
from .tools import ASKED_AT, NAME, ToolDoor

DONE, GONE, DOESNT_ASK = "done", "gone", "doesn't ask"
HEARS = 330  # seconds, so long Claude Code waits for our answer
TO_ANSWER = 300  # and the person has a little less, together with the questions before it. A later yes would open nothing any more
SEARCH, OPEN = "WebSearch", "WebFetch"
NOT_HERE = "This is not possible here. Search with a `query` and the `mode` “standard”, or open a page with its `url` and a `prompt`."
SPOKEN = ("--input-format", "stream-json", "--output-format", "stream-json", "--verbose")


class SignedOut(Exception):
    """Claude Code could not sign in. It holds what Claude Code said about it."""


class ClaudeCode:
    id = "claude-code"

    def __init__(self, known: Known, settings: Settings, plugins: Plugins, door: ToolDoor) -> None:
        self.known, self.settings, self.plugins, self.door = known, settings, plugins, door
        # An empty folder to start it in, so that it finds no project of yours to read.
        self.folder = settings.folder / "work"
        self.with_settings = False  # its sign-in comes from the person's own settings. Found out again after each start
        self._asks = True  # until it shows that it doesn't

    @property
    def looks_up(self) -> bool:
        """Not with their own settings: those may allow every address, and with them none of our questions is asked."""

        return self._asks and not self.with_settings

    def models(self) -> list[dict[str, Any]]:
        """Asked the way a program asks that is about to begin. No message goes to an AI."""

        self.folder.mkdir(parents=True, exist_ok=True)
        opening = json.dumps({"type": "control_request", "request_id": "models", "request": {"subtype": "initialize"}}) + "\n"
        return from_claude_code(self.known.says("--print", *SPOKEN, *self._settings(self.with_settings), "--disable-slash-commands", "--tools", "", "--strict-mcp-config", told=opening, folder=self.folder))

    def work(self, turn: Turn, how: How) -> None:
        session, asks = turn.session(self.id), self._asks
        if session and not CONVERSATION.fullmatch(session):
            session = None  # designs.py has looked at it already. But this is where it would be taken for an option, or for the title of another conversation
        while not turn.stopped:
            theirs = self.with_settings  # as this try begins: another design may find it out in the same moment
            if (account := getattr(turn, "advice_account", None)) is not None and account != advice_account(theirs):
                raise advice_changed()
            try:
                ended = self._run(turn, session, how, theirs, asks)
            except SignedOut as said:
                if account is not None:
                    raise MakerError(409, "not_signed_in", self.known.how_to_sign_in()) from None
                if theirs:
                    self.with_settings = False
                    raise MakerError(409, "not_signed_in", f"{self.known.how_to_sign_in()} It says: {said}") from None
                self.with_settings = True  # the sign-in may come from the person's settings
                turn.line("Claude Code could not sign in as usual, so it uses your Claude Code settings now, until Open Maker starts again. Your messages go to the account or gateway that they name, and it may be charged.", "done")
                continue
            if ended == GONE and session:
                turn.goes_on(self.id, None)  # that conversation is gone, so it is told everything anew
                session = None
            elif ended == DOESNT_ASK:
                asks = False
            else:
                self._asks = self._asks and asks  # without its questions it has worked, so it is left at that
                return

    @staticmethod
    def _settings(theirs: bool) -> tuple[str, ...]:
        """Without the person's own settings, unless their sign-in comes from them. Their hooks never, and never the settings of a folder:
        those could name another address, and the sign-in would go there."""

        return ("--setting-sources", "user", "--settings", '{"disableAllHooks": true}') if theirs else ("--setting-sources", "")

    def _asking(self) -> str:
        """Its order to ask Open Maker. The word of this turn comes from its environment, because others can read a command line."""

        ask = {"type": "http", "url": self.door.address.removesuffix("/tools") + ASKED_AT, "timeout": HEARS, "onFailure": "block", "headers": {"X-Maker-Word": "$OPEN_MAKER_WORD"}, "allowedEnvVars": ["OPEN_MAKER_WORD"]}
        when = {"UserPromptSubmit": "", "PreToolUse": f"{SEARCH}|{OPEN}", "PostToolUse": SEARCH}
        return json.dumps({"hooks": {event: [{"matcher": tools, "hooks": [ask]}] for event, tools in when.items()}})

    def _command(self, session: str | None, servers: Path, told: Path, how: How, theirs: bool, web: bool = False, started: Iterable[str] = (), *, tools: Iterable[dict[str, Any]] = TOOLS) -> list[str]:
        program = self.known.command()
        if program is None:
            raise MakerError(409, "missing", "Claude Code is not on this computer.")
        others = [f"mcp__{name}" for name in started]
        command = [
            *program, "--print", *SPOKEN, "--include-partial-messages",
            "--system-prompt-file", str(told),
            *self._settings(theirs),
            *(("--settings", self._asking()) if web and not theirs else ()),
            "--disable-slash-commands",
            "--tools", f"{SEARCH},{OPEN}" if web else "",  # none of its own tools for files and programs
            "--mcp-config", str(servers), "--strict-mcp-config",
            "--allowedTools", ",".join([*(f"mcp__{NAME}__{tool['name']}" for tool in tools), *others]),
            "--permission-mode", "dontAsk", "--permission-prompts", "none",
        ]  # fmt: skip
        return [*command, *(["--model", how.model] if how.model else []), *(["--effort", how.thinking] if how.thinking else []), *([f"--resume={session}"] if session else [])]  # as one word

    def _run(self, turn: Turn, session: str | None, how: How, theirs: bool, asks: bool) -> str:
        """``DONE``, ``GONE`` when the conversation to go on with does not exist any more, or ``DOESNT_ASK``. Raises ``SignedOut``."""

        cant = looking_up.why_not(turn, self.settings, able=asks and not theirs)
        others = turn.programs
        if others and looking_up.may_remember(turn):
            session = None  # it is told everything anew, from the talk: a program of a plugin never meets what an earlier message has read on the web
        web = None if cant else _Asks(turn, self.settings, programs=bool(others))
        word = self.door.open(turn, web)
        servers, told = self.settings.folder / f"tools-{word[:8]}.json", self.settings.folder / f"told-{word[:8]}.md"
        private(servers, json.dumps({"mcpServers": {NAME: self.door.program(word), **others} if turn.tools else {}}))
        private(told, turn.system_prompt or instructions(self.plugins, turn.designs.knows()))
        says = json.dumps({"type": "user", "message": {"role": "user", "content": _content(turn, whole=session is None, web=looking_up.told(cant))}}).encode() + b"\n"
        finished, why = False, ""
        try:
            with programs.Running(turn, self._command(session, servers, told, how, theirs, web is not None, others, tools=turn.tools), self.folder, says, {"OPEN_MAKER_WORD": word, **programs.straight_to_us()} if web else None) as running:
                for said in running:
                    if web and not web.heard and (said.get("type") in ("stream_event", "assistant") or (said.get("type") == "result" and not said.get("is_error"))):
                        return DOESNT_ASK  # it answers, and hasn't said here what was sent. So it wouldn't ask before a search either
                    if web and web.went_round(said):
                        self._asks = False
                        raise MakerError(502, "claude_code_failed", "Claude Code used the web without asking Open Maker, so Open Maker has stopped it. Send your message again: it works without the web now.")
                    if said.get("type") == "stream_event":
                        turn.text(_text(said.get("event")))
                    elif said.get("type") == "system" and said.get("subtype") == "init" and isinstance(said.get("session_id"), str):
                        turn.goes_on(self.id, said["session_id"])
                    elif said.get("type") == "result":
                        finished = not said.get("is_error")
                        why = "" if finished else str(said.get("result") or " ".join(map(str, said.get("errors") or [])))
        finally:
            self.door.shut(word)
            servers.unlink(missing_ok=True)
            told.unlink(missing_ok=True)
        return DONE if finished or turn.stopped else self._failed(why or running.complaints(), session, asks=not web or web.heard)

    @staticmethod
    def _failed(why: str, session: str | None, *, asks: bool) -> str:
        if session and "no conversation found" in why.lower():
            return GONE
        last = why.strip().splitlines()[-1][:300] if why.strip() else "It ended without a word."
        if "/login" in why or "not logged in" in why.lower() or "failed to authenticate" in why.lower():
            raise SignedOut(last)
        if not asks:  # perhaps it ended because it doesn't know our order
            return DOESNT_ASK
        raise MakerError(502, "claude_code_failed", f"Claude Code stopped. It says: {last}")


class _Asks:
    """Claude Code says here what somebody has sent, asks before each search and each page, and says what a search brought back.
    Only a yes from here opens anything. One question after the other, so that a person never has two in front of them."""

    def __init__(self, turn: Turn, settings: Settings, *, programs: bool) -> None:
        self.turn, self.settings, self.programs, self.looked = turn, settings, programs, looking_up.Looked()
        self.heard = False
        self._answers: dict[str, bool] = {}  # what the person has answered, by website, and "" for every search
        self._used: set[Any] = set()  # by the numbers that Claude Code gives them
        self._allowed: set[Any] = set()
        self._one_by_one = threading.Lock()

    def went_round(self, said: dict[str, Any]) -> bool:
        """One of the two has brought something back without a yes from here."""

        for part in _listed(said.get("message"), "content"):
            if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") in TAKES:
                self._used.add(part.get("id"))
            elif isinstance(part, dict) and part.get("type") == "tool_result" and not part.get("is_error") and part.get("tool_use_id") in self._used - self._allowed:
                return True
        return False

    def __call__(self, asked: dict[str, Any]) -> dict[str, Any]:
        event, tool, given = asked.get("hook_event_name"), asked.get("tool_name"), asked.get("tool_input")
        if event == "UserPromptSubmit":
            self.heard = True
        elif event == "PreToolUse":
            until = time.monotonic() + TO_ANSWER
            with self._one_by_one:
                why = self._why_not(str(tool), given, until) if isinstance(given, dict) and _is_known(tool, given) else NOT_HERE
            if not why:
                self._allowed.add(asked.get("tool_use_id"))
            return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny" if why else "allow", **({"permissionDecisionReason": why} if why else {"additionalContext": looking_up.MATERIAL})}}
        elif event == "PostToolUse" and tool == SEARCH and isinstance(given, dict):
            back = asked.get("tool_response")
            found = [page.get("url") for one in _listed(back, "results") for page in _listed(one, "content") if isinstance(page, dict)]
            self.looked.found(found)
            self.turn.line(_search(given), "done", looking_up.links(found))
        return {}

    def _is_over(self) -> str:
        if self.turn.over or self.turn.stopped or not looking_up.is_on(self.settings):
            return self.turn.over or "The person has stopped this."
        return ""

    def _why_not(self, tool: str, given: dict[str, Any], until: float) -> str:
        if why := self._is_over():
            return why
        says, asks = (_search(given), "") if tool == SEARCH else (looking_up.page(given["url"]), looking_up.question(given.get("prompt", "")))
        if why := self.looked.why_not_search(says, given["query"]) if tool == SEARCH else self.looked.why_not_open(given["url"], asks):
            self.turn.line(f"Refused: {says[: looking_up.MOST_ADDRESS]}{'…' if len(says) > looking_up.MOST_ADDRESS else ''}", "done")
            return why
        if (self.programs or not looking_up.is_alone(self.turn)) and not self._said_yes(tool, "\n".join([*([f"Website: {looking_up.website(given['url'])}"] if tool == OPEN else []), says, *([f"It wants to know: “{asks}”"] if asks else [])]), given, until):
            return "The person said no. Go on without it."
        if why := self._is_over():  # while the question stood there, somebody may have switched the web off
            return why
        self.turn.line(says, "done", [given["url"]] if tool == OPEN else [], asks)
        if tool == OPEN and not looking_up.leads_out(given["url"]):  # only now: to ask for a place is to say its name
            self.turn.line(says, "failed", [], asks)
            return "This address doesn't lead out to the web. Take another page."
        return ""

    def _said_yes(self, tool: str, wants: str, given: dict[str, Any], until: float) -> bool:
        """One answer counts until this one of the AI is finished: for every search, or for this website."""

        about = "" if tool == SEARCH else looking_up.website(given["url"])
        if about not in self._answers:
            left = until - time.monotonic()
            if left < 1:
                return False  # it waited behind other questions, and Claude Code is about to give up on it
            self._answers[about] = self.turn.may(wants, looking_up.MAY, left, why=looking_up.why_asked(search=tool == SEARCH, programs=self.programs)) == looking_up.YES
        return self._answers[about]


def _is_text(what: Any) -> bool:
    return isinstance(what, str)


def _are_texts(what: Any) -> bool:
    return isinstance(what, list) and all(map(_is_text, what))


# What each may be given. With anything else it is not the tool that we know. The `prompt` is what it wants to know from the page. It goes to Anthropic, and not to the website.
TAKES: dict[Any, dict[str, Callable[[Any], bool]]] = {
    SEARCH: {"query": _is_text, "mode": lambda what: what == "standard", "allowed_domains": _are_texts, "blocked_domains": _are_texts},
    OPEN: {"url": _is_text, "prompt": _is_text, "offset": lambda what: type(what) is int and 0 <= what < 10_000_000},
}


def _is_known(tool: Any, given: Any) -> bool:
    takes = TAKES.get(tool) if isinstance(given, dict) else None
    return bool(takes and {"query", "url"} & given.keys() and all(name in takes and takes[name](what) for name, what in given.items()))


def _search(given: dict[str, Any]) -> str:
    return looking_up.search(given["query"], given.get("allowed_domains") or (), given.get("blocked_domains") or ())


def _listed(something: Any, name: str) -> list[Any]:
    found = something.get(name) if isinstance(something, dict) else None
    return found if isinstance(found, list) else []


def _content(turn: Turn, *, whole: bool, web: str = "") -> list[dict[str, Any]]:
    if not turn.tools:
        return [{"type": "text", "text": turn.message}]
    content: list[dict[str, Any]] = []
    for says, picture in turn.pictures():
        content += [{"type": "text", "text": says}, {"type": "image", "source": {"type": "base64", "media_type": picture.media_type, "data": picture.data}}]
    context = "\n".join(part for part in (turn.context(whole=whole), web) if part)
    return [*([{"type": "text", "text": context}] if context else []), *content, {"type": "text", "text": turn.message}]


def _text(event: Any) -> str:
    delta = event.get("delta") if isinstance(event, dict) and event.get("type") == "content_block_delta" else None
    if isinstance(delta, dict) and delta.get("type") == "text_delta":
        return str(delta.get("text", ""))
    # A new piece of text after a tool begins a new paragraph.
    return "\n\n" if isinstance(event, dict) and event.get("type") == "content_block_start" and (event.get("content_block") or {}).get("type") == "text" else ""

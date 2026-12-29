"""Starts your own Claude Code: the program that you installed, unchanged, signed in by you.

Open Maker never sees, asks for or keeps your sign-in, and never changes how you sign in. It starts ``claude`` once for each
message, tells it Open Maker's instructions, and gives it Open Maker's tools and no others: no files, no shell, no web. Its
permission checks stay on. Whatever would need a permission is refused, because nobody sits in front of it.

Your own notes, hooks and plugins for Claude Code are for your other work, so it starts without your settings. If your
sign-in comes from those settings, it is started once more with them, and with the hooks and skills switched off. Until
Open Maker ends, it then begins with them, and names the models that they allow.

Claude Code is a product of Anthropic. Open Maker is not made or endorsed by them.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..designs import CONVERSATION
from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings, private
from ..turn import TOOLS, Turn
from . import instructions, programs
from .known import Known
from .models import How, from_claude_code
from .tools import NAME, ToolDoor

DONE, GONE = "done", "gone"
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

    def models(self) -> list[dict[str, Any]]:
        """Asked the way a program asks that is about to begin. No message goes to an AI."""

        self.folder.mkdir(parents=True, exist_ok=True)
        opening = json.dumps({"type": "control_request", "request_id": "models", "request": {"subtype": "initialize"}}) + "\n"
        return from_claude_code(self.known.says("--print", *SPOKEN, *self._settings(self.with_settings), "--disable-slash-commands", "--tools", "", "--strict-mcp-config", told=opening, folder=self.folder))

    def work(self, turn: Turn, how: How) -> None:
        session = turn.session(self.id)
        if session and not CONVERSATION.fullmatch(session):
            session = None  # designs.py has looked at it already. But this is where it would be taken for an option, or for the title of another conversation
        while not turn.stopped:
            theirs = self.with_settings  # as this try begins: another design may find it out in the same moment
            try:
                ended = self._run(turn, session, how, theirs)
            except SignedOut as said:
                if theirs:
                    self.with_settings = False
                    raise MakerError(409, "not_signed_in", f"{self.known.how_to_sign_in()} It says: {said}") from None
                self.with_settings = True  # the sign-in may come from the person's settings
                turn.line("Claude Code could not sign in as usual, so it uses your Claude Code settings now, until Open Maker starts again. Your messages go to the account or gateway that they name, and it may be charged.", "done")
                continue
            if ended == GONE and session:
                turn.goes_on(self.id, None)  # that conversation is gone, so it is told everything anew
                session = None
            else:
                return

    @staticmethod
    def _settings(theirs: bool) -> tuple[str, ...]:
        """Without the person's own settings, unless their sign-in comes from them. Their hooks never, and never the settings of a folder:
        those could name another address, and the sign-in would go there."""

        return ("--setting-sources", "user", "--settings", '{"disableAllHooks": true}') if theirs else ("--setting-sources", "")

    def _command(self, session: str | None, servers: Path, told: Path, how: How, theirs: bool, started: Iterable[str] = (), *, tools: Iterable[dict[str, Any]] = TOOLS) -> list[str]:
        program = self.known.command()
        if program is None:
            raise MakerError(409, "missing", "Claude Code is not on this computer.")
        others = [f"mcp__{name}" for name in started]
        command = [
            *program, "--print", *SPOKEN, "--include-partial-messages",
            "--system-prompt-file", str(told),
            *self._settings(theirs),
            "--disable-slash-commands",
            "--tools", "",  # none of its own tools for files, programs and the web
            "--mcp-config", str(servers), "--strict-mcp-config",
            "--allowedTools", ",".join([*(f"mcp__{NAME}__{tool['name']}" for tool in tools), *others]),
            "--permission-mode", "dontAsk", "--permission-prompts", "none",
        ]  # fmt: skip
        return [*command, *(["--model", how.model] if how.model else []), *(["--effort", how.thinking] if how.thinking else []), *([f"--resume={session}"] if session else [])]  # as one word

    def _run(self, turn: Turn, session: str | None, how: How, theirs: bool) -> str:
        """``DONE``, or ``GONE`` when the conversation to go on with does not exist any more. Raises ``SignedOut``."""

        word = self.door.open(turn)
        servers, told = self.settings.folder / f"tools-{word[:8]}.json", self.settings.folder / f"told-{word[:8]}.md"
        private(servers, json.dumps({"mcpServers": {NAME: self.door.program(word), **turn.programs} if turn.tools else {}}))
        private(told, turn.system_prompt or instructions(self.plugins, turn.designs.knows()))
        says = json.dumps({"type": "user", "message": {"role": "user", "content": _content(turn, whole=session is None)}}).encode() + b"\n"
        finished = False
        try:
            command = self._command(session, servers, told, how, theirs, turn.programs, tools=turn.tools)
            with programs.Running(turn, command, self.folder, says) as running:
                for said in running:
                    if said.get("type") == "stream_event":
                        turn.text(_text(said.get("event")))
                    elif said.get("type") == "system" and said.get("subtype") == "init" and isinstance(said.get("session_id"), str):
                        turn.goes_on(self.id, said["session_id"])
                    elif said.get("type") == "result":
                        finished = True
                        if said.get("is_error"):
                            return self._failed(str(said.get("result") or " ".join(map(str, said.get("errors") or []))), session)
        finally:
            self.door.shut(word)
            servers.unlink(missing_ok=True)
            told.unlink(missing_ok=True)
        return DONE if finished or turn.stopped else self._failed(running.complaints(), session)

    @staticmethod
    def _failed(why: str, session: str | None) -> str:
        if session and "no conversation found" in why.lower():
            return GONE
        last = why.strip().splitlines()[-1][:300] if why.strip() else "It ended without a word."
        if "/login" in why or "not logged in" in why.lower() or "failed to authenticate" in why.lower():
            raise SignedOut(last)
        raise MakerError(502, "claude_code_failed", f"Claude Code stopped. It says: {last}")


def _content(turn: Turn, *, whole: bool) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = []
    for says, picture in turn.pictures():
        content += [{"type": "text", "text": says}, {"type": "image", "source": {"type": "base64", "media_type": picture.media_type, "data": picture.data}}]
    context = turn.context(whole=whole)
    return [*([{"type": "text", "text": context}] if context else []), *content, {"type": "text", "text": turn.message}]


def _text(event: Any) -> str:
    delta = event.get("delta") if isinstance(event, dict) and event.get("type") == "content_block_delta" else None
    if isinstance(delta, dict) and delta.get("type") == "text_delta":
        return str(delta.get("text", ""))
    # A new piece of text after a tool begins a new paragraph.
    return "\n\n" if isinstance(event, dict) and event.get("type") == "content_block_start" and (event.get("content_block") or {}).get("type") == "text" else ""

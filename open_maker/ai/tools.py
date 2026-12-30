"""Open Maker's tools as an MCP server, for one turn at a time."""

from __future__ import annotations

import json
import secrets
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import __version__
from ..engine.errors import MakerError
from ..turn import TOOLS, Turn

NAME = "maker"
PROTOCOL = "2025-06-18"
BRIDGE = Path(__file__).with_name("bridge.py")
ASKED_AT = "/asked"  # where an AI's own program asks whether it may do something. Only Claude Code does (claude_code.py)
Asked = Callable[[dict[str, Any]], dict[str, Any]]


class ToolDoor:
    """Which word opens the tools of which turn. A word is made for a turn and ends with it."""

    def __init__(self) -> None:
        self.address = ""  # set when the server knows its port
        self._turns: dict[str, Turn] = {}
        self._asked: dict[str, Asked] = {}
        self._lock = threading.Lock()

    def open(self, turn: Turn, asked: Asked | None = None) -> str:
        """``asked`` answers what the AI's own program asks during this turn."""

        word = secrets.token_urlsafe(32)
        with self._lock:
            self._turns[word] = turn
            if asked:
                self._asked[word] = asked
        return word

    def give(self, word: str, turn: Turn) -> None:
        """The same agent goes on with another message."""

        with self._lock:
            self._turns[word] = turn

    def shut(self, word: str) -> None:
        with self._lock:
            self._turns.pop(word, None)
            self._asked.pop(word, None)

    def knows(self, word: str | None) -> bool:
        with self._lock:
            return word in self._turns

    def ask(self, word: str | None, given: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            asked = self._asked.get(str(word))
        if asked is None:
            raise MakerError(403, "wrong_word", "Nothing may be asked here, or the message is over.")
        return asked(given)

    def program(self, word: str) -> dict[str, Any]:
        """What an agent has to start to reach the tools."""

        return {"command": sys.executable, "args": ["-I", str(BRIDGE)], "env": {"OPEN_MAKER_TOOLS": self.address, "OPEN_MAKER_WORD": word}}

    def hear(self, word: str, message: Any) -> dict[str, Any] | None:
        with self._lock:
            turn = self._turns.get(word)
        if turn is None or not isinstance(message, dict) or "id" not in message:
            return None  # a notification, which needs no answer
        answer: dict[str, Any] = {"jsonrpc": "2.0", "id": message["id"]}
        method, given = message.get("method"), message.get("params")
        given = given if isinstance(given, dict) else {}
        if method == "initialize":
            asked = given.get("protocolVersion")
            return {**answer, "result": {"protocolVersion": asked if isinstance(asked, str) else PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": NAME, "version": __version__}}}
        if method == "ping":
            return {**answer, "result": {}}
        if method == "tools/list":
            return {**answer, "result": {"tools": [{"name": tool["name"], "description": tool["description"], "inputSchema": tool["input_schema"]} for tool in TOOLS]}}
        if method == "tools/call":
            said = turn.use(given.get("name"), given.get("arguments") or {})
            content: list[dict[str, Any]] = [{"type": "text", "text": said.text}]
            if said.picture:
                content.append({"type": "image", "data": said.picture.data, "mimeType": said.picture.media_type})
            return {**answer, "result": {"content": content, "isError": said.failed}}
        return {**answer, "error": {"code": -32601, "message": f"Open Maker does not know {json.dumps(method)[:80]}."}}

"""Our website as an app on somebody's computer meets it: where one signs in, where a code becomes a pass, and the AI behind it.

It's as strict as the real one has to be: an address that isn't exactly right, a code that comes twice or without its word, and nobody gets a pass.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

ASKED = ["response_type", "client_id", "redirect_uri", "code_challenge", "code_challenge_method", "state"]
CAN = {"image_input": {"supported": True}, "effort": {"supported": True, **{one: {"supported": True} for one in ("low", "medium", "high")}}, "thinking": {"supported": True, "types": {"adaptive": {"supported": True}}}}
MODELS = [
    {"id": "auto", "display_name": "Auto", "about": "Chooses the best model for each design · about 10 to 55 credits", "takes": 55},
    {"id": "claude-opus-5-6", "display_name": "Claude Opus 5.6", "maker": "Anthropic", "about": "Best for ideas and long, detailed wishes. Takes its time · about 55 credits a design", "takes": 55, "pot": "Claude"},
    {"id": "gpt-6-2-sol", "display_name": "GPT-6.2 Sol", "maker": "OpenAI", "about": "Fast and exact. Good when you know the sizes · about 10 credits a design", "takes": 10, "pot": "Other models"},
]  # fmt: skip


class Door(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0) -> None:
        super().__init__(("127.0.0.1", port), _Answers)
        self.address = f"http://127.0.0.1:{self.server_port}"
        self.ticket = ""
        self.codes: dict[str, dict[str, str]] = {}
        self.passes: set[str] = set()
        self.heard: list[tuple[str, str, dict[str, str]]] = []
        self.swapped: list[dict[str, str]] = []
        self.me: dict[str, Any] = {"name": "Anaya Rao", "called": "Anaya", "plan": "", "largest": False, "again": "", "sells": True, "credits": [
            {"name": "Claude", "left": 200, "of": 200, "until": 1_800_000_000, "free": True}, {"name": "Other models", "left": 300, "of": 300, "until": 1_800_000_000, "free": True}]}  # fmt: skip
        self.answers, self.swap_ends = threading.Event(), threading.Event()
        self.answers.set()
        self.swap_ends.set()
        self.swap_began = threading.Event()
        self.goes_to = ""  # another address, to which it sends everybody who asks the AI
        self.garbled = False

    def left(self) -> dict[str, Any]:
        ones = self.me["credits"]
        own = [{**one, "name": "Any model"} for one in ones if not one["free"]]
        pots = [{name: one[name] for name in ("name", "left", "of")} for one in [*(one for one in ones if one["free"]), *own]]
        return {"share": max((one["left"] / one["of"] for one in pots), default=0), "pots": pots, "over": []}

    def press(self, address: str, *, yes: bool = True) -> str:
        """Somebody is signed in there and presses "Open the app". Where their browser goes then."""

        at = urlsplit(address)
        asked = parse_qsl(at.query, strict_parsing=True)
        given = dict(asked)
        assert f"{at.scheme}://{at.netloc}{at.path}" == f"{self.address}/-/app/sign-in"
        assert [name for name, _ in asked] == ASKED
        assert (given["response_type"], given["client_id"], given["code_challenge_method"]) == ("code", "open-maker-app", "S256")
        assert re.fullmatch(r"http://127\.0\.0\.1:\d{4,5}/signed-in", given["redirect_uri"])
        assert all(re.fullmatch(r"[A-Za-z0-9_-]{43}", given[one]) for one in ("code_challenge", "state"))
        if not yes:
            return f"{given['redirect_uri']}?{urlencode({'error': 'access_denied', 'state': given['state']})}"
        code = secrets.token_urlsafe(32)
        self.codes[code] = given
        return f"{given['redirect_uri']}?{urlencode({'code': code, 'state': given['state']})}"

    def swaps(self, form: dict[str, str]) -> str | None:
        given = self.codes.pop(form.get("code", ""), None)
        word = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
        if not given or form.get("grant_type") != "authorization_code" or form.get("client_id") != "open-maker-app" or word != given["code_challenge"] or form.get("redirect_uri") != given["redirect_uri"]:
            return None
        self.swapped.append(form)
        self.passes.add(new := "omapp_" + secrets.token_urlsafe(32))
        return new


class _Answers(BaseHTTPRequestHandler):
    server: Door

    def log_message(self, *_: Any) -> None: ...

    def _say(self, status: int, body: Any, kind: str = "application/json") -> None:
        sent = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(sent)))
        self.end_headers()
        self.wfile.write(sent)

    def _known(self) -> bool:
        self.server.heard.append((self.command, self.path, dict(self.headers)))
        if self.server.goes_to:
            self.send_response(307)
            self.send_header("Location", self.server.goes_to + self.path)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if self.headers.get("x-api-key") in self.server.passes:
            return True
        self._say(401, {"type": "error", "error": {"type": "authentication_error", "message": "This pass isn't known here."}})
        return False

    def do_GET(self) -> None:  # noqa: N802
        if not self._known():
            return
        said = {"/-/app/me": lambda: self.server.me, "/-/app/ai/v1/left": self.server.left, "/-/app/ai/v1/models": lambda: {"data": [{"type": "model", "created_at": "2026-12-01T00:00:00Z", "capabilities": CAN, **one} for one in MODELS], "has_more": False, "first_id": "auto", "last_id": "x"}}.get(self.path.split("?")[0])
        self._say(200, said()) if said else self._say(404, {})

    def do_DELETE(self) -> None:  # noqa: N802
        if self._known():
            self.server.passes.discard(self.headers["x-api-key"])
            self._say(200 if self.path == "/-/app/pass" else 404, {})

    def do_POST(self) -> None:  # noqa: N802
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/-/app/email":
            fields = dict(parse_qsl(raw.decode()))
            if "code" not in fields:
                self.server.ticket = fields["ticket"]
                return self._say(200, {"step": "code"})
            if fields["ticket"] != self.server.ticket or fields["code"] != "12345678":
                return self._say(403, {"wrong": "code"})
            self.server.ticket = ""
            new = "omapp_" + secrets.token_urlsafe(32)
            self.server.passes.add(new)
            return self._say(200, {"access_token": new})
        if self.path == "/-/app/pass":
            new = self.server.swaps(dict(parse_qsl(raw.decode())))
            self.server.swap_began.set()
            self.server.swap_ends.wait(30)
            if self.server.garbled:
                self.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nnonsense")
                return None
            return self._say(200, {"access_token": new, "token_type": "Bearer"}) if new else self._say(400, {"error": "invalid_grant"})
        if not self._known():
            return
        self.server.answers.wait(30)
        said = [
            {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "m", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Gladly."}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}},
            {"type": "message_stop"},
        ]  # fmt: skip
        self._say(200, "".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in said), "text/event-stream")

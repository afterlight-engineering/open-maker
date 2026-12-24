"""A key of one's own: what somebody reads when Anthropic doesn't answer as it should. The library is the real one, only Anthropic is not."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from open_maker.ai.api_key import ApiKey
from open_maker.ai.models import How
from open_maker.designs import Designs
from open_maker.engine.errors import MakerError
from open_maker.plugins import Plugins
from open_maker.settings import Settings
from open_maker.turn import Turn

KEY = "sk-ant-this-one-is-made-up"
BEGINS = [
    {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "m", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "I begin"}},
]


def error(kind: str, says: str, **more: Any) -> dict[str, Any]:
    return {"type": "error", "error": {"type": kind, "message": says, **more}}


class Stand(ThreadingHTTPServer):
    """In Anthropic's place. ``answers`` is a status with what goes with it. With 200 it begins to talk, and that comes after it."""

    answers: tuple[int, dict[str, Any] | str] = (200, "")
    asked: list[str | None]


class Answer(BaseHTTPRequestHandler):
    server: Stand

    def log_message(self, *_: Any) -> None: ...

    def do_POST(self) -> None:  # noqa: N802
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.asked.append(self.headers.get("x-api-key"))
        status, then = self.server.answers
        body = "".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in [*(BEGINS if status == 200 else []), *([then] if isinstance(then, dict) else [])]) if status == 200 else json.dumps(then)
        self.send_response(status)
        self.send_header("Content-Type", "text/event-stream" if status == 200 else "application/json")
        self.send_header("x-should-retry", "false")
        self.send_header("Content-Length", str(len(body.encode()) + (500 if status == 200 and isinstance(then, str) else 0)))  # more than comes
        self.end_headers()
        self.wfile.write(body.encode())
        self.wfile.flush()
        if then == "waits":
            time.sleep(5)


@pytest.fixture
def stand(monkeypatch: pytest.MonkeyPatch) -> Iterator[Stand]:
    server = Stand(("127.0.0.1", 0), Answer)
    server.asked, server.daemon_threads = [], True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def begun(tmp_path: Path) -> tuple[ApiKey, Turn]:
    settings = Settings(tmp_path / "settings")
    settings.set(api_key=KEY)
    plugins, designs = Plugins(settings), Designs(tmp_path / "designs", b"only for this test")
    return ApiKey(settings, plugins), Turn(None, designs, designs.new("Tray"), plugins, "A tray")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("answers", "code", "says"),
    [
        ((401, error("authentication_error", "invalid x-api-key")), "key_refused", "did not accept this key"),
        ((400, error("invalid_request_error", "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing.")), "key_empty", "no credit left"),
        ((402, error("billing_error", "There is an issue with your billing.")), "key_empty", "no credit left"),
        ((403, error("permission_error", "Not allowed")), "key_not_for_this", "Choose another one"),
        ((404, error("not_found_error", "model: x")), "key_not_for_this", "Choose another one"),
        ((429, error("rate_limit_error", "Too many")), "key_limit", "Wait a moment"),
        ((429, error("rate_limit_error", "Too much", details={"error_code": "enforced_spend_limit_reached"})), "key_limit", "for this month"),
        ((500, error("api_error", "Internal server error")), "api_failed", "Your key is fine"),
        ((529, error("overloaded_error", "Overloaded")), "api_busy", "too much to do"),
        ((200, error("overloaded_error", "Overloaded")), "api_busy", "too much to do"),  # in the middle of an answer
        ((200, "is cut off"), "broke_off", "broke off in the middle"),
        ((400, error("invalid_request_error", f"Something new about {KEY}")), "api_failed", "It says: Something new about …"),
        ((418, "no reason at all"), "api_failed", "gave no reason (418)"),
    ],
)
def test_what_went_wrong_is_said_in_words_and_never_with_the_key(stand: Stand, begun: tuple[ApiKey, Turn], answers: Any, code: str, says: str) -> None:
    stand.answers = answers
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How())
    assert seen.value.code == code and says in str(seen.value)
    assert stand.asked == [KEY]
    assert KEY not in str(seen.value) and "{" not in str(seen.value)


def test_one_that_is_stopped_in_the_middle_ends_at_once_and_without_a_complaint(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    stand.answers = (200, "waits")
    key, turn = begun
    ends, since = threading.Timer(0.5, turn.stop), time.monotonic()
    ends.start()
    key.work(turn, How())
    assert turn.stopped and time.monotonic() - since < 4


def test_the_key_that_somebody_typed_counts_before_the_one_of_the_terminal(begun: tuple[ApiKey, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "another")
    assert begun[0].key() == KEY
    begun[0].settings.set(api_key=None)
    assert begun[0].key() == "another"

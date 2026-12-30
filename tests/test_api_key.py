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

from open_maker.ai import api_key, looking_up
from open_maker.ai.api_key import ApiKey
from open_maker.ai.models import How
from open_maker.designs import Designs
from open_maker.engine.errors import MakerError
from open_maker.plugins import Plugins
from open_maker.settings import Settings
from open_maker.turn import Answer as Answer_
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
    """In Anthropic's place. ``answers`` is a status with what goes with it. With 200 it begins to talk, and that comes after it.
    ``first`` are answers that come before that one, and "silence" is one that never begins."""

    answers: tuple[int, dict[str, Any] | str] = (200, "")
    first: list[tuple[int, Any]]
    wait: str | None = None
    asked: list[str | None]
    given: list[dict[str, Any]]  # what came with each question


class Answer(BaseHTTPRequestHandler):
    server: Stand

    def log_message(self, *_: Any) -> None: ...

    def do_POST(self) -> None:  # noqa: N802
        self.server.given.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.server.asked.append(self.headers.get("x-api-key"))
        status, then = self.server.first.pop(0) if self.server.first else self.server.answers
        if then == "silence":
            time.sleep(6)
            return
        if isinstance(then, list):  # a whole answer
            status, began, then = 200, then, None
        else:
            began = BEGINS if status == 200 else []
        body = "".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in [*began, *([then] if isinstance(then, dict) else [])]) if status == 200 else json.dumps(then)
        self.send_response(status)
        self.send_header("Content-Type", "text/event-stream" if status == 200 else "application/json")
        if self.server.wait:
            self.send_header("retry-after", self.server.wait)
        self.send_header("Content-Length", str(len(body.encode()) + (500 if status == 200 and isinstance(then, str) else 0)))  # more than comes
        self.end_headers()
        self.wfile.write(body.encode())
        self.wfile.flush()
        if then == "waits":
            time.sleep(5)


@pytest.fixture
def stand(monkeypatch: pytest.MonkeyPatch) -> Iterator[Stand]:
    server = Stand(("127.0.0.1", 0), Answer)
    server.asked, server.given, server.first, server.daemon_threads = [], [], [], True
    monkeypatch.setattr(api_key, "AGAIN_AFTER", (0.01, 0.02))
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
    ("answers", "code", "says", "times"),
    [
        ((401, error("authentication_error", "invalid x-api-key")), "key_refused", "did not accept this key", 1),
        ((400, error("invalid_request_error", "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing.")), "key_empty", "no credit left", 1),
        ((402, error("billing_error", "There is an issue with your billing.")), "key_empty", "no credit left", 1),
        ((403, error("permission_error", "Not allowed")), "key_not_for_this", "Choose another one", 2),
        ((404, error("not_found_error", "model: x")), "key_not_for_this", "Choose another one", 2),
        ((429, error("rate_limit_error", "Too many")), "key_limit", "Wait a moment", 1),
        ((429, error("rate_limit_error", "Too much", details={"error_code": "enforced_spend_limit_reached"})), "key_limit", "for this month", 1),
        ((500, error("api_error", "Internal server error")), "api_failed", "Your key is fine", 3),
        ((501, error("api_error", "Not implemented")), "api_failed", "Your key is fine", 2),
        ((529, error("overloaded_error", "Overloaded")), "api_busy", "too much to do", 3),
        ((200, error("overloaded_error", "Overloaded")), "api_busy", "too much to do", 1),  # in the middle of an answer
        ((200, "is cut off"), "broke_off", "broke off in the middle", 1),
        ((400, error("invalid_request_error", f"Something new about {KEY}")), "api_failed", "It says: Something new about …", 2),
        ((418, "no reason at all"), "api_failed", "gave no reason (418)", 2),
    ],
)
def test_what_went_wrong_is_said_in_words_and_never_with_the_key(stand: Stand, begun: tuple[ApiKey, Turn], answers: Any, code: str, says: str, times: int) -> None:
    stand.answers = answers
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How())
    assert seen.value.code == code and says in str(seen.value)
    assert set(stand.asked) == {KEY} and len(stand.asked) == times  # asked again only when that can help. Whatever else is refused may be the web, so once without
    assert [searching(one) for one in stand.given] == [times != 2 or number == 0 for number in range(times)] and begun[0].looks_up
    assert KEY not in str(seen.value) and "{" not in str(seen.value)


@pytest.mark.parametrize(("answers", "again"), [((200, "waits"), 0.01), ((200, "silence"), 0.01), ((529, error("overloaded_error", "Overloaded")), 20)])
def test_stop_ends_it_at_once_and_without_a_complaint(stand: Stand, begun: tuple[ApiKey, Turn], monkeypatch: pytest.MonkeyPatch, answers: Any, again: float) -> None:
    """In the middle of an answer, before the first word of it, and while it waits to ask again."""

    monkeypatch.setattr(api_key, "AGAIN_AFTER", (again, again))
    stand.answers = answers
    key, turn = begun
    threading.Timer(0.5, turn.stop).start()
    since = time.monotonic()
    key.work(turn, How())
    assert turn.stopped and time.monotonic() - since < 3 and len(stand.asked) == 1
    key.work(turn, How())  # and nothing more is asked in its name
    assert len(stand.asked) == 1


def test_stop_needs_no_help_of_the_system(stand: Stand, begun: tuple[ApiKey, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    """On Windows, hanging up doesn't wake the one who listens."""

    monkeypatch.setattr(api_key, "_hang_up", lambda stream: None)
    test_stop_ends_it_at_once_and_without_a_complaint(stand, begun, monkeypatch, (200, "waits"), 0.01)


def test_when_anthropic_is_busy_it_is_asked_again(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    busy = (529, error("overloaded_error", "Overloaded"))
    stand.first, stand.answers = [busy, busy], (200, error("authentication_error", "the third time"))
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How())
    assert seen.value.code == "key_refused" and len(stand.asked) == 3


@pytest.mark.parametrize(("wait", "times"), [("0", 3), ("3600", 1), (None, 1)])
def test_a_limit_is_waited_for_only_when_it_is_over_soon(stand: Stand, begun: tuple[ApiKey, Turn], wait: str | None, times: int) -> None:
    stand.answers, stand.wait = (429, error("rate_limit_error", "Too many")), wait
    with pytest.raises(MakerError, match="has reached a limit"):
        begun[0].work(begun[1], How())
    assert len(stand.asked) == times


@pytest.mark.parametrize("typed", ["sk-ant-…", "sk-ant-one two", "sk-ant-ö"])
def test_a_key_that_can_not_be_one_says_so_and_is_sent_to_nobody(stand: Stand, begun: tuple[ApiKey, Turn], typed: str) -> None:
    begun[0].settings.set(api_key=typed)
    with pytest.raises(MakerError, match="Copy it once more"):
        begun[0].work(begun[1], How())
    assert stand.asked == []


def test_the_key_that_somebody_typed_counts_before_the_one_of_the_terminal(begun: tuple[ApiKey, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "another")
    assert begun[0].key() == KEY
    begun[0].settings.set(api_key=None)
    assert begun[0].key() == "another"
    monkeypatch.setenv("ANTHROPIC_API_KEY", " another\n")
    assert begun[0].key() == "another"


# On the web, with Anthropic's own search

PHONE, SHOP, OTHER = "https://www.phone.example/specs?of=17", "https://shop.example/case", "https://news.example/a"
SEARCHED = {"type": "server_tool_use", "id": "srv_1", "name": "web_search", "input": {"query": "iPhone 17 Pro size mm"}, "caller": {"type": "direct"}}


def page(url: str) -> dict[str, Any]:
    return {"type": "web_search_result", "url": url, "title": "A page", "encrypted_content": "Eq4x==", "page_age": None}


def back(*urls: str, of: str = "srv_1") -> dict[str, Any]:
    return {"type": "web_search_tool_result", "tool_use_id": of, "content": [page(one) for one in urls], "caller": {"type": "direct"}}


def says(text: str, *cites: str) -> dict[str, Any]:
    return {"type": "text", "text": text, **({"citations": [{"type": "web_search_result_location", "url": one, "title": None, "encrypted_index": "Xy==", "cited_text": "71.9 mm"} for one in cites]} if cites else {})}


def answer(*blocks: dict[str, Any], stop: str = "end_turn") -> tuple[int, Any]:
    """A whole one, piece by piece as Anthropic sends it."""

    said: list[dict[str, Any]] = [BEGINS[0]]
    for number, block in enumerate(blocks):
        if block["type"] == "text":
            said.append({"type": "content_block_start", "index": number, "content_block": {"type": "text", "text": "", **({"citations": []} if "citations" in block else {})}})
            said += [{"type": "content_block_delta", "index": number, "delta": {"type": "citations_delta", "citation": one}} for one in block.get("citations", [])]
            said.append({"type": "content_block_delta", "index": number, "delta": {"type": "text_delta", "text": block["text"]}})
        elif "input" in block:
            said.append({"type": "content_block_start", "index": number, "content_block": {**block, "input": {}}})
            said.append({"type": "content_block_delta", "index": number, "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}})
        else:
            said.append({"type": "content_block_start", "index": number, "content_block": block})
        said.append({"type": "content_block_stop", "index": number})
    return 200, [*said, {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 9, "server_tool_use": {"web_search_requests": 1}}}, {"type": "message_stop"}]


def another(turn: Turn, message: str) -> Turn:
    """The next message in the same design."""

    return Turn(None, turn.designs, turn.design, turn.plugins, message)  # type: ignore[arg-type]


def searching(given: dict[str, Any]) -> bool:
    return api_key.SEARCHES in given["tools"]


def told(given: dict[str, Any]) -> str:
    return given["messages"][-1]["content"][0]["text"]


def test_it_searches_and_the_chat_shows_what_for_and_the_pages_its_words_came_from(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    stand.answers = answer(says("I look it up."), SEARCHED, back(SHOP, OTHER, "javascript:alert(1)", "https://127.0.0.1/a", PHONE), says("It is "), says("71.9 mm wide", PHONE), says("."))
    key.work(turn, How())
    (given,) = stand.given
    assert [one for one in given["tools"] if "type" in one] == [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]
    assert "You can search the web" in told(given) and "You can't open a page yourself" in told(given) and looking_up.MATERIAL in told(given)
    assert "".join(turn.said) == "I look it up.\n\nIt is 71.9 mm wide."
    assert turn.lines == [{"says": "Web search: “iPhone 17 Pro size mm”", "status": "done", "links": [PHONE]}]
    shown = []
    while not turn.events.empty():
        event = turn.events.get()
        shown += [event[1]["links"]] if event[0] == "line" else []
    assert shown == [[], [SHOP, OTHER, PHONE], [PHONE]]  # when it goes out, when it is back, and when it is known what counted


def test_what_a_search_brought_goes_back_letter_by_letter(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    blocks = [SEARCHED, back(PHONE), says("71.9 mm wide", PHONE)]
    stand.first, stand.answers = [answer(*blocks)], answer(says("As I said, 71.9 mm.", PHONE))
    key.work(turn, How())
    turn = another(turn, "Say it again")
    key.work(turn, How())
    first, second = stand.given
    assert second["messages"][0] == first["messages"][0] and second["messages"][1] == {"role": "assistant", "content": blocks}
    assert turn.lines == [{"says": "From an earlier web search", "status": "done", "links": [PHONE]}]


def test_a_search_that_goes_on_with_the_next_answer(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    """Anthropic pauses a long one. And beside one of our own tools, a search only runs once that has answered."""

    key, turn = begun
    look = {"type": "tool_use", "id": "t", "name": "look", "input": {}}
    turn.use = lambda *_: Answer_("Nothing is drawn yet.")  # type: ignore[method-assign, assignment, return-value]
    stand.first = [answer(says("One moment."), SEARCHED, stop="pause_turn"), answer(back(PHONE), {**SEARCHED, "id": "srv_2", "input": {"query": "its camera"}}, look, stop="tool_use")]
    stand.answers = answer(back(SHOP, of="srv_2"), says("Now I know."))
    key.work(turn, How())
    first, second, third = (one["messages"] for one in stand.given)
    assert second == [*first, {"role": "assistant", "content": [says("One moment."), SEARCHED]}]  # and not a word from us
    assert [one["type"] for one in third[-1]["content"]] == ["tool_result"] and all(searching(one) for one in stand.given)
    assert [(one["says"], one["links"]) for one in turn.lines] == [("Web search: “iPhone 17 Pro size mm”", [PHONE]), ("Web search: “its camera”", [SHOP])]


def test_a_conversation_with_a_search_that_never_ran_is_not_gone_on_with(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    asks = {"type": "tool_use", "id": "t", "name": "ask", "input": {"questions": [{"question": "Which phone?"}]}}
    stand.first, stand.answers = [answer(SEARCHED, asks, stop="tool_use")], answer(says("Good."))
    key.work(turn, How())
    assert turn.questions and turn.lines == [{"says": "Web search: “iPhone 17 Pro size mm”", "status": "failed", "links": []}]
    key.work(another(turn, "The big one"), How())
    assert len(stand.given[-1]["messages"]) == 1


@pytest.mark.parametrize("nothing", [[], {"type": "web_search_tool_result_error", "error_code": "max_uses_exceeded"}])
def test_a_search_that_brings_nothing_says_so(stand: Stand, begun: tuple[ApiKey, Turn], nothing: Any) -> None:
    stand.answers = answer(SEARCHED, {**back(), "content": nothing}, says("I don't know."))
    begun[0].work(begun[1], How())
    assert begun[1].lines == [{"says": "Web search: “iPhone 17 Pro size mm”", "status": "failed", "links": []}]


@pytest.mark.parametrize(
    ("status", "reason"),
    [(400, "Web search is not enabled for this organization."), (400, "These tools aren't allowed here."), (400, "tools.11: Input tag 'web_search_20250305' found using 'type' does not match any of the expected tags"), (422, "web_search"), (403, "Not allowed"), (404, "x"), (405, "x"), (501, "x")],
)
def test_a_server_that_refuses_the_tool_gets_the_message_without_it(stand: Stand, begun: tuple[ApiKey, Turn], status: int, reason: str) -> None:
    key, turn = begun
    stand.first, stand.answers = [(status, error("invalid_request_error", reason))], answer(says("I can’t look anything up."))
    key.work(turn, How())
    assert "".join(turn.said) == "I can’t look anything up." and not turn.lines
    assert [searching(one) for one in stand.given] == [True, False]
    assert looking_up.CANT in told(stand.given[1]) and "You can search the web" not in told(stand.given[1])
    assert not key.looks_up  # and the settings say so
    key.work(another(turn, "Wider"), How())
    assert len(stand.given) == 3 and not searching(stand.given[2]) and len(stand.given[2]["messages"]) == 3  # it isn't tried again each time, and the talk goes on
    key.end_searches()
    assert key.looks_up  # until somebody switches it off and on again
    key.settings.set(ai_models={"api-key": "claude-another"})
    key._refused.add((KEY, api_key.MODEL))
    assert key.looks_up  # with another model it is tried


def test_old_searches_that_are_refused_are_left_out_and_the_web_stays_on(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    no = (400, error("invalid_request_error", "messages.1.content.2: Invalid `encrypted_content` in `web_search_tool_result` block"))
    stand.first, stand.answers = [answer(SEARCHED, back(PHONE), says("71.9 mm wide", PHONE)), no], answer(says("Good."))
    key.work(turn, How())
    turn = another(turn, "Wider")
    key.work(turn, How())
    assert "".join(turn.said) == "Good." and [searching(one) for one in stand.given] == [True] * 3 and key.looks_up
    assert [len(one["messages"]) for one in stand.given] == [1, 3, 1]
    stand.first = [no, no]  # and somebody who says that about a conversation without any means the tool
    key.work(another(turn, "Wider still"), How())
    assert [searching(one) for one in stand.given[3:]] == [True, True, False] and not key.looks_up


def test_one_message_has_five_searches_over_all_its_answers(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    """Anthropic counts them together, as long as only the results of our tools go back. So the number stays, and nothing else goes back."""

    def looks(number: int, *found: dict[str, Any]) -> tuple[int, Any]:
        return answer(*found, {"type": "tool_use", "id": f"t{number}", "name": "look", "input": {}}, stop="tool_use")

    def search(number: int, brings: Any = None) -> list[dict[str, Any]]:
        return [{**SEARCHED, "id": f"srv_{number}", "input": {"query": f"bulb {number}"}}, {**back(PHONE, of=f"srv_{number}"), **({"content": brings} if brings else {})}]

    key, turn = begun
    turn.use = lambda *_: Answer_("Nothing is drawn yet.")  # type: ignore[method-assign, assignment, return-value]
    stand.first = [looks(1, *search(1), *search(2), *search(3)), looks(2, *search(4), *search(5)), looks(3), looks(4, *search(6, {"type": "web_search_tool_result_error", "error_code": "max_uses_exceeded"}))]
    stand.answers = answer(says("Good."))
    key.work(turn, How())
    assert "".join(turn.said) == "Good." and all(searching(one) for one in stand.given) and len(stand.given) == 5
    results = [one["messages"][-1]["content"] for one in stand.given[1:]]
    assert all([one["type"] for one in result] == ["tool_result"] for result in results)
    assert [looking_up.ENOUGH in json.dumps(result) for result in results] == [False, True, False, True]
    assert [one["status"] for one in turn.lines] == ["done"] * 5 + ["failed"]


def test_what_is_wrong_with_something_else_leaves_the_web_on(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    stand.first, stand.answers = [(400, error("invalid_request_error", "prompt is too long: 200001 tokens > 200000 maximum"))], answer(says("Good."))
    key.work(turn, How())
    assert "".join(turn.said) == "Good." and [searching(one) for one in stand.given] == [True, False] and key.looks_up
    stand.answers = (400, error("invalid_request_error", "tools are odd"))
    with pytest.raises(MakerError):
        key.work(another(turn, "Wider"), How())
    assert key.looks_up  # without the web it went wrong as well


def test_switched_off_nothing_is_searched(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    stand.first, stand.answers = [answer(SEARCHED, back(PHONE), says("Good.", PHONE))], answer(says("Good."))
    key.work(turn, How())
    key.settings.set(looks_up=False)
    key.work(another(turn, "Wider"), How())
    given = stand.given[-1]
    assert not searching(given) and "switched off under Settings, Your AI" in told(given)
    assert len(given["messages"]) == 1  # without the tool nobody takes back what a search has brought
    key.work(Turn(None, turn.designs, turn.designs.new("Test"), turn.plugins, "A cube", watched=False), How())  # type: ignore[arg-type]
    assert not searching(stand.given[-1]) and looking_up.A_TEST in told(stand.given[-1])


@pytest.mark.parametrize("hangs_up", [True, False])  # on Windows, hanging up doesn't wake the one who listens
def test_switched_off_while_it_works_it_ends_at_once(stand: Stand, begun: tuple[ApiKey, Turn], monkeypatch: pytest.MonkeyPatch, hangs_up: bool) -> None:
    if not hangs_up:
        monkeypatch.setattr(api_key, "_hang_up", lambda stream: None)
    stand.answers = (200, "waits")
    key, turn = begun

    def off() -> None:
        key.settings.set(looks_up=False)
        key.end_searches()

    threading.Timer(0.5, off).start()
    since = time.monotonic()
    with pytest.raises(MakerError) as seen:
        key.work(turn, How())
    assert seen.value.code == "web_off" and "You switched the web off" in str(seen.value) and time.monotonic() - since < 3 and len(stand.asked) == 1
    assert not key._searching


def test_another_open_maker_may_have_switched_it_off(stand: Stand, begun: tuple[ApiKey, Turn]) -> None:
    key, turn = begun
    turn.use = lambda *_: Settings(key.settings.folder).set(looks_up=False) or Answer_("Nothing is drawn yet.")  # type: ignore[method-assign, assignment, return-value, func-returns-value]
    stand.answers = answer({"type": "tool_use", "id": "t", "name": "look", "input": {}}, stop="tool_use")
    with pytest.raises(MakerError) as seen:
        key.work(turn, How())
    assert seen.value.code == "web_off" and len(stand.given) == 1

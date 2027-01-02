"""An OpenAI-compatible API: what somebody reads when it doesn't answer as it should.
The requests are real ones, only the AI is a small server in its place."""

from __future__ import annotations

import contextlib
import gzip
import json
import threading
import time
import tracemalloc
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from open_maker.ai import AIs, looking_up, openai_api
from open_maker.ai.models import How
from open_maker.ai.openai_api import OpenAI
from open_maker.designs import Designs
from open_maker.engine.errors import MakerError
from open_maker.plugins import Plugins
from open_maker.settings import Settings
from open_maker.turn import Answer as Answer_
from open_maker.turn import Picture, Turn

KEY = "sk-this-one-is-made-up"


def chunks(*says: str) -> list[dict[str, Any]]:
    """An answer that only says things, as pieces of a stream."""

    return [{"choices": [{"delta": {"content": one}}]} for one in says] + [{"choices": [{"delta": {}, "finish_reason": "stop"}]}]


class Stand(ThreadingHTTPServer):
    """In the AI's place. ``answers`` is a status with what goes with it. With 200 the body is the stream, line by line.
    ``first`` are answers that come before that one. "silence" is one that never begins, and "waits" one that never ends:
    both listen whether the other side hangs up."""

    answers: tuple[int, Any] = (200, [])
    gets: tuple[int, Any] = (200, {"object": "list", "data": []})  # what a question that needs no AI answers
    first: list[tuple[int, Any]]
    asked: list[str | None]
    given: list[dict[str, Any]]
    paths: list[str]
    wait: str | None = None
    zips = False  # many servers do that with a longer answer, as the client says that it can unpack one
    leads = ""  # to another address
    trickles = False  # one letter at a time, and never an end
    left: threading.Event  # the other side has hung up
    packet = b""  # sent as it is, whatever was asked


class Answer(BaseHTTPRequestHandler):
    server: Stand

    def log_message(self, *_: Any) -> None: ...

    def do_GET(self) -> None:  # noqa: N802
        self.server.paths.append(self.path)
        self.server.asked.append(self.headers.get("authorization"))
        if self.server.trickles:
            self.send_response(200)
            self.end_headers()
            with contextlib.suppress(OSError):
                while not time.sleep(0.02):
                    self.wfile.write(b" ")
            return self.server.left.set()
        status, body = self.server.first.pop(0) if self.server.first else self.server.gets
        self._send(status, body)

    def do_POST(self) -> None:  # noqa: N802
        self.server.paths.append(self.path)
        self.server.given.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.server.asked.append(self.headers.get("authorization"))
        status, body = self.server.first.pop(0) if self.server.first else self.server.answers
        if status != 200:
            return self._send(status, body)
        if body in ("silence", "waits"):
            if body == "waits":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(f"data: {json.dumps(chunks('Half')[0])}\n\n".encode())
            self.connection.settimeout(6)
            with contextlib.suppress(OSError):
                if self.connection.recv(1) == b"":
                    self.server.left.set()
            return
        self._send(200, body, stream=True)

    def _send(self, status: int, body: Any, stream: bool = False) -> None:
        says = body if isinstance(body, str) else json.dumps(body) if not stream else (f"data: {json.dumps(body)}\n\n" if isinstance(body, dict) else "".join(f"data: {json.dumps(one)}\n\n" for one in body) + "data: [DONE]\n\n")
        sent = self.server.packet or (gzip.compress(says.encode()) if self.server.zips else says.encode())
        self.send_response(status)
        if self.server.zips:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
        if self.server.leads:
            self.send_header("Location", self.server.leads)
        if self.server.wait:
            self.send_header("retry-after", self.server.wait)
        self.send_header("Content-Length", str(len(sent)))
        self.end_headers()
        self.wfile.write(sent)
        self.wfile.flush()


@contextlib.contextmanager
def standing() -> Iterator[Stand]:
    server = Stand(("127.0.0.1", 0), Answer)
    server.asked, server.given, server.paths, server.first, server.left, server.daemon_threads = [], [], [], [], threading.Event(), True
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def stand(monkeypatch: pytest.MonkeyPatch) -> Iterator[Stand]:
    monkeypatch.setattr(openai_api, "AGAIN_AFTER", (0.01, 0.02))
    with standing() as server:
        yield server


@pytest.fixture
def elsewhere() -> Iterator[Stand]:
    """Another server, of somebody else."""

    with standing() as server:
        yield server


@pytest.fixture
def ais(tmp_path: Path) -> AIs:
    settings = Settings(tmp_path / "settings")
    return AIs(settings, Plugins(settings), None, None)  # type: ignore[arg-type]


def at(server: Stand, below: str = "/v1") -> str:
    return f"http://127.0.0.1:{server.server_port}{below}"


@pytest.fixture
def begun(tmp_path: Path, stand: Stand) -> tuple[OpenAI, Turn]:
    settings = Settings(tmp_path / "settings")
    settings.set(openai_key=KEY, openai_base=f"http://127.0.0.1:{stand.server_port}")
    plugins, designs = Plugins(settings), Designs(tmp_path / "designs", b"only for this test")
    return OpenAI(settings, plugins), Turn(None, designs, designs.new("Tray"), plugins, "A tray")  # type: ignore[arg-type]


def call(name: str, given: str = '{"size": 10}') -> list[dict[str, Any]]:
    """One answer that asks for a tool, as it comes piece by piece."""

    return [
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": name, "arguments": given[:5]}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": given[5:]}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
    ]


@pytest.mark.parametrize(
    ("answers", "code", "says"),
    [
        ((401, {"error": {"message": "Invalid API key provided"}}), "key_refused", "didn't accept this API key"),
        ((403, {"error": {"message": "Forbidden"}}), "key_refused", "didn't accept this API key"),
        ((401, {"error": {"message": f"Key {KEY} has no credit"}}), "key_empty", "no credit left"),
        ((404, {"error": {"message": "model not found"}}), "key_not_for_this", "Choose another one"),
        ((429, {"error": {"message": "You exceeded your current quota"}}), "key_limit", "reached a limit"),
        ((400, {"error": {"message": f"Something new about {KEY}"}}), "api_failed", "It says: Something new about …"),
        ((418, {}), "api_failed", "gave no reason (418)"),
        ((500, {"error": {"message": "boom"}}), "api_busy", "too much to do"),
    ],
)
def test_what_went_wrong_is_said_in_words_and_never_with_the_key(stand: Stand, begun: tuple[OpenAI, Turn], answers: Any, code: str, says: str) -> None:
    stand.answers = answers
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == code and says in str(seen.value) and KEY not in str(seen.value)


def test_a_busy_answer_is_asked_again_and_then_comes(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.first = [(500, {"error": {"message": "boom"}})]
    stand.answers = (200, chunks("Here it is."))
    begun[0].work(begun[1], How(model="a-model"))
    assert "".join(begun[1].said) == "Here it is." and len(stand.given) == 2


def test_it_asks_once_with_everything_and_no_key_means_no_header(stand: Stand, tmp_path: Path) -> None:
    settings = Settings(tmp_path / "no-key")
    settings.set(openai_base=f"http://127.0.0.1:{stand.server_port}")  # a program on this computer, which wants no key
    plugins, designs = Plugins(settings), Designs(tmp_path / "designs", b"only for this test")
    ai, turn = OpenAI(settings, plugins), Turn(None, designs, designs.new("Box"), plugins, "A box")  # type: ignore[arg-type]
    stand.answers = (200, chunks("done"))
    ai.work(turn, How(model="local-model"))
    assert stand.asked == [None] and stand.given[0]["model"] == "local-model" and stand.given[0]["stream"] is True
    assert not stand.given[0]["messages"][0]["content"].startswith("The person says")  # the instructions go in their own message


def test_tools_are_offered_and_one_is_run_and_answered(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    turn = begun[1]
    stand.answers = (200, [])  # replaced below: the stand answers the second question with the end

    def use(name: Any, given: Any) -> Answer_:
        calls.append((name, given))
        return Answer_("Drawn.")

    calls: list[tuple[Any, Any]] = []
    monkeypatch.setattr(turn, "use", use)
    stand.first, stand.answers = [(200, call("draw"))], (200, chunks("Ready."))
    begun[0].work(turn, How(model="a-model"))
    assert stand.given[0]["tools"][0]["function"]["name"] == "ask"  # the same tools as everyone else gets
    assert stand.given[0]["tools"][0]["function"]["parameters"] == turn.tools[0]["input_schema"]
    assert calls == [("draw", {"size": 10})]
    back = [one for one in stand.given[1]["messages"] if one["role"] == "tool"]
    assert back == [{"role": "tool", "tool_call_id": "c1", "content": "Drawn."}] and "".join(turn.said) == "Ready."


SEEN = Answer_("Version 1, from four sides.", picture=Picture("image/png", "QUJD"))


def test_it_sees_the_picture_of_what_it_drew(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    two = [*call("look"), {"choices": [{"delta": {"tool_calls": [{"index": 1, "id": "c2", "function": {"name": "check", "arguments": "{}"}}]}}]}]
    stand.first, stand.answers = [(200, two)], (200, chunks("It looks right."))
    monkeypatch.setattr(begun[1], "use", lambda name, _given: SEEN if name == "look" else Answer_("[]"))
    begun[0].work(begun[1], How(model="a-model"))
    *_, asked, one, other, picture = stand.given[1]["messages"]
    assert [asked["role"], one["tool_call_id"], other["tool_call_id"]] == ["assistant", "c1", "c2"]  # all the results right behind the question for them
    assert one["content"] == SEEN.text and picture["role"] == "user" and "`look`" in picture["content"][0]["text"]
    assert picture["content"][1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}


def test_it_gets_all_of_what_it_reads(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    """A file comes in pieces of 30,000 letters, a page of a plugin may have 60,000, and what the person always wants stands at the end of the instructions."""

    long = "a\tb\n" * 15_000
    stand.first, stand.answers = [(200, call("read_file"))], (200, chunks("Read."))
    monkeypatch.setattr(begun[1], "use", lambda *_: Answer_(long))
    monkeypatch.setattr(begun[1].designs, "knows", lambda: long + "And no glue.")
    begun[0].work(begun[1], How(model="a-model"))
    told, *_, read = stand.given[1]["messages"]
    assert read["content"] == long and told["content"].rstrip().endswith("And no glue.")


@pytest.mark.parametrize(
    "refuses",
    [
        (400, {"error": {"message": "Model does not support images. Please use a model that does."}}),
        (404, {"error": {"message": "No endpoints found that support image input"}}),
        (422, {"detail": "messages[3].content must be a string"}),
        (500, {"error": {"message": "image input is not supported - hint: if this is unexpected, you may need to provide the mmproj"}}),
        (200, {"error": {"message": "This model has no vision."}}),
    ],
)
def test_a_model_that_sees_nothing_goes_on_without_the_pictures(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch, refuses: Any) -> None:
    key, turn = begun
    monkeypatch.setattr(turn, "use", lambda *_: SEEN)
    monkeypatch.setattr(turn, "pictures", lambda: [("Their photo:", Picture("image/jpeg", "REVG"))])
    stand.first, stand.answers = [refuses, (200, call("look")), refuses], (200, chunks("Made without looking."))
    key.work(turn, How(model="a-model"))
    given = [json.dumps(one["messages"]) for one in stand.given]
    assert ["image_url" in one for one in given] == [True, False, True, False] and not any("REVG" in one for one in given[1:])
    assert "Their photo:" in given[1] and "tell them that you can't see it" in given[1] and all(isinstance(one["content"], str) for one in stand.given[3]["messages"])
    assert "".join(turn.said) == "Made without looking."
    assert [line["says"] for line in turn.lines].count(openai_api.UNSEEN) == 1  # the person knows, and reads it once


@pytest.mark.parametrize(("status", "code"), [(401, "key_refused"), (429, "key_limit"), (500, "api_busy")])
def test_what_is_not_about_pictures_is_not_asked_again_without_them(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch, status: int, code: str) -> None:
    monkeypatch.setattr(begun[1], "pictures", lambda: [("Their photo:", Picture("image/jpeg", "REVG"))])
    stand.answers = (status, {"error": {"message": "No"}})
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == code and all("image_url" in json.dumps(one) for one in stand.given)


def test_when_it_was_not_the_pictures_the_person_reads_what_it_was(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(begun[1], "pictures", lambda: [("Their photo:", Picture("image/jpeg", "REVG"))])
    stand.first, stand.answers = [(400, {"error": "Too long"})], (400, {"error": "Still too long"})
    with pytest.raises(MakerError, match="It says: Still too long"):
        begun[0].work(begun[1], How(model="a-model"))
    assert len(stand.given) == 2


def test_what_it_says_comes_to_the_page_piece_by_piece(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.answers = (200, chunks("Half", " and whole."))
    begun[0].work(begun[1], How(model="a-model"))
    assert begun[1].said == ["Half", " and whole."]


def test_an_answer_cut_off_says_so(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.answers = (200, [{"choices": [{"delta": {"content": "so much"}}]}, {"choices": [{"delta": {}, "finish_reason": "length"}]}])
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == "cut_off"


def test_the_models_come_from_the_address_itself(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.first = [(200, {"data": [{"id": "gpt-one"}, {"id": "gpt-two"}, {"id": "gpt-one"}, {"nothing": "here"}]})]
    found = begun[0].models()
    assert [one["id"] for one in found] == ["", "gpt-one", "gpt-two"]
    assert stand.paths == ["/models"] and stand.asked == [f"Bearer {KEY}"]


def test_a_packed_answer_is_read_like_any_other(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.zips, stand.gets = True, (200, {"data": [{"id": "gpt-one"}]})
    assert [one["id"] for one in begun[0].models()] == ["", "gpt-one"]
    stand.answers = (400, {"error": {"message": f"the model is asleep, {KEY}"}})
    with pytest.raises(MakerError, match="It says: the model is asleep, …"):
        begun[0].work(begun[1], How(model="gpt-one"))
    stand.answers = (200, chunks("Here", " it is."))
    begun[0].work(begun[1], How(model="gpt-one"))
    assert "".join(begun[1].said) == "Here it is."


def test_a_small_packet_that_unpacks_to_a_huge_one_is_not_unpacked_to_its_end(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    """60 MB out of 60 KB. Nothing of it is a list of models, and no more of it is kept than the limit."""

    stand.zips, stand.packet = True, gzip.compress(b'{"data": [{"id": "gpt-one"}], "more": "' + b" " * 60_000_000 + b'"}')
    tracemalloc.start()
    try:
        assert begun[0].models() == []
        assert tracemalloc.get_traced_memory()[1] < 5 * openai_api.MAX_ANSWER
    finally:
        tracemalloc.stop()


def test_an_empty_address_list_is_not_a_crash(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.gets = (200, {"object": "list", "data": "not a list at all"})
    assert begun[0].models() == []


def test_nothing_chosen_takes_the_first_of_the_list(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    begun[0].settings.set(models={"openai": [{"id": "", "name": "GPT One"}, {"id": "gpt-one", "name": "GPT One"}, {"id": "gpt-two", "name": "GPT Two"}]})
    stand.answers = (200, chunks("done"))
    begun[0].work(begun[1], How())
    assert stand.given[0]["model"] == "gpt-one"


def test_nothing_kept_yet_asks_the_address_and_keeps_what_it_hears(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.first = [(200, {"data": [{"id": "gpt-one"}, {"id": "gpt-two"}]})]
    stand.answers = (200, chunks("done"))
    begun[0].work(begun[1], How())
    assert stand.given[0]["model"] == "gpt-one"  # the first of its own list answers
    kept = (begun[0].settings.get("models") or {})["openai"]
    assert [one["id"] for one in kept] == ["", "gpt-one", "gpt-two"]  # and the page can show the choice right after


@pytest.mark.parametrize(
    ("named", "typed", "goes"),
    [
        (None, None, False),  # a key left over in the Terminal chooses no server by itself, and OpenAI least of all
        (None, "https://api.openai.com/v1", True),
        (None, "http://127.0.0.1:11434/v1", False),  # Ollama has no business with a key for OpenAI
        (None, "https://api.openai.com.evil.example/v1", False),
        ("https://gateway.example/v1", None, True),
        ("https://gateway.example/v1", "https://gateway.example/v1/", True),
        ("https://gateway.example/v1", "http://127.0.0.1:11434/v1", False),
        ("https://gateway.example/v1", "https://api.openai.com/v1", False),  # it is for the one that stands beside it
        ("gateway.example/v1", None, False),  # mistyped, and OpenAI is not who was meant
        ("gateway.example/v1", "https://api.openai.com/v1", False),
    ],
)
def test_a_key_from_the_terminal_is_for_openai_or_for_the_address_beside_it(ais: AIs, monkeypatch: pytest.MonkeyPatch, named: str | None, typed: str | None, goes: bool) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    if named:
        monkeypatch.setenv("OPENAI_BASE_URL", named)
    if typed:
        ais.change({"id": "openai", "base": typed})
    assert ais.openai.key() == (KEY if goes else None)
    if not (named or typed):
        assert (ais.openai.base(), ais.openai.ready(), ais._state("openai")[0], ais.openai.models()) == ("", False, "no_key", []) and ais.chosen() != "openai"
    assert typed or ais.openai.ready() is goes


def test_a_key_of_ones_own_counts_before_the_one_of_the_terminal(stand: Stand, ais: AIs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-of-the-terminal-made-up")
    monkeypatch.setenv("OPENAI_BASE_URL", at(stand))
    ais.change({"id": "openai", "api_key": KEY})
    ais.openai.models()
    assert stand.asked == [f"Bearer {KEY}"]


def test_an_answer_that_grows_without_end_is_stopped(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai_api, "MAX_ANSWER", 40)
    stand.answers = (200, chunks(*(["a mouth that never stops telling "] * 10)))
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How("gpt-one"))
    assert seen.value.code == "too_much"


def test_an_address_naming_absurdly_long_ones_is_not_believed(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.gets = (200, {"object": "list", "data": [{"id": "x" * 401}, {"id": "gpt-one"}]})
    assert [one["id"] for one in begun[0].models()] == ["", "gpt-one"]  # one line is the longest an id may be


def test_a_key_without_an_address_is_not_kept(ais: AIs) -> None:
    with pytest.raises(MakerError, match="Write that one, too"):
        ais.change({"id": "openai", "base": "", "api_key": KEY})
    assert ais.settings.get("openai_key") is None and not ais.openai.ready()


# What needs the newer API


OPENAI_SAYS = {  # word for word, from https://community.crewai.com/t/bug-report-openai-5-6-family-fails-all-tool-calling-via-native-openai-provider/7648: no effort was sent there either
    "message": "Function tools with reasoning_effort are not supported for gpt-5.6-sol in /v1/chat/completions. To use function tools, use /v1/responses or set reasoning_effort to 'none'.",
    "type": "invalid_request_error", "param": "reasoning_effort", "code": None,
}  # fmt: skip


@pytest.mark.parametrize(
    "answers",
    [
        (400, {"error": OPENAI_SAYS}),
        (400, {"error": {**OPENAI_SAYS, "message": "That isn't possible."}}),  # in other words, and only the fact beside them
        (400, {"error": {"message": "Tool calling with gpt-6-astra requires the Responses API.", "type": "invalid_request_error", "param": "tools"}}),
        (404, {"error": {"message": "This model is only supported in v1/responses and not in v1/chat/completions.", "param": "model"}}),
        (200, [{"error": OPENAI_SAYS}]),
    ],
)
@pytest.mark.parametrize("sees", [True, False])
def test_a_model_that_needs_the_newer_api_is_named_as_that(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch, answers: Any, sees: bool) -> None:
    key, turn = begun
    if sees:
        monkeypatch.setattr(turn, "pictures", lambda: [("Their photo:", Picture("image/jpeg", "REVG"))])
    stand.answers = answers
    with pytest.raises(MakerError, match="This model needs a newer API that Open Maker doesn't support yet. Choose another one.") as raised:
        key.work(turn, How(model="a-model"))
    assert raised.value.code == "too_new" and len(stand.given) == 1 and turn.lines == []  # and nobody tries it without the pictures, or again


def test_what_else_is_refused_isnt_taken_for_that(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.answers = (400, {"error": {"message": "This model doesn't support tools.", "param": "tools"}})
    with pytest.raises(MakerError, match="didn't take this. It says: This model doesn't support tools."):
        begun[0].work(begun[1], How(model="a-model"))


@pytest.mark.parametrize(
    ("base", "says"),
    [
        ("https://api.openai.com/v1", "OpenAI's current models need a newer API that Open Maker doesn't support yet. Use Codex for OpenAI models."),
        ("https://eu.api.openai.com/v1", "OpenAI's current models need"),
        ("https://api.openai.com.evil.example/v1", "This model needs"),
    ],
)
def test_openai_itself_is_called_by_its_name(ais: AIs, base: str, says: str) -> None:
    ais.change({"id": "openai", "base": base})  # one may save it
    assert str(openai_api._too_new(openai_api._Where(ais.openai.base(), None))).startswith(says)


# Another address


def test_a_key_and_a_model_stay_with_the_server_they_were_chosen_for(stand: Stand, elsewhere: Stand, ais: AIs) -> None:
    stand.gets = (200, {"data": [{"id": "theirs"}]})
    for one in ({"base": at(stand)}, {"api_key": KEY}, {"model": "theirs"}):
        ais.change({"id": "openai", **one})
    ais.look()
    ais.change({"id": "openai", "base": at(stand, "/v2")})  # the same server, by another path
    assert ais.openai.key() == KEY and ais.openai.models() and stand.asked == [f"Bearer {KEY}"] * 2
    ais.change({"id": "openai", "base": at(elsewhere)})
    ais.look()
    assert elsewhere.asked == [None] and KEY not in (ais.settings.folder / "settings.json").read_text("utf-8")
    (told,) = [one for one in ais.describe() if one["id"] == "openai"]
    assert told["model"] == "" and [one["id"] for one in told["models"]] == [""] and not told["can_forget"]  # and its models aren't shown for those of the new one
    ais.change({"id": "openai", "base": at(stand)})
    assert ais.openai.key() is None  # not kept in secret either


def test_a_key_that_comes_with_a_new_address_is_for_that_one(stand: Stand, elsewhere: Stand, ais: AIs) -> None:
    ais.change({"id": "openai", "base": at(stand), "api_key": "sk-the-first-made-up"})
    ais.change({"id": "openai", "base": at(elsewhere), "api_key": KEY, "model": "one"})
    ais.openai.models()
    assert elsewhere.asked == [f"Bearer {KEY}"] and stand.asked == [] and ais.settings.get("ai_models") == {"openai": "one"}


def test_a_key_stays_with_the_address_that_the_terminal_knew_when_it_was_typed(elsewhere: Stand, stand: Stand, ais: AIs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_BASE_URL", at(stand))
    ais.change({"id": "openai", "api_key": KEY})
    monkeypatch.setenv("OPENAI_BASE_URL", at(elsewhere))  # started from another Terminal the next day
    ais.openai.models()
    assert stand.asked == [f"Bearer {KEY}"] and elsewhere.asked == []


def test_a_message_stays_with_the_address_it_began_with(stand: Stand, elsewhere: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    def use(*_: Any) -> Answer_:  # somebody is in the settings while it works
        begun[0].moves(at(elsewhere))
        begun[0].takes("sk-for-the-other-made-up")
        return Answer_("Drawn.")

    monkeypatch.setattr(begun[1], "use", use)
    stand.first, stand.answers = [(200, call("draw"))], (200, chunks("Ready."))
    begun[0].work(begun[1], How(model="a-model"))
    assert stand.asked == [f"Bearer {KEY}"] * 2 and elsewhere.given == []


# Stop


@pytest.mark.parametrize(("answers", "said"), [((200, "waits"), ["Half"]), ((200, "silence"), [])])
def test_stop_ends_it_at_once_and_the_other_side_hears_it(stand: Stand, begun: tuple[OpenAI, Turn], answers: Any, said: list[str]) -> None:
    """In the middle of an answer, and before the first word of it: a program on this computer may read the question for minutes, and the next one waits for it."""

    stand.answers = answers
    key, turn = begun
    threading.Timer(0.3, turn.stop).start()
    since = time.monotonic()
    key.work(turn, How(model="a-model"))
    assert turn.stopped and time.monotonic() - since < 2 and turn.said == said and len(stand.given) == 1
    assert stand.left.wait(2)
    key.work(turn, How(model="a-model"))  # and nothing more is asked in its name
    assert len(stand.given) == 1


def test_stop_needs_no_help_of_the_system(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    """On Windows, hanging up doesn't wake the one who listens."""

    monkeypatch.setattr(openai_api, "_hang_up", lambda _line: None)
    stand.answers = (200, "waits")
    threading.Timer(0.3, begun[1].stop).start()
    since = time.monotonic()
    begun[0].work(begun[1], How(model="a-model"))
    assert time.monotonic() - since < 2


# Where a key must not end up


@pytest.mark.parametrize(
    "typed",
    [
        "127.0.0.1:11434/v1", "ftp://127.0.0.1/v1", "file:///etc/passwd", "http://", "https:///v1", "http://[::1/v1", "http://127.0.0.1:99999/v1", "https://ai.example/v 1",
        "http://me:secret@127.0.0.1:1234/v1", "https://token@ai.example/v1", "https://api.openai.com@evil.example/v1", "https://api.openai.com\\@evil.example/v1",
        "https://ai.example/v1?key=secret", "https://ai.example/v1#part", "https://\u0430i.example/v1",
    ],
)  # fmt: skip
def test_what_is_no_plain_address_is_neither_saved_nor_taken_from_the_terminal(ais: AIs, monkeypatch: pytest.MonkeyPatch, typed: str) -> None:
    with pytest.raises(MakerError, match="not a base URL that can be saved"):
        ais.change({"id": "openai", "base": typed})
    assert ais.settings.get("openai_base") is None
    monkeypatch.setenv("OPENAI_BASE_URL", typed)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    assert (ais.openai.base(), ais.openai.key()) == ("", None) and "secret" not in json.dumps(ais.describe())
    ais.settings.set(openai_base=typed, openai_key="sk-written-by-hand")  # into the file
    assert ais.openai.key() is None


@pytest.mark.parametrize(("place", "may"), [("127.0.0.1", True), ("192.168.1.20", True), ("100.101.102.103", True), ("fd00::1", True), ("8.8.8.8", False), ("2a00:1450:4001::1", False)])
def test_without_https_nothing_leaves_ones_own_network(ais: AIs, monkeypatch: pytest.MonkeyPatch, place: str, may: bool) -> None:
    """Also when the name has come to stand for somewhere else since it was saved."""

    now = ["10.0.0.1"]
    monkeypatch.setattr(looking_up, "_stands_for", lambda _name: now)
    ais.change({"id": "openai", "base": "http://tower.example:8080/v1", "api_key": KEY})
    now[:] = [place]
    asked: list[Any] = []
    monkeypatch.setattr("httpx2.Client", lambda **_: asked.append("asked") or contextlib.nullcontext())
    ais.openai.models()
    assert bool(asked) is may
    if may:
        ais.change({"id": "openai", "base": "http://tower.example:8080/v1"})
        return
    with pytest.raises(MakerError, match="anybody on the way could read your API key"):
        ais.change({"id": "openai", "base": "http://tower.example:8080/v1"})
    with pytest.raises(MakerError, match="Begin this base URL with https"):
        ais.openai.work(None, How())  # type: ignore[arg-type]
    ais.change({"id": "openai", "base": "https://tower.example:8080/v1"})


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_an_address_that_sends_one_on_gets_the_key_nowhere_else(stand: Stand, elsewhere: Stand, begun: tuple[OpenAI, Turn], status: int) -> None:
    stand.leads, stand.gets, stand.answers = at(elsewhere, "/chat/completions"), (status, {}), (status, {})
    assert begun[0].models() == []
    with pytest.raises(MakerError, match=rf"\({status}\)"):
        begun[0].work(begun[1], How(model="a-model"))
    assert elsewhere.asked == [] and len(stand.asked) == 2


# A server that is slow, or strange


def test_a_list_that_never_ends_holds_nobody_up(stand: Stand, begun: tuple[OpenAI, Turn], ais: AIs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai_api, "LIST_SECONDS", 0.3)
    stand.trickles = True
    ais.change({"id": "openai", "base": at(stand)})
    since = time.monotonic()
    ais.look()
    assert time.monotonic() - since < 2 and stand.left.wait(2)
    monkeypatch.setattr(openai_api, "LIST_SECONDS", 20)
    threading.Timer(0.3, begun[1].stop).start()
    begun[0].work(begun[1], How())  # it asks for the list first, and hears Stop meanwhile
    assert time.monotonic() - since < 4 and stand.given == []


@pytest.mark.parametrize(
    "piece",
    [
        {"choices": 7}, {"choices": [None, 7, {"delta": 7}, {"delta": {"content": 7, "tool_calls": 7}}]}, {"choices": {"delta": {}}}, [], None,
        {"choices": [{"delta": {"tool_calls": [None, {"function": "draw"}, {"index": "x", "function": {"name": 7, "arguments": {"a": 1}}}]}}]},
    ],
)  # fmt: skip
def test_strange_pieces_end_no_answer(stand: Stand, begun: tuple[OpenAI, Turn], piece: Any) -> None:
    stand.answers = (200, [piece, *chunks("All the same.")])
    begun[0].work(begun[1], How(model="a-model"))
    assert begun[1].said == ["All the same."]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (f"data: {json.dumps(call('draw')[0])}\n\n", "broke_off"),  # half of what it wanted to draw with
        (f"data: {json.dumps(chunks('Half of')[0])}\n\n", "broke_off"),
        ("<html>Welcome to my router</html>", "not_understood"),
        ("", "not_understood"),
        ("data: " + "x" * 1_100_000, "not_understood"),  # one line without an end
    ],
)
def test_half_an_answer_is_none(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch, body: str, code: str) -> None:
    monkeypatch.setattr(begun[1], "use", lambda *_: pytest.fail("used with half of what it wanted to say"))
    stand.answers = (200, body)
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == code


def test_long_thinking_is_no_long_answer(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    """Many models on a computer of one's own send their thinking along. Nothing of it is kept, so it doesn't count."""

    monkeypatch.setattr(openai_api, "MAX_ANSWER", 40)
    stand.answers = (200, [*({"id": "chatcmpl-1", "choices": [{"delta": {"reasoning_content": "hm"}}]} for _ in range(50)), *chunks("Here it is.")])
    begun[0].work(begun[1], How(model="a-model"))
    assert begun[1].said == ["Here it is."]


def test_it_does_not_ask_for_tools_without_end(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.answers = (200, [{"choices": [{"delta": {"tool_calls": [{"index": at_, "id": f"c{at_}", "function": {"name": "look"}}]}}]} for at_ in range(openai_api.MAX_CALLS + 1)])
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == "too_much"


def test_a_program_on_this_computer_says_why_it_fails(stand: Stand, begun: tuple[OpenAI, Turn]) -> None:
    stand.answers = (500, {"error": {"message": f"model requires more system memory (9 GiB) than is available, {KEY}"}})
    with pytest.raises(MakerError, match=r"It says: model requires more system memory \(9 GiB\) than is available, …") as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == "api_busy"


def test_one_that_says_nothing_for_long_is_not_called_unreachable(stand: Stand, begun: tuple[OpenAI, Turn], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai_api, "SILENCE", 0.3)
    stand.answers = (200, "silence")
    with pytest.raises(MakerError) as seen:
        begun[0].work(begun[1], How(model="a-model"))
    assert seen.value.code == "silent" and "choose a faster model" in str(seen.value)


@pytest.mark.parametrize("typed", ["sk-…", "sk-one two", "sk-ö"])
def test_a_key_that_can_not_be_one_says_so_and_is_sent_to_nobody(stand: Stand, begun: tuple[OpenAI, Turn], typed: str) -> None:
    begun[0].settings.set(openai_key=typed)
    with pytest.raises(MakerError, match="Copy it once more"):
        begun[0].work(begun[1], How(model="a-model"))
    assert stand.asked == []


# On a server


def test_on_a_server_nobody_makes_it_ask_an_address(stand: Stand, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It stands in a network that is not theirs. Neither what somebody sends, nor what was kept, nor what the server itself knows has it ask."""

    monkeypatch.setenv("OPEN_MAKER_HOSTED", "1")
    monkeypatch.setenv("OPEN_MAKER_OWN_KEY", "1")
    monkeypatch.setenv("OPENAI_BASE_URL", at(stand))
    settings = Settings(tmp_path / "settings")
    settings.set(ai="openai", openai_base=at(stand), openai_key=KEY)
    ais = AIs(settings, Plugins(settings), None, None)  # type: ignore[arg-type]
    for given in ({"id": "openai", "base": at(stand)}, {"id": "openai", "api_key": KEY}, {"id": "openai"}):
        with pytest.raises(MakerError, match="does not know this AI"):
            ais.change(given)
    with pytest.raises(MakerError, match="does not know this AI"):
        ais.test("openai")
    ais.anew("openai")
    ais.look()
    assert [one["id"] for one in ais.describe()] == ["api-key"] and ais.chosen() == "api-key" and stand.asked == []
    ais.change({"base": at(stand, "/else")})  # for the one that is there, an address means nothing
    assert settings.get("openai_base") == at(stand)

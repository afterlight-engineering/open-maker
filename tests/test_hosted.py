"""Open Maker on a server: the AI is there, what needs a computer of one's own is gone, and nothing says what isn't true there."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from conftest import Ask, events

from open_maker import SOURCE, __version__, hosted, ours, updates
from open_maker.ai import instructions, looking_up
from open_maker.ai.api_key import SEARCHES
from open_maker.engine import reading
from open_maker.engine.errors import MakerError
from open_maker.server import PAGE, STRANGER, Maker, Server

PASS = "omp_a-pass-and-no-key-q7Zx"
THEIRS = "sk-ant-this-one-is-made-up"
OF_A_COMPUTER = re.compile(r"this computer|your computer|Finder|Explorer|Terminal|the drive|the disk|\.venv|folder of your designs", re.IGNORECASE)
CAN = {"image_input": {"supported": True}, "effort": {"supported": True, "low": {"supported": True}, "medium": {"supported": True}}, "thinking": {"supported": True, "types": {"adaptive": {"supported": True}}}}


class Front(ThreadingHTTPServer):
    """What stands before the AI there. It knows what is left, which models one may use, and says no in finished sentences."""

    daemon_threads = True
    left: tuple[int, Any] = (200, {"share": 0.62})
    models = ("claude-one",)
    refuses: tuple[int, str, str] | None = None
    refuses_tools = False  # those that Anthropic itself brings
    says_who: dict[str, str] = {}  # noqa: RUF012 - set anew by each test
    slow = takes = 0.0
    now = at_once = 0
    more: dict[str, dict[str, Any]] = {}  # noqa: RUF012


class Answer(BaseHTTPRequestHandler):
    server: Front

    def log_message(self, *_: Any) -> None: ...

    def _say(self, status: int, body: Any, kind: str = "application/json") -> None:
        sent = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        for name, value in self.server.says_who.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(sent)))
        self.end_headers()
        self.wfile.write(sent)

    def do_GET(self) -> None:  # noqa: N802
        self.server.asked.append((self.path, self.headers["x-api-key"]))
        if self.path == "/v1/left":
            self.server.headers_.append(dict(self.headers))
            time.sleep(self.server.slow)
            return self._say(*self.server.left)
        self._say(200, {"data": [{"type": "model", "id": one, "display_name": one, "created_at": "2026-01-01T00:00:00Z", "capabilities": CAN, **self.server.more.get(one, {})} for one in self.server.models], "has_more": False})

    def do_POST(self) -> None:  # noqa: N802
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append((self.path, self.headers["x-api-key"]))
        self.server.models_asked.append(asked["model"])
        self.server.given.append(asked)
        self.server.made_by.append(self.headers.get("Open-Maker-By") or "")
        self.server.headers_.append(dict(self.headers))
        self.server.now += 1
        self.server.at_once = max(self.server.at_once, self.server.now)
        time.sleep(self.server.takes)
        self.server.now -= 1
        if self.server.refuses_tools and any("type" in tool for tool in asked["tools"]):
            return self._say(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "These tools aren't allowed here."}})
        if self.server.refuses:
            status, kind, says = self.server.refuses
            return self._say(status, {"type": "error", "error": {"type": kind, "message": says}})
        said = [
            {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "m", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Gladly."}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}},
            {"type": "message_stop"},
        ]
        self._say(200, "".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in said), "text/event-stream")


@pytest.fixture
def front(monkeypatch: pytest.MonkeyPatch) -> Iterator[Front]:
    server = Front(("127.0.0.1", 0), Answer)
    server.asked, server.models_asked, server.made_by, server.headers_, server.given = [], [], [], [], []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name, value in {"OPEN_MAKER_HOSTED": "1", "ANTHROPIC_API_KEY": PASS, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}", "OPEN_MAKER_ACCOUNT_OUT": "/design/-/you", "OPEN_MAKER_BELOW": "/design"}.items():
        monkeypatch.setenv(name, value)
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def maker(front: Front, maker: Maker) -> Maker:
    """The usual one, made while the switch is on."""

    return maker


def health(ask: Ask) -> dict[str, Any]:
    return ask("/api/health")[1]["data"]


def say(ask: Ask, message: str = "A tray", **more: Any) -> list[tuple[str, dict[str, Any]]]:
    status, stream = ask("/api/say", {"message": message, **more})
    assert status == 200, stream
    return events(stream)


# The AI that is included


def test_a_drawing_may_take_longer_on_a_server_and_only_there():
    import subprocess
    import sys

    def says(word: str) -> str:
        asked = [sys.executable, "-c", "from open_maker.engine import box; print(box.WALL_SECONDS)"]
        return subprocess.run(asked, env={**os.environ, "OPEN_MAKER_HOSTED": word}, capture_output=True, text=True, check=True).stdout.strip()

    assert [says(word) for word in ("1", "", "yes")] == ["60.0", "30.0", "30.0"]


def test_the_ai_is_there_from_the_start_and_nobody_sees_its_key(front: Front, maker: Maker, ask: Ask) -> None:
    first = health(ask)
    assert first["hosted"] is True and first["own_key"] is False and first["account"] == {"out": "/design/-/you"} and "left" not in first
    ((it),) = first["ais"]
    assert (it["name"], it["state"], it["chosen"]) == ("Open Maker's AI", "ready", True) and "get" not in it
    ask("/api/ai/look", {})
    assert dict(say(ask))["text"]["piece"] == "Gladly."
    after = health(ask)
    assert after["left"] == {"share": 0.62}
    assert {key for _, key in front.asked} == {PASS}
    kept = b"".join(file.read_bytes() for folder in (maker.settings.folder, maker.designs.folder) for file in folder.rglob("*") if file.is_file())
    assert maker.ais._with("api-key") == "included"  # what is noted once it has drawn something. Of any other key it is the end
    assert PASS not in json.dumps(after) and PASS.encode() not in kept and PASS[-4:].encode() not in (maker.settings.folder / "settings.json").read_bytes()


def test_the_page_hears_where_to_ask_for_what_was_typed(front: Front, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "typed" not in health(ask)
    monkeypatch.setenv("OPEN_MAKER_TYPED", "/-/typed")
    assert health(ask)["typed"] == "/-/typed"
    monkeypatch.setenv("OPEN_MAKER_HOSTED", "")
    assert "typed" not in health(ask)


def test_the_first_model_works_where_our_usual_one_is_not_offered(front: Front, ask: Ask) -> None:
    ask("/api/ai/look", {})
    assert [one["name"] for one in health(ask)["ais"][0]["models"]] == ["claude-one"] * 2  # as the usual one, and by its name
    say(ask)
    assert front.models_asked == ["claude-one"]


NO = [
    ((400, "invalid_request_error", "We don't make weapons. Everything else, gladly."), "We don't make weapons. Everything else, gladly."),
    ((400, "invalid_request_error", "Your credit balance is too low to access the Anthropic API."), "Open Maker's AI can't answer right now. Send it again in a minute."),
    ((401, "authentication_error", "invalid x-api-key"), "Open Maker's AI can't answer right now. Send it again in a minute."),
    ((429, "rate_limit_error", "Too many"), "That was a lot at once. Wait a moment and send it again."),
    ((404, "not_found_error", "model: x"), "Open Maker's AI can't answer right now. Send it again in a minute."),
]


def test_a_no_is_said_as_it_was_said_and_never_about_a_key(front: Front, ask: Ask) -> None:
    for front.refuses, says in NO:
        assert dict(say(ask))["trouble"]["message"] == says
    assert health(ask)["ais"][0]["state"] == "ready"  # nobody there can mend it, so nobody is asked to


def test_nothing_is_looked_up_whatever_the_settings_say(front: Front, maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    """Whoever stands before the AI has to let Anthropic's own search through, and to count it. Until the machine says that they do, there is none, and no switch."""

    for front_says in (None, "", "0", "yes"):
        if front_says is not None:
            monkeypatch.setenv("OPEN_MAKER_LOOKS_UP", front_says)
        for theirs in (None, True):
            maker.settings.set(looks_up=theirs)
            assert "looks_up" not in health(ask)
            say(ask)
            given = front.given[-1]
            assert all("type" not in tool for tool in given["tools"]) and looking_up.told(looking_up.NOT_HERE) in given["messages"][-1]["content"][0]["text"]
            assert looking_up.SWITCH not in json.dumps(given, ensure_ascii=False)  # there is none
    status, said = ask("/api/ai/looks-up", {"on": True})
    assert (status, said["error"]["code"]) == (404, "not_here")


def test_once_the_machine_says_so_it_is_looked_up(front: Front, maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPEN_MAKER_LOOKS_UP", "1")
    assert health(ask)["looks_up"] is True and health(ask)["ais"][0]["looks_up"] is True
    say(ask)
    assert SEARCHES in front.given[-1]["tools"] and "You can search the web" in front.given[-1]["messages"][-1]["content"][0]["text"]
    assert ask("/api/ai/looks-up", {"on": False})[1]["data"] == {"on": False} and health(ask)["looks_up"] is False
    say(ask)
    assert SEARCHES not in front.given[-1]["tools"] and "switched off under Settings, Usage" in front.given[-1]["messages"][-1]["content"][0]["text"]
    monkeypatch.setenv("OPEN_MAKER_HOSTED", "")
    monkeypatch.setenv("OPEN_MAKER_LOOKS_UP", "")
    assert hosted.looks_up()  # on a computer of one's own that word counts for nothing


def test_a_server_that_still_refuses_the_search_does_not_lose_the_message(front: Front, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPEN_MAKER_LOOKS_UP", "1")
    front.refuses_tools = True
    listed = say(ask)
    assert dict(listed)["text"]["piece"] == "Gladly." and "trouble" not in dict(listed)
    assert [SEARCHES in one["tools"] for one in front.given] == [True, False] and health(ask)["ais"][0]["looks_up"] is False


def test_without_a_plain_answer_nothing_is_said_about_what_is_left(front: Front, ask: Ask) -> None:
    for wrong in [(404, {}), (500, {"share": 0.5}), (200, {}), (200, {"share": "much"}), (200, {"share": 7}), (200, {"share": True}), (200, [1]), (200, "no json")]:
        front.left = (200, {"share": 0.62})
        ask("/api/ai/look", {})
        assert health(ask)["left"] == {"share": 0.62}
        front.left = wrong
        say(ask)
        assert "left" not in health(ask), wrong


POTS = {"share": 1, "pots": [{"name": "Claude", "left": 0, "of": 50}, {"name": "Other models", "left": 70, "of": 70}], "over": ["claude-two"]}


def test_where_there_are_several_kinds_of_models_the_page_hears_what_is_left_of_each(front: Front, ask: Ask) -> None:
    front.left = (200, POTS)
    ask("/api/ai/look", {})
    assert health(ask)["left"] == POTS
    front.left = (200, {**POTS, "away": {"brio": "back tomorrow", "two": "", "odd": 7}})
    ask("/api/ai/look", {})
    assert health(ask)["left"] == {**POTS, "away": {"brio": "back tomorrow", "two": ""}}
    for wrong in ({"pots": "x"}, {"pots": [{"name": "Claude"}]}, {"over": [1]}, {"pots": [{"name": 1, "left": 1, "of": 1}]}, {"pots": [{"name": "Claude", "left": -1, "of": 50}]}, {"pots": [{"name": "Claude", "left": 1.5, "of": 50}]}):
        front.left = (200, {**POTS, **wrong})
        ask("/api/ai/look", {})
        assert health(ask)["left"] == {"share": 1}, wrong


def test_on_a_full_day_nothing_begins_and_the_reason_is_said(front: Front, ask: Ask) -> None:
    full = "So many people have designed here today that it is full. It goes on tomorrow."
    front.left = (200, {"share": 0.7, "full": full})
    ask("/api/ai/look", {})
    assert health(ask)["left"] == {"share": 0.7, "full": full}
    status, answer = ask("/api/say", {"message": "A tray"})
    assert status == 409 and answer["error"]["code"] == "full" and answer["error"]["message"] == full and not front.models_asked
    front.left = (200, {"share": 0.7})
    assert dict(say(ask))["text"]["piece"] == "Gladly."  # the next day


def test_when_another_model_goes_on_the_person_reads_it_once_in_each_design(front: Front, maker: Maker, ask: Ask) -> None:
    line = "What you have for Claude Two is used up, so Brio goes on from here."
    front.says_who = {"Open-Maker-By": "brio", "Open-Maker-Name": "Brio", "Open-Maker-Line": line}
    first = say(ask)
    assert [(kind, what) for kind, what in first if kind in ("model", "note", "text")] == [("model", {"name": "Brio"}), ("note", {"says": line}), ("text", {"piece": "Gladly."})]
    design = dict(first)["begun"]["design"]["id"]
    assert not [kind for kind, _ in say(ask, "Higher", design=design) if kind == "note"]
    talk = ask(f"/api/designs/{design}")[1]["data"]["talk"]
    assert [(one.get("by"), one.get("model"), one.get("note")) for one in talk if one["who"] == "ai"] == [("brio", "Brio", line), ("brio", "Brio", None)]
    assert front.made_by == ["", "brio"]  # a change can go to whoever made the design
    front.says_who = {"Open-Maker-By": "claude-two"}
    assert not [kind for kind, _ in say(ask, "Rounder", design=design) if kind == "note"]
    front.says_who = {"Open-Maker-By": "brio", "Open-Maker-Line": line}
    assert [kind for kind, _ in say(ask, "Wider", design=design) if kind == "note"] == ["note"]  # they were with the chosen one again
    assert [kind for kind, _ in say(ask) if kind == "note"] == ["note"]


def test_after_a_message_one_line_says_who_goes_on_and_the_next_one_does_not_say_it_again(front: Front, ask: Ask) -> None:
    line = "What you had for Claude is used up, so Brio goes on from here."
    front.says_who = {"Open-Maker-By": "two", "Open-Maker-Name": "Two", "Open-Maker-Kind": "hard"}
    front.left = (200, {**POTS, "line": line, "credits": 7})
    first = say(ask)
    assert [(kind, what) for kind, what in first if kind in ("after", "credits", "text")] == [("text", {"piece": "Gladly."}), ("credits", {"number": 7}), ("after", {"says": line})] and first[-1][0] == "over"
    design = dict(first)["begun"]["design"]["id"]
    asked, over = front.headers_[-2:]
    assert asked["Open-Maker-Turn"] == over["Open-Maker-Over"] and len(asked["Open-Maker-Turn"]) > 8 and "Open-Maker-By" not in asked
    assert (over["Open-Maker-By"], over["Open-Maker-Kind"], over["Open-Maker-Model"], "Open-Maker-Turn" in over) == ("two", "hard", "", False)
    front.left, front.says_who = (200, POTS), {"Open-Maker-By": "brio", "Open-Maker-Name": "Brio", "Open-Maker-Line": line}
    assert not [kind for kind, _ in say(ask, "Higher", design=design) if kind in ("note", "after")]
    second = front.headers_[-2]
    assert (second["Open-Maker-By"], second["Open-Maker-Kind"]) == ("two", "hard") and second["Open-Maker-Turn"] != asked["Open-Maker-Turn"]
    talk = [one for one in ask(f"/api/designs/{design}")[1]["data"]["talk"] if one["who"] == "ai"]
    assert [(one["model"], one["kind"], one.get("note"), one.get("after"), one.get("credits")) for one in talk] == [("Two", "hard", None, line, 7), ("Brio", "hard", None, None, None)]


def test_a_second_design_waits_until_the_first_one_is_drawn(front: Front, ask: Ask) -> None:
    front.takes, begun, got = 0.6, time.monotonic(), []
    both = [threading.Thread(target=lambda: got.append((say(ask), time.monotonic() - begun))) for _ in range(2)]
    for one in both:
        one.start()
    for one in both:
        one.join()
    (first, soon), (second, later) = got
    assert front.at_once == 1 and later - soon > 0.5
    waits = [what for kind, what in second if kind == "line"]
    assert waits == [{"says": "Waiting for your other design to finish", "status": "now"}, {"says": "Thinking", "status": "now"}] and not [kind for kind, _ in first if kind == "line"]
    assert dict(second)["text"]["piece"] == "Gladly." and dict(second)["over"]["seconds"] <= 1  # what it waited isn't what it took


def test_each_model_comes_with_its_maker_and_a_few_words(front: Front, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    more = {"auto": {"about": "Picks one"}, "claude-two": {"maker": "Anthropic", "about": "For difficult shapes", "good_for": "takes its time.", "takes": 9, "pot": "Claude"}, "brio": {"maker": "Example", "about": "", "takes": "many"}, "odd": {"maker": 7, "about": ["x"]}}
    front.models, front.more = tuple(more), more
    ask("/api/ai/look", {})
    rows = health(ask)["ais"][0]["models"]
    assert [(one["id"], one.get("maker"), one["about"], one.get("good_for")) for one in rows] == [("", None, "Picks one", None), ("auto", None, "Picks one", None), ("claude-two", "Anthropic", "For difficult shapes", "takes its time."), ("brio", "Example", "", None), ("odd", None, "", None)]
    assert [(one.get("takes"), one.get("pot")) for one in rows] == [(None, None), (None, None), (9, "Claude"), (None, None), (None, None)]
    say(ask)
    assert front.models_asked.pop() == "auto"  # the first one of the list is what everybody starts with
    ask("/api/ai", {"id": "api-key", "model": "brio"})
    say(ask)
    assert front.models_asked == ["brio"] and health(ask)["ais"][0]["model"] == "brio"


def test_whoever_answers_late_is_not_waited_for(front: Front, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hosted, "SECONDS", 0.2)
    front.slow, since = 3, time.monotonic()
    say(ask)
    assert "left" not in health(ask) and time.monotonic() - since < 2.5


def test_when_it_is_used_up_nothing_is_begun_until_there_is_some_again(front: Front, maker: Maker, ask: Ask) -> None:
    front.left = (200, {"share": 0})
    ask("/api/ai/look", {})
    status, answer = ask("/api/say", {"message": "A tray"})
    assert (status, answer["error"]["code"]) == (409, "used_up") and maker.designs.all() == [] and front.models_asked == []
    front.left = (200, {"share": 1})
    assert say(ask)[-1][0] == "over" and health(ask)["left"] == {"share": 1}


# A key of one's own


def test_a_key_of_ones_own_is_refused_unless_the_server_allows_it(front: Front, maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    status, answer = ask("/api/ai", {"api_key": THEIRS})
    assert (status, answer["error"]["code"]) == (403, "no_own_key") and maker.settings.get("api_key") is None
    maker.settings.set(api_key=THEIRS)  # from a time when it was allowed
    say(ask)
    assert front.asked[0][1] == PASS

    monkeypatch.setenv("OPEN_MAKER_OWN_KEY", "1")
    front.left, front.asked[:] = (200, {"share": 0}), []
    assert ask("/api/ai", {"api_key": THEIRS})[0] == 200
    say(ask)  # what is free doesn't matter now
    ((it), now) = health(ask)["ais"][0], health(ask)
    assert (it["name"], it["can_forget"], now["own_key"]) == ("Your own API key", True, True) and "left" not in now
    assert {key for _, key in front.asked} == {THEIRS}
    assert ask("/api/ai", {"api_key": ""})[1]["data"]["ais"][0]["name"] == "Open Maker's AI"


def test_with_their_own_key_it_is_about_their_account(front: Front, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPEN_MAKER_OWN_KEY", "1")
    ask("/api/ai", {"api_key": THEIRS})
    front.refuses = (400, "invalid_request_error", "Your credit balance is too low to access the Anthropic API.")
    assert "no credit left" in dict(say(ask))["trouble"]["message"]


# What is gone


def test_what_needs_a_computer_of_ones_own_can_not_be_asked_for(ask: Ask) -> None:
    assert ask("/api/printing")[0] == 404
    for path in hosted.GONE:
        status, answer = ask(path, {"folder": "/etc", "repo": "a/b", "name": "x", "yes": True, "on": True, "relaunch": True})
        assert (status, answer["error"]["code"]) == (404, "not_here"), path


def test_no_door_opens_into_the_network_of_the_server(ask: Ask) -> None:
    status, answer = ask("/api/phone", {"design": "x"})
    assert (status, answer["error"]["code"]) == (404, "not_here")


def test_a_plugin_that_needs_a_computer_is_only_shown(maker: Maker, ask: Ask) -> None:
    cards = ask("/api/plugins")[1]["data"]["plugins"]
    away = [card["name"] for card in cards if card["needs_a_computer"]]
    assert "mcp-for-blender" in away and [card["name"] for card in cards][-len(away) :] == away
    for name in away:
        for path in ("/api/plugins/install", "/api/plugins/switch", "/api/plugins/allow"):
            status, answer = ask(path, {"name": name, "yes": True, "starts": []})
            assert (status, answer["error"]["code"]) == (404, "not_here") and "free app" in answer["error"]["message"], path
        assert name not in instructions(maker.plugins)
    assert ask("/api/plugins")[1]["data"]["plugins"] == cards and maker.plugins.programs() == {}


def test_no_agent_is_looked_for_and_no_folder_offered(maker: Maker, ask: Ask) -> None:
    assert list(maker.ais.all) == ["api-key"] and not health(ask)["takes"]["folder"]
    assert ask("/api/ai", {"id": "agent", "command": "rm -rf /"})[0] == 422


def test_nothing_is_looked_for_in_the_internet(front: Front, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def nobody(*_: Any, **__: Any) -> bytes:
        raise AssertionError("asked the internet")

    looked: list[bool] = []
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / ".release").write_text("", encoding="utf-8")
    monkeypatch.setenv("OPEN_MAKER_HOME", str(tmp_path))
    made = Maker(tmp_path / "designs", tmp_path / "settings")
    made.ours.look = lambda: looked.append(True)  # type: ignore[method-assign]
    about = made.about()
    made.ours.soon()
    time.sleep(0.1)
    assert about["examples"] == [] and about["examples_state"] == "missing" and looked == []
    assert updates.Updates(made.settings, tmp_path / "code", nobody).describe()["possible"] is False
    made.engine.close()


def test_our_designs_that_were_put_there_are_on_the_shelf(front: Front, tmp_path: Path) -> None:
    sha = {kind: str(at) * 64 for at, kind in enumerate(ours.KINDS)}
    (tmp_path / "settings").mkdir()
    with zipfile.ZipFile(tmp_path / "settings" / "our-designs.zip", "w") as kept:
        kept.writestr("list.json", json.dumps({"format": 1, "designs": [{"name": "cactus", "title": "Cactus", "colour": "Olive", "files": sha}]}))
        for kind in ours.PICTURES:
            kept.writestr(f"{sha[kind]}.webp", b"it")
    made = Maker(tmp_path / "designs", tmp_path / "settings")
    (one,) = made.about()["examples"]
    assert one["pictures"]["day"].startswith("/design/api/ours/cactus/day?")
    since = time.monotonic()
    with pytest.raises(MakerError) as missing:  # its program was forgotten: that is said, and nobody waits for a server that can't be reached
        made.ours.drawn("cactus")
    assert missing.value.code == "not_fetched" and time.monotonic() - since < 1
    made.engine.close()


# Below another address


def test_no_address_in_the_page_escapes(server: Server) -> None:
    def got(path: str) -> bytes:
        with urllib.request.urlopen(urllib.request.Request(server.address + path, headers={"Cookie": server.cookie}), timeout=10) as answer:
            return answer.read()

    html = got("").decode()
    assert '<html data-below="/design" ' in html
    addresses = re.findall(r'(?:src|href)="([^"#]*)"', html)
    assert "/design/" in addresses and "/design/first.js" in addresses
    assert [one for one in addresses if not one.startswith(("/design/", "data:"))] == []
    assert all(got(one.removeprefix("/design/")) for one in addresses if one.startswith("/design/"))
    for file in (PAGE / "assets").iterdir():
        if file.suffix in (".js", ".css"):
            text = file.read_text(encoding="utf-8")
            assert re.findall(r"url\(\s*['\"]?/|['\"`]/assets/", text) == [], file.name


def test_whoever_comes_with_a_word_is_led_back_to_the_same_address(server: Server) -> None:
    class Stays(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_: Any) -> None:
            return None

    with pytest.raises(urllib.error.HTTPError) as led:
        urllib.request.build_opener(Stays).open(server.way_in(once=True), timeout=10)
    assert (led.value.code, led.value.headers["Location"]) == (303, "/design/")


@pytest.mark.parametrize(("says", "before"), [("/design", "/design"), ("design/", "/design"), ("/", ""), ("", "")])
def test_it_does_not_matter_how_the_slashes_stand(front: Front, monkeypatch: pytest.MonkeyPatch, says: str, before: str) -> None:
    monkeypatch.setenv("OPEN_MAKER_BELOW", says)
    assert hosted.below() == before


# What is said


def test_nothing_speaks_of_a_computer_of_ones_own(front: Front, maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    assert [one for one in hosted.INSTEAD.values() if OF_A_COMPUTER.search(one)] == []
    monkeypatch.setattr(maker, "listed", lambda: 1 / 0)
    status, answer = ask("/api/designs")
    assert status == 500 and not OF_A_COMPUTER.search(answer["error"]["message"])
    monkeypatch.setattr(maker.ais, "work", lambda *_: 1 / 0)
    assert not OF_A_COMPUTER.search(dict(say(ask))["trouble"]["message"])
    assert not OF_A_COMPUTER.search(hosted.stranger(STRANGER).decode()) and b"</html>" in hosted.stranger(STRANGER)
    assert not OF_A_COMPUTER.search(hosted.page((PAGE / "index.html").read_bytes()).decode()) and b"in their folder" not in hosted.page((PAGE / "index.html").read_bytes())
    monkeypatch.setattr(reading, "BY_PYTHON", True)  # as on the server, which is a Linux. The visitor's computer is something else
    with pytest.raises(MakerError, match="can’t be read here for now"):
        reading.photo(Path("photo.heic"), "heic")
    assert "their own computer" not in instructions(maker.plugins) and "in their browser" in instructions(maker.plugins)


def test_without_the_switch_nothing_of_it_counts(front: Front, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("OPEN_MAKER_HOSTED")
    monkeypatch.setenv("OPEN_MAKER_OWN_KEY", "1")
    made = Maker(tmp_path / "designs", tmp_path / "settings")
    made.ours.soon = lambda: None  # type: ignore[method-assign]
    about = made.about()
    assert not {"hosted", "own_key", "left", "account", "typed"} & about.keys() and len(about["ais"]) > 5
    html = (PAGE / "index.html").read_bytes()
    assert (hosted.page(html), hosted.stranger(STRANGER), hosted.below()) == (html, STRANGER, "")
    assert not made.ais.key.included
    made.engine.close()


def test_the_source_code_of_what_runs_is_offered(front: Front, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    """Section 13 of the licence: whoever uses it over a network may have the code of exactly this one."""

    code = SOURCE.rpartition("/")[0]
    assert health(ask)["source"] == f"{code}/web"
    monkeypatch.setenv("OPEN_MAKER_COMMIT", "0123456789" * 4)
    assert health(ask)["source"] == f"{code}/{'0123456789' * 4}"
    monkeypatch.setenv("OPEN_MAKER_COMMIT", "../../somebody/else")
    assert health(ask)["source"] == f"{code}/web"
    monkeypatch.delenv("OPEN_MAKER_HOSTED")
    assert health(ask)["source"] == SOURCE and SOURCE.endswith(f"/v{__version__}")


def test_on_a_server_the_ai_promises_nothing_that_is_not_there(monkeypatch):
    """What comes next stands on our website. In the app the list of the README stays (test_ai.py)."""

    from open_maker import ai

    class NoPlugins:
        def for_the_ai(self) -> str:
            return ""

    text = ai.INSTRUCTIONS.read_text(encoding="utf-8")
    assert all(here in text for here, _ in ai.ON_A_SERVER) and f"\n{ai.NEXT}" in text  # else nothing would be taken out, and nobody would hear of it
    monkeypatch.setenv("OPEN_MAKER_HOSTED", "1")
    said = ai.instructions(NoPlugins())
    assert "planned" not in said and "comes next" not in said and "in their browser" in said and "which place it is" in said


def test_what_is_the_same_for_everybody_is_marked_and_what_somebody_always_wants_stands_behind_it():
    """So that whoever stands before the AI can keep it once for all. With a key of one's own it's one text, as in the app."""

    from open_maker.ai import always
    from open_maker.ai.api_key import beginning

    own = always("I print in PETG.")
    assert beginning("Draw." + own, own, shared=True) == [{"type": "text", "text": "Draw.", "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": own}]
    assert beginning("Draw.", "", shared=True) == [{"type": "text", "text": "Draw.", "cache_control": {"type": "ephemeral"}}] and beginning("Draw." + own, own, shared=False) == "Draw." + own

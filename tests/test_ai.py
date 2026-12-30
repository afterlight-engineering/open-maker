"""A message to each of the three AIs, from the page to the drawing. Stand-ins speak the real protocols."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import shlex
import struct
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import PLAIN_PATH, TRAY, Ask, a_program, draws, events

from open_maker.ai import INSTRUCTIONS, instructions, programs
from open_maker.ai import agent as an_agent
from open_maker.ai.agent import AcpAgent, OwnAgent, _ours_by_input
from open_maker.ai.claude_code import ClaudeCode, SignedOut
from open_maker.ai.known import Known, agents
from open_maker.ai.models import How, from_agent, from_anthropic, from_claude_code, from_codex, usual_level
from open_maker.engine.native import Native
from open_maker.server import Maker
from open_maker.settings import Settings
from open_maker.system import runs
from open_maker.turn import TOOLS, Turn
from open_maker.words import line_by_line, seen, whole

ROOT = Path(__file__).parent.parent
STANDINS = Path(__file__).with_name("standins")


def heard(said: tuple[int, Any]) -> tuple[str, list[tuple[str, dict]]]:
    status, stream = said
    assert status == 200, stream
    listed = events(stream)
    assert listed[0][0] == "begun" and listed[-1][0] == "over"
    return "".join(what["piece"] for kind, what in listed if kind == "text").strip(), listed


def only(kind: str, listed: list[tuple[str, dict]]) -> list[dict]:
    return [what for one, what in listed if one == kind]


# Claude Code


def standing_in(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A program of this name on the computer. What it was told stands in the file that comes back."""

    program = tmp_path / "bin" / name
    program.parent.mkdir(exist_ok=True)
    a_program(program, (STANDINS / name).read_text(encoding="utf-8").removeprefix("#!PYTHON\n"))
    monkeypatch.setenv("PATH", f"{program.parent}{os.pathsep}{PLAIN_PATH}")
    monkeypatch.setenv("STANDIN_NOTES", str(tmp_path / f"notes-{name}"))
    monkeypatch.setenv("STANDIN_PROGRAM", TRAY)
    return tmp_path / f"notes-{name}"


@pytest.fixture
def claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ask: Ask) -> Path:
    noted = standing_in("claude", tmp_path, monkeypatch)
    assert ask("/api/ai", {"id": "claude-code"})[0] == 200
    return noted


def notes(file: Path) -> list[dict]:
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]


@draws
def test_claude_code_designs_and_goes_on_with_the_same_conversation(ask: Ask, claude: Path, maker: Maker) -> None:
    text, listed = heard(ask("/api/say", {"message": "A tray for my desk"}))
    assert text == "Here it is. 13 tools, image/png, 5 checks."
    drawn = only("version", listed)[0]
    assert drawn["design"]["title"] == "Desk tray" and drawn["version"]["size_mm"] == [40, 20, 10]

    text, listed = heard(ask("/api/say", {"message": "Another one", "design": drawn["design"]["id"], "shown": 1}))
    assert only("version", listed)[0]["version"]["number"] == 2 and only("version", listed)[0]["design"]["title"] == "Desk tray"
    first, second = notes(claude)
    assert "--resume" not in first["options"] and second["options"]["--resume"] == "1f0e8a52-6c1d-4b7e-9a35-0d2c4e6f8a10"
    assert "The person sees version 1" in second["message"][0]["text"] and "```python" not in second["message"][0]["text"]
    talk = maker.designs.talk(maker.designs.open(drawn["design"]["id"]))
    assert [one["who"] for one in talk] == ["you", "ai", "you", "ai"] and talk[1]["versions"] == [1]


@draws
@pytest.mark.parametrize("written", ["--version", "--settings={}", "-c", "talk-1", "1f0e8a52-6c1d-4b7e-9a35-0d2c4e6f8a10 --version", "1f0e8a52-6c1d-4b7e-9a35-0d2c4e6f8a10\n"])
def test_a_design_hands_claude_code_the_number_of_a_conversation_and_nothing_else(ask: Ask, claude: Path, maker: Maker, written: str) -> None:
    """The file may be from a stranger, and what stands there would be read as an option."""

    _, listed = heard(ask("/api/say", {"message": "A tray"}))
    design = maker.designs.open(only("version", listed)[0]["design"]["id"])
    maker.designs.goes_on(design, "claude-code", written)
    heard(ask("/api/say", {"message": "Another one", "design": design.id, "shown": 1}))
    first, second = notes(claude)
    assert second["options"].keys() == first["options"].keys() and written not in second["options"].values()
    assert "```python" in second["message"][0]["text"]  # it begins anew, and is told everything


@draws
def test_only_the_number_of_a_conversation_is_read_from_the_file_of_a_design(ask: Ask, claude: Path, maker: Maker) -> None:
    _, listed = heard(ask("/api/say", {"message": "A tray"}))
    design = maker.designs.open(only("version", listed)[0]["design"]["id"])
    file, number = design.folder / "design.json", "1f0e8a52-6c1d-4b7e-9a35-0d2c4e6f8a10"
    for written, read in ((number, {"claude-code": number}), ("--version", {}), (f"{number}\n", {}), (f"{number} -c", {}), ("A title", {}), ("", {}), (7, {}), (None, {}), ([number], {}), ({"--settings": "{}"}, {})):
        file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "sessions": {"claude-code": written}}), encoding="utf-8")
        assert maker.designs._load(design.id, design.folder).sessions == read


@draws
def test_claude_code_is_started_the_way_its_makers_allow(ask: Ask, claude: Path, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "their-own")
    heard(ask("/api/say", {"message": "A tray"}))
    (run,) = notes(claude)
    assert run["key"] == "their-own"  # no way of signing in is taken away
    assert run["options"]["--tools"] == "WebSearch,WebFetch" and "--strict-mcp-config" in run["options"]  # these two ask here first (test_looking_up.py), and there is none for files or programs
    assert run["options"]["--permission-mode"] == "dontAsk"
    assert not [option for option in run["options"] if "skip-permissions" in option or "bypass" in option]
    assert set(run["options"]["--allowedTools"].split(",")) == {f"mcp__maker__{name}" for name in ("ask", "draw", "resize", "look", "check", "read_plugin", "list_files", "read_file", "filaments", "printer", "prepare", "in_use", "steps")}
    assert Path(run["cwd"]).resolve() == (maker.settings.folder / "work").resolve()
    assert run["told"].startswith(INSTRUCTIONS.read_text(encoding="utf-8"))
    assert not list(maker.settings.folder.glob("tools-*")) and not list(maker.settings.folder.glob("told-*"))


@draws
def test_a_spot_and_a_picture_reach_the_ai(ask: Ask, claude: Path, maker: Maker) -> None:
    _, listed = heard(ask("/api/say", {"message": "A tray"}))
    design = only("version", listed)[0]["design"]["id"]
    taken = png(30, comment=b"taken at home")
    card = maker.brought.take_in("desk.png", str(len(taken)), io.BytesIO(taken))["file"]
    spot = {"min": [-20, -10, 5], "max": [-10, 10, 10], "facing": "left"}
    heard(ask("/api/say", {"message": "Rounder here", "design": design, "shown": 1, "spot": spot, "files": [card["id"]]}))
    told = notes(claude)[-1]["message"]
    pictures = [base64.b64decode(part["source"]["data"]) for part in told if part["type"] == "image"]
    assert len(pictures) == 2 and all(picture.startswith(b"\x89PNG") for picture in pictures)
    assert b"taken at home" not in pictures[0]  # only the picture goes on, not what the camera wrote beside it
    words = " ".join(part["text"] for part in told if part["type"] == "text")
    assert "x from -20 to -10" in words and "Its surface faces left" in words and words.endswith("Rounder here")


def png(size: int, comment: bytes) -> bytes:
    def part(kind: bytes, inside: bytes) -> bytes:
        return struct.pack(">I", len(inside)) + kind + inside + struct.pack(">I", zlib.crc32(kind + inside))

    rows = (b"\0" + b"\x80" * size * 3) * size
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + part(b"tEXt", b"Comment\0" + comment) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


@draws
def test_a_conversation_that_is_gone_begins_anew(ask: Ask, claude: Path, maker: Maker) -> None:
    _, listed = heard(ask("/api/say", {"message": "A tray"}))
    design = maker.designs.open(only("version", listed)[0]["design"]["id"])
    maker.designs.goes_on(design, "claude-code", "7b9d3c44-2e5f-4a61-8c07-5a1b3d5f7e92")
    text, _ = heard(ask("/api/say", {"message": "Wider", "design": design.id}))
    assert text.startswith("Here it is")
    assert "```python" in notes(claude)[-1]["message"][0]["text"]  # it is told the program, and what was said
    assert "Person: A tray" in notes(claude)[-1]["message"][0]["text"]


@draws
@pytest.mark.parametrize("message", ["signed out", "login ran out"])
def test_a_sign_in_that_comes_from_the_persons_settings_is_found(ask: Ask, claude: Path, message: str) -> None:
    assert "Claude Code settings" not in state(ask, "claude-code")["says"]
    text, listed = heard(ask("/api/say", {"message": message}))
    assert ["may be charged" in one["says"] for one in only("line", listed)].count(True) == 1  # the chat says it, when it happens
    _, again = heard(ask("/api/say", {"message": "Wider"}))
    assert not ["may be charged" in one["says"] for one in only("line", again) if "may be charged" in one["says"]]  # and once is enough
    assert notes(claude).pop()["options"]["--setting-sources"] == "user"
    assert text.startswith("Here it is")
    assert [run["options"]["--setting-sources"] for run in notes(claude)] == ["", "user", "user"]  # never those of a folder, which could lead the sign-in to another address
    assert json.loads(notes(claude)[1]["options"]["--settings"]) == {"disableAllHooks": True}
    assert "signs in with your Claude Code settings" in state(ask, "claude-code")["says"]  # whose account it uses


@draws
def test_after_a_sign_in_from_the_persons_settings_the_models_come_from_them_too(ask: Ask, claude: Path, maker: Maker) -> None:
    heard(ask("/api/say", {"message": "signed out"}))
    maker.ais._asked.clear()
    assert [one["id"] for one in told(ask, "claude-code")["models"]] == ["", "big"]  # the settings allow fewer, as availableModels does
    its = maker.ais.all["claude-code"]
    again = ClaudeCode(its.known, Settings(maker.settings.folder), its.plugins, its.door)  # the next start of Open Maker finds it out anew
    assert [one["id"] for one in again.models()] == ["", "big", "small-1"]


def test_two_designs_that_find_out_at_once_both_go_on(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    its, tries = maker.ais.all["claude-code"], []

    def run(turn: Any, session: Any, how: Any, theirs: bool, asks: bool) -> str:
        tries.append(theirs)
        if not theirs:
            its.with_settings = True  # another design has just found out the same
            raise SignedOut("Not logged in")
        return "done"

    monkeypatch.setattr(its, "_run", run)
    its.work(SimpleNamespace(stopped=False, session=lambda _: None, line=lambda *_: None), How())
    assert tries == [False, True] and its.with_settings


def test_what_claude_code_says_reaches_the_person(ask: Ask, claude: Path) -> None:
    _, listed = heard(ask("/api/say", {"message": "signed out for good"}))
    assert "is not signed in" in only("trouble", listed)[0]["message"]
    assert "Not logged in · Please run /login" in only("trouble", listed)[0]["message"]  # what it said with the person's settings too
    _, listed = heard(ask("/api/say", {"message": "limit"}))
    assert "resets 5pm" in only("trouble", listed)[0]["message"]


def test_an_answer_ends_what_went_wrong_before_but_only_a_drawing_says_that_it_works(ask: Ask, claude: Path, maker: Maker) -> None:
    maker.ais._keep("claude-code", {"with": "", "failed": "Claude Code stopped. It says: something from before"})
    assert state(ask, "claude-code")["state"] == "failed"
    heard(ask("/api/say", {"message": "ask me"}))  # a question back, and nothing drawn
    assert state(ask, "claude-code")["state"] == "untested"


def test_after_a_question_nothing_is_drawn(ask: Ask, claude: Path) -> None:
    text, listed = heard(ask("/api/say", {"message": "ask me"}))
    assert only("questions", listed)[0]["questions"][0]["question"] == "How thick is your desk?"
    assert text == "" and not only("version", listed)


def test_what_is_asked_together_with_a_failed_drawing_is_no_failure_of_its_own(maker: Maker) -> None:
    """Some AIs call draw, look and check in one go. When the drawing failed, that was three failures, and after the second one they had to give up."""

    turn = Turn(maker.engine, maker.designs, maker.designs.new("A vase"), maker.plugins, "A vase", None)
    for _ in range(2):
        assert turn.use("draw", {"title": "A vase", "program": "no program", "change": "x"}).failed
        assert [turn.use(one, {}).text for one in ("look", "check")] == ["Nothing has been drawn yet. Use draw first."] * 2
    assert turn.failures == 2 and not turn.over
    assert [line["says"] for line in turn.lines if "Nothing has been drawn" in line["says"]] == []


def test_after_four_failures_it_has_to_stop(ask: Ask, claude: Path) -> None:
    text, listed = heard(ask("/api/say", {"message": "break it"}))
    assert text.startswith("Not done: four attempts in a row failed")
    assert len([line for line in only("line", listed) if line["status"] == "failed"]) == 4


def test_a_drawing_that_takes_too_long_has_to_get_plain_and_then_it_ends(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nobody waits for many minutes and gets nothing."""

    from open_maker import turn as turns
    from open_maker.engine.box import OutOfTime

    def slow(*_: object) -> None:
        raise OutOfTime

    monkeypatch.setattr(maker.engine, "draw", slow)
    turn = turns.Turn(maker.engine, maker.designs, maker.designs.new("One"), maker.plugins, "make a 3d model")
    said = [turn.use("draw", {"program": "x"}) for _ in range(4)]
    assert all(one.failed for one in said) and "clearly simpler" in said[0].text and "last attempt" not in said[0].text
    assert "last attempt" in said[1].text and turn.over and said[3].text == turn.over and "can't be drawn here" in turn.over
    assert [one["says"] for one in turn.lines] == ["That was too much for one drawing. Making it simpler"] * 3  # nobody reads about seconds and busy computers

    later = turns.Turn(maker.engine, maker.designs, maker.designs.new("One more"), maker.plugins, "make a 3d model")
    later.use("draw", {"program": "x"})
    later._begun -= turns.HURRIES
    assert later.use("draw", {"program": "x"}).text.startswith("Not done: this message has taken long enough") and later.over
    honest = turns.Turn(maker.engine, maker.designs, maker.designs.new("A large one"), maker.plugins, "A house")
    honest._begun -= 2 * turns.HURRIES
    assert "clearly simpler" in honest.use("draw", {"program": "x"}).text  # whoever only thinks for long isn't stopped



@draws
def test_the_last_attempt_is_for_a_plain_one_and_it_counts(maker: Maker) -> None:
    turn = Turn(maker.engine, maker.designs, maker.designs.new("Stand"), maker.plugins, "A stand with my name")
    says = [turn.use("draw", {"title": "Stand", "program": "PARAMS = 1", "change": "x"}).text for _ in range(3)]
    assert "plainest" in says[2] and "plainest" not in says[1]
    last = turn.use("draw", {"title": "Stand", "program": TRAY, "change": "Without the name"})
    assert not last.failed and turn.made == [1] and turn.over is None


def test_stop_ends_the_program(ask: Ask, claude: Path, maker: Maker) -> None:
    said: list[Any] = []
    talking = threading.Thread(target=lambda: said.append(ask("/api/say", {"message": "wait"})))
    begun = time.monotonic()
    talking.start()
    while not maker.turns or not next(iter(maker.turns.values())).said:
        time.sleep(0.05)
        assert time.monotonic() - begun < 20
    (design,) = maker.turns
    assert ask("/api/say", {"message": "Two at once", "design": design})[0] == 409
    assert ask("/api/stop", {"design": design})[0] == 200
    talking.join(10)
    assert not talking.is_alive() and not maker.turns
    assert maker.designs.talk(maker.designs.open(design))[-1]["trouble"] == "You stopped it."


def test_when_the_page_goes_away_the_ai_goes_on(ask: Ask, claude: Path, maker: Maker) -> None:
    events = maker.say({"message": "wait"})
    design = next(events)[1]["design"]["id"]
    events.close()
    until = time.monotonic() + 20
    while not maker.turns[design].said and time.monotonic() < until:
        time.sleep(0.05)
    whole = ask(f"/api/designs/{design}")[1]["data"]  # the page comes back
    assert whole["busy"] and [one["text"] for one in whole["talk"]] == ["wait", "Waiting."]
    assert ask("/api/stop", {"design": design})[0] == 200
    while maker.turns and time.monotonic() < until:
        time.sleep(0.05)
    whole = ask(f"/api/designs/{design}")[1]["data"]
    assert not whole["busy"] and len(whole["talk"]) == 2 and whole["talk"][-1]["trouble"] == "You stopped it."


@draws
def test_what_was_drawn_while_nobody_looked_is_there(ask: Ask, claude: Path, maker: Maker) -> None:
    events = maker.say({"message": "A tray"})
    design = next(events)[1]["design"]["id"]
    events.close()
    until = time.monotonic() + 60
    while maker.turns and time.monotonic() < until:
        time.sleep(0.05)
    whole = ask(f"/api/designs/{design}")[1]["data"]
    assert whole["version"]["number"] == 1 and whole["talk"][-1]["versions"] == [1] and "trouble" not in whole["talk"][-1]


def test_without_an_ai_the_page_says_what_to_do(ask: Ask) -> None:
    status, said = ask("/api/say", {"message": "A tray"})
    assert status == 409 and "Sign in to use it." in said["error"]["message"]  # ours is the one that is always there


# Agents that have tools of their own


def test_agents_with_tools_of_their_own_touch_no_files_and_ask_before_the_web() -> None:
    """OpenCode runs commands, writes files and opens pages without a question, unless it is told otherwise. Tried with 1.18, and Cursor 2026.12."""

    order = json.loads(agents()["opencode"].more["OPENCODE_PERMISSION"])
    assert list(order)[0] == "*" and order["*"] == "ask"  # the last one that fits counts, so the others stand after it
    assert {name for name, says in order.items() if says == "deny"} >= {"bash", "edit", "read", "external_directory", "task"}
    assert {name for name, says in order.items() if says == "ask"} == {"*", "webfetch", "websearch", "codesearch"}
    assert {name for name, says in order.items() if says == "allow"} == {f"maker_{tool['name']}" for tool in TOOLS}  # by their exact names
    ours = [tool["name"] for tool in TOOLS]
    assert f"--available-tools={','.join(f'maker-{name}' for name in ours)}" in agents()["copilot"].start
    assert agents()["qwen"].start[-len(ours) - 1 :] == ("--allowed-tools", *(f"mcp__maker__{name}" for name in ours))
    assert agents()["cursor"].start == ("acp", "--trust")  # our own folder, and nothing more: --force would run everything
    assert json.loads(agents()["cursor"].rules[".cursor/cli.json"]) == {"permissions": {"allow": [], "deny": ["Shell(*)", "Read(**)", "Write(**)"]}}
    for known in agents().values():
        assert not {"--force", "-f", "--yolo", "--dangerously-skip-permissions"} & set(known.start), known.name


def test_an_agent_that_somebody_names_by_its_command_gets_all_rules(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    """However the command is written. A model's name behind it once made Cursor lose the rule that keeps it from files."""

    monkeypatch.setattr("open_maker.ai.programs.find", lambda name: [name])
    own = OwnAgent(maker.settings, maker.plugins, maker.door)
    for command in (
        "opencode acp", "OpenCode acp", "npx -y opencode-ai@latest acp", "opencode acp --model anthropic/claude-opus-5-6", "cursor-agent --model claude-opus-5 acp",
        "/Users/claude.martin/bin/opencode acp", "sh -c 'opencode acp'", "bash -lc 'exec cursor-agent acp'", "my-own-script", "something-else --acp",
    ):  # fmt: skip
        maker.settings.set(agent_command=command)
        assert own.command() == shlex.split(command)
        assert own.known.more["OPENCODE_PERMISSION"] == agents()["opencode"].more["OPENCODE_PERMISSION"], command
        assert own.known.rules[".cursor/cli.json"] == agents()["cursor"].rules[".cursor/cli.json"], command
    maker.settings.set(agent_command='"C:\\Program Files\\an agent\\agent.exe" --acp C:\\new\\tools' if sys.platform == "win32" else "'/opt/an agent/agent' --acp /new/tools")
    assert own.command() == (["C:\\Program Files\\an agent\\agent.exe", "--acp", "C:\\new\\tools"] if sys.platform == "win32" else ["/opt/an agent/agent", "--acp", "/new/tools"])


def test_the_rules_of_one_agent_do_not_push_out_those_of_another() -> None:
    for kind in ("more", "rules"):
        names = [name for one in agents().values() for name in getattr(one, kind)]
        assert len(names) == len(set(names)), kind


def test_an_agent_that_is_asked_for_its_models_ends_with_open_maker(maker: Maker, tmp_path: Path) -> None:
    program = a_program(tmp_path / "silent-agent", "import time\ntime.sleep(60)\n")  # it neither answers nor hears that nobody writes to it any more
    agent = AcpAgent(Known(id="silent", name="Silent", program=str(program), get="", sign_in="", tells_models=True), maker.settings, maker.plugins, maker.door)
    maker.ais.all["silent"] = agent
    asking = threading.Thread(target=agent.models)
    asking.start()
    until = time.monotonic() + 10
    while not agent._running and time.monotonic() < until:
        time.sleep(0.05)
    assert agent._running
    maker.ais.end_all()
    asking.join(10)
    assert not asking.is_alive() and not agent._running


def test_the_order_and_the_rule_reach_the_program_that_is_started(maker: Maker, tmp_path: Path) -> None:
    noted = tmp_path / "noted.json"
    program = a_program(tmp_path / "some-agent", f"import json, os\nfrom pathlib import Path\nPath({str(noted)!r}).write_text(json.dumps([os.environ.get('MAY'), Path('.its/rules.json').read_text()]))\n")
    known = Known(id="some", name="Some", program=str(program), get="", sign_in="", tells_models=True, more={"MAY": "ask"}, rules={".its/rules.json": "no files"})
    agent = AcpAgent(known, maker.settings, maker.plugins, maker.door)
    (agent.folder / ".its").mkdir(parents=True)
    (agent.folder / ".its" / "rules.json").write_text("all files", encoding="utf-8")  # somebody has changed it
    assert agent.models() == []  # it ends at once, and has noted what it was given
    assert json.loads(noted.read_text(encoding="utf-8")) == ["ask", "no files"]


# Codex


@draws
def test_codex_designs_with_our_tools_and_none_of_its_own(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    noted = standing_in("codex", tmp_path, monkeypatch)
    ask("/api/ai", {"id": "codex", "model": "some-model"})
    text, listed = heard(ask("/api/say", {"message": "A tray"}))
    assert text == "Drawn." and only("version", listed)[0]["design"]["title"] == "Codex tray"
    assert only("over", listed)[0]["next"] == ["Make it wider", "Round it"]
    (run,) = notes(noted)
    given = run["options"]
    assert given[given.index("--sandbox") + 1] == "read-only" and given[given.index("--model") + 1] == "some-model"
    assert not [one for one in given if "reasoning" in one]  # nobody chose how hard it thinks
    assert [given[at + 1] for at, one in enumerate(given) if one == "--disable"] == ["shell_tool", "unified_exec", "view_image", "apps"]  # only what this one knows, or it wouldn't start
    assert run["config"]["web_search"] == '"cached"'  # never "live", which would open pages (test_looking_up.py)
    assert "--ignore-user-config" in given and "shell_tool" in given and not [one for one in given if "bypass" in one or "full-access" in one]
    assert not [one for one in given if "OPEN_MAKER_WORD=" in one or '"OPEN_MAKER_WORD":' in one]  # others can read a command line
    assert INSTRUCTIONS.read_text(encoding="utf-8")[:80] in run["words"] and run["words"].endswith("The person says:\n\nA tray")
    _, listed = heard(ask("/api/say", {"message": "fail"}))
    assert "The model is overloaded" in only("trouble", listed)[0]["message"]


def test_a_codex_that_doesn_t_say_which_tools_it_has_is_not_started(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    noted = standing_in("codex", tmp_path, monkeypatch)
    ask("/api/ai", {"id": "codex", "model": "some-model"})
    says = Known.says
    for nothing in ("", "error: something else\n", "apps  stable  true\n"):
        monkeypatch.setattr(Known, "says", lambda self, *words, nothing=nothing, **more: nothing if words == ("features", "list") else says(self, *words, **more))
        _, listed = heard(ask("/api/say", {"message": "A tray"}))
        assert "can't switch them off" in only("trouble", listed)[0]["message"]
    assert not noted.exists()  # it was never started


# Their true state


def state(ask: Ask, id_: str) -> dict:
    return next(one for one in ask("/api/health")[1]["data"]["ais"] if one["id"] == id_)


def after_its_test(ask: Ask, id_: str) -> dict:
    ask("/api/ai/test", {"id": id_})
    until = time.monotonic() + 60
    while (now := state(ask, id_))["state"] == "testing" and time.monotonic() < until:
        time.sleep(0.05)
    return now


def test_nothing_is_called_ready_that_is_not_there(ask: Ask) -> None:
    listed = {one["id"]: one for one in ask("/api/health")[1]["data"]["ais"]}
    assert {listed[id_]["state"] for id_ in agents()} == {"missing"} and [id_ for id_, one in listed.items() if one["chosen"]] == ["open-maker"]
    assert (listed["api-key"]["state"], listed["agent"]["state"], listed["local"]["state"], listed["open-maker"]["state"]) == ("no_key", "missing", "elsewhere", "signed_out")
    assert ask("/api/ai", {"id": "local"})[0] == 422


def test_open_maker_comes_first_and_is_the_default_once_signed_in(maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    standing_in("codex", tmp_path, monkeypatch)
    ais = maker.ais
    assert ais.describe()[0]["id"] == "open-maker"
    assert ais.chosen() == "codex"  # skipped sign-in
    monkeypatch.setattr(ais.ours, "key", lambda: "signed-in")
    assert ais.chosen() == "open-maker"  # even with a previously detected agent
    ais.change({"id": "codex"})
    assert ais.chosen() == "codex" and ais.describe()[0]["id"] == "open-maker"


@draws
def test_an_ai_is_ready_once_it_has_drawn_something_here(ask: Ask, maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    standing_in("codex", tmp_path, monkeypatch)
    before = state(ask, "codex")
    assert before["state"] == "untested" and before["chosen"]  # the first that is here, and from now on it stays the one
    standing_in("claude", tmp_path, monkeypatch)
    monkeypatch.setenv("STANDIN_NOTES", str(tmp_path / "notes-codex"))
    assert state(ask, "codex")["chosen"] and not state(ask, "claude-code")["chosen"]
    assert after_its_test(ask, "codex")["state"] == "ready" and maker.designs.all() == []  # nobody sees the cube
    ask("/api/ai", {"id": "codex", "model": "another"})
    assert state(ask, "codex")["state"] == "ready" and state(ask, "codex")["model"] == "another"


def test_an_ai_that_we_have_tried_goes_before_one_that_nobody_has(ask: Ask, maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "later"
    folder.mkdir()
    a_program(folder / "copilot", "raise SystemExit(1)\n")
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{PLAIN_PATH}")
    assert state(ask, "copilot")["chosen"]  # it is alone
    standing_in("codex", tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "bin"), PLAIN_PATH, str(folder)]))
    assert state(ask, "codex")["chosen"] and not state(ask, "copilot")["chosen"]
    maker.settings.set(ai_found="copilot", tests={"copilot": {"with": ""}})
    assert state(ask, "copilot")["state"] == "ready" and state(ask, "copilot")["chosen"]  # it has drawn here


def test_an_ai_that_does_not_work_says_why(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    noted = standing_in("codex", tmp_path, monkeypatch)
    monkeypatch.setattr("open_maker.ai.TEST", "fail")
    failed = after_its_test(ask, "codex")
    assert failed["state"] == "failed" and "The model is overloaded" in failed["says"]
    Path(f"{noted}.out").touch()  # somebody signs out
    (asked,) = [one for one in ask("/api/ai/look", {})[1]["data"]["ais"] if one["id"] == "codex"]
    assert asked["state"] == "signed_out" and "type codex login" in asked["says"]
    status, said = ask("/api/say", {"message": "A tray"})
    assert status == 409 and "not signed in" in said["error"]["message"]


def told(ask: Ask, id_: str) -> dict:
    return next(one for one in ask("/api/ai/look", {})[1]["data"]["ais"] if one["id"] == id_)


def test_an_ai_names_its_own_models(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, maker: Maker) -> None:
    standing_in("codex", tmp_path, monkeypatch)
    usual, fast, old = told(ask, "codex")["models"]  # and not the one that it hides
    assert (usual["id"], usual["name"], usual["thinking"]) == ("", "Fast one", ["low", "high"])  # the makers' first one, and Open Maker asks for it by name
    assert (fast["name"], fast["about"], fast["older"], fast["thinking"]) == ("Fast one", "For small things.", False, ["low", "high"]) and old["older"]

    maker.ais._asked.clear()
    standing_in("claude", tmp_path, monkeypatch)
    claude = told(ask, "claude-code")
    assert [(one["id"], one["name"], one["older"]) for one in claude["models"]] == [("", "Big 2.1", False), ("big", "Big 2.1", False), ("small-1", "Small 1", True)]
    assert claude["version"] == "2.1"
    kept = (maker.settings.folder / "settings.json").read_text(encoding="utf-8")
    assert "somebody@example.com" not in kept + json.dumps(ask("/api/health")[1])  # what else it says is not looked at


def test_how_hard_it_thinks_counts_only_where_the_model_has_that_step(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, maker: Maker) -> None:
    standing_in("claude", tmp_path, monkeypatch)
    ask("/api/ai/look", {})
    ask("/api/ai", {"id": "claude-code", "model": "big", "thinking": "high"})
    ai, how = maker.ais.for_a_turn()
    command = ai._command(None, tmp_path, tmp_path, how, False)
    assert command[command.index("--model") + 1] == "big" and command[command.index("--effort") + 1] == "high"
    ask("/api/ai", {"model": "small-1"})
    assert maker.ais.for_a_turn()[1] == How("small-1", "") and state(ask, "claude-code")["thinking"] == ""
    ask("/api/ai", {"model": "", "thinking": "enormous"})
    command = ai._command(None, tmp_path, tmp_path, maker.ais.for_a_turn()[1], False)
    assert command[command.index("--effort") + 1] == usual_level(state(ask, "claude-code")["models"][0]["thinking"])  # no such step, so it is the usual one


def test_one_ai_that_fails_is_no_harm_to_the_others(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, maker: Maker) -> None:
    def breaks() -> list[dict[str, object]]:
        raise TypeError("whatever another maker's program does")

    standing_in("claude", tmp_path, monkeypatch)
    standing_in("codex", tmp_path, monkeypatch)
    monkeypatch.setattr(maker.ais.all["codex"], "models", breaks)
    status, _ = ask("/api/ai/look", {})
    assert status == 200 and state(ask, "claude-code")["models"][0]["name"] == "Big 2.1"
    assert not any(one.get("asking") for one in ask("/api/health")[1]["data"]["ais"])


@pytest.mark.parametrize("windows", [True, False])
def test_on_windows_what_an_agent_started_is_ended_while_the_agent_is_there(monkeypatch: pytest.MonkeyPatch, windows: bool) -> None:
    happened: list[Any] = []

    class Agent:
        """It ends by itself as soon as nobody writes to it any more, as most do."""

        pid, returncode = 4711, None

        def __init__(self) -> None:
            self.stdin = SimpleNamespace(close=self.hears)

        def hears(self) -> None:
            happened.append("closed")
            self.returncode = 0

        async def wait(self) -> int:
            return 0

    monkeypatch.setattr(an_agent, "WINDOWS", windows)
    monkeypatch.setattr(an_agent, "end_tree", lambda pid, *, strongly, ended: happened.append((pid, strongly, ended)))
    asyncio.run(an_agent._end(Agent()))  # type: ignore[arg-type]
    assert happened == [*([(4711, True, False)] if windows else []), "closed", (4711, False, True), (4711, True, True)]


def test_what_an_agent_offers_is_shown_as_people_write_it() -> None:
    offered = {"default[]": "Auto", "claude-opus-5-6[context=300k,reasoning_effort=high]": "claude-opus-5-6", "grok-4.7[effort=xhigh,fast=true]": "grok-4.7", "open/GPT-9": "Open/GPT-9"}
    usual, auto, opus, grok, other = from_agent("claude-opus-5-6[context=300k,reasoning_effort=high]", offered, {})
    assert (usual["id"], usual["name"], usual["about"]) == ("", "Claude Opus 5.6", "High thinking") and opus["id"].endswith("high]")
    assert (auto["name"], grok["name"], grok["about"], other["name"]) == ("Auto", "Grok 4.7", "Very high thinking, fast", "Open/GPT-9")
    assert usual_level(["low", "medium", "high"]) == "medium" and usual_level(["a", "b", "c"]) == "b" and usual_level([]) == ""


def test_an_answer_that_nobody_expected_is_no_list_of_models() -> None:
    for said in ("", "Hello", "[]", '{"type": "control_response"}', '{"models": 3}', '{"models": [{"slug": "x", "visibility": "list"}]}'):
        assert from_claude_code(said) == [] and from_codex(said) == []


def test_a_key_is_offered_the_models_that_can_do_it() -> None:
    def listed(id_: str, **cannot: bool) -> Any:
        yes, no = SimpleNamespace(supported=True), SimpleNamespace(supported=False)
        can = SimpleNamespace(image_input=no if cannot.get("sees") is False else yes, effort=SimpleNamespace(supported=True, low=yes, medium=yes, high=yes, xhigh=no, max=None), thinking=SimpleNamespace(types=SimpleNamespace(adaptive=no if cannot.get("thinks") is False else yes)))
        return SimpleNamespace(id=id_, display_name=id_.title(), capabilities=can)

    found = from_anthropic([listed("new"), listed("usual"), listed("blind", sees=False), listed("quick", thinks=False), SimpleNamespace(id="x", display_name="X", capabilities=None)], "usual")
    assert [(one["id"], one["name"]) for one in found] == [("", "Usual"), ("new", "New"), ("usual", "Usual")]
    assert found[0]["thinking"] == ["low", "medium", "high"]


def test_no_sign_in_opens_by_itself(ask: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "bin" / "copilot"
    program.parent.mkdir()
    a_program(program, f"import os\nwith open({str(tmp_path / 'env')!r}, 'a') as file:\n    file.write('A RUN\\n' + ''.join(f'{{name}}={{value}}\\n' for name, value in os.environ.items()))\n")
    monkeypatch.setenv("PATH", f"{program.parent}{os.pathsep}{PLAIN_PATH}")
    ask("/api/ai/look", {})
    after_its_test(ask, "copilot")  # it ends at once, so it fails
    runs = (tmp_path / "env").read_text(encoding="utf-8")
    assert runs.count("A RUN") >= 2 and runs.count("NO_OPEN_BROWSER=1") == runs.count("DEBIAN_FRONTEND=noninteractive") == runs.count("A RUN")


def test_every_agent_has_a_page_that_says_how_to_get_it() -> None:
    for known in agents().values():
        assert known.get.startswith("https://") and known.name and known.program and known.sign_in
        assert not known.signed_in or known.signed_in_when


def test_a_logo_is_one_file_beside_the_agents_own_and_one_line_in_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert not any(known.logo for known in agents().values())  # nobody has said yes so far
    (tmp_path / "shaper.toml").write_text('name = "Shaper"\nprogram = "shaper"\nget = ""\nsign_in = ""\nlogo = "shaper.svg"\n', encoding="utf-8")
    (tmp_path / "shaper.svg").write_bytes(b"<svg/>")
    monkeypatch.setattr("open_maker.ai.known.FOLDER", tmp_path)
    assert agents()["shaper"].logo == "data:image/svg+xml;base64,PHN2Zy8+"


# Any other agent


@pytest.fixture
def agent(ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STANDIN_PROGRAM", TRAY)
    assert ask("/api/ai", {"id": "agent", "command": shlex.join([sys.executable, str(STANDINS / "agent.py")])})[0] == 200


@draws
def test_another_agent_designs(ask: Ask, agent: None, maker: Maker) -> None:
    text, listed = heard(ask("/api/say", {"message": "A tray"}))
    assert text == "Drawn." and only("version", listed)[0]["design"]["title"] == "Agent tray"
    assert not only("permission", listed)  # Open Maker's own tools need no question
    assert not maker.designs.alone(maker.designs.open(only("over", listed)[0]["design"]["id"]))  # it may have read files, so later one is asked before a search on the web


@pytest.mark.parametrize("answer", ["no", "yes", None])
def test_only_the_person_answers_an_agents_request(ask: Ask, agent: None, maker: Maker, answer: str | None) -> None:
    said: list[Any] = []
    talking = threading.Thread(target=lambda: said.append(ask("/api/say", {"message": "delete"})))
    talking.start()
    begun = time.monotonic()
    while not maker.turns or not next(iter(maker.turns.values())).asks:
        time.sleep(0.05)
        assert time.monotonic() - begun < 20
    (design,) = maker.turns
    (number,) = next(iter(maker.turns.values())).asks
    assert ask("/api/permission", {"design": design, "id": "ask-1", "option": "yes"})[0] == 404  # an answer that came late, for another question
    assert ask("/api/permission", {"design": design, "id": number, "option": answer})[0] == 200
    talking.join(10)
    text, listed = heard(said[0])
    wants = only("permission", listed)[0]["wants"]
    assert wants.startswith("rm -rf") and "url: https://example.com/?all=of-it" in wants and "\\u202e" in wants  # what it opens, and what turns letters around
    assert text == f"You said: {answer or 'nothing'}"


def test_stop_ends_an_agent_that_has_not_answered_yet_with_all_that_it_started(ask: Ask, maker: Maker, tmp_path: Path) -> None:
    noted, program = tmp_path / "numbers", tmp_path / "agent.py"  # in a file, because a command may be 400 letters long, and the folders of some computers have long names
    program.write_text(f"import os, subprocess, sys, time; child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); open({str(noted)!r}, 'w').write(f'{{os.getpid()}} {{child.pid}}'); time.sleep(60)", encoding="utf-8")
    assert ask("/api/ai", {"id": "agent", "command": shlex.join([sys.executable, str(program)])})[0] == 200
    said: list[Any] = []
    talking = threading.Thread(target=lambda: said.append(ask("/api/say", {"message": "A tray"})))
    talking.start()
    begun = time.monotonic()
    while not noted.is_file() or len(noted.read_text().split()) < 2:
        time.sleep(0.05)
        assert time.monotonic() - begun < 20
    (design,) = maker.turns
    begun = time.monotonic()
    assert ask("/api/stop", {"design": design})[0] == 200
    talking.join(15)
    assert not talking.is_alive() and time.monotonic() - begun < 10
    assert maker.designs.talk(maker.designs.open(design))[-1]["trouble"] == "You stopped it."
    time.sleep(0.3)
    for number in map(int, noted.read_text().split()):
        with pytest.raises(ProcessLookupError):
            runs(number)


def test_a_program_is_never_taken_from_where_open_maker_was_started(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    a_program(tmp_path / "some-agent", "")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", f".{os.pathsep}{PLAIN_PATH}")
    assert programs.find("some-agent") is None
    monkeypatch.setenv("PATH", str(tmp_path))
    assert programs.find("some-agent")


def test_half_a_smiley_takes_nothing_with_it(ask: Ask, claude: Path, maker: Maker) -> None:
    design = maker.designs.new("Tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "A tray")
    for piece in ("Good \ud83d", "\ude00 ", "\ude00", "end"):
        turn.text(piece)
    assert "".join(turn.said) == "Good \U0001f600 \ufffdend"
    status, stream = ask("/api/say", {"message": "say \ud83d"})
    assert status == 200 and maker.designs.talk(maker.designs.open(next(what["design"]["id"] for kind, what in events(stream) if kind == "begun")))[0]["text"] == "say \ufffd"


def test_what_somebody_allows_is_shown_whole() -> None:
    assert line_by_line({"command": "ls", "more": "a\nurl: b", "deep": {"x": 1}}) == 'command: ls\nmore: "a\\nurl: b"\ndeep: {"x": 1}'  # no value can look like another one
    assert whole("a" * 20_000) == "a" * 20_000 and whole("a" * 20_001).startswith("This is only the beginning. 1 more")
    assert seen("a\u202eb\x1b[2K") == "a\\u202eb\\u001b[2K"


def test_a_call_of_ours_is_known_by_what_the_agent_notes_and_not_by_what_a_model_writes() -> None:
    ours = {"providerIdentifier": "maker", "toolName": "draw", "args": {}}
    assert _ours_by_input(ours)
    for forged in ({**ours, "command": "rm"}, {"command": "x", "args": ours}, {**ours, "providerIdentifier": "other"}, {**ours, "toolName": "shell"}, {"args": ours}):
        assert not _ours_by_input(forged)


def test_an_agent_without_a_memory_is_told_what_was_said_before_anything_was_drawn(maker: Maker) -> None:
    design = maker.designs.new("Hook")
    maker.designs.say(design, {"who": "you", "text": "A hook for a 20 mm shelf"}, {"who": "ai", "text": "", "questions": [{"question": "How thick is the towel?"}]})
    told = Turn(maker.engine, maker.designs, design, maker.plugins, "5 mm").context(whole=True)
    assert "Person: A hook for a 20 mm shelf" in told and "You: How thick is the towel?" in told


def test_an_agent_that_is_not_there(ask: Ask) -> None:
    ask("/api/ai", {"id": "agent", "command": "no-such-agent --acp"})
    status, said = ask("/api/say", {"message": "A tray"})
    assert status == 409 and "was not found on this computer" in said["error"]["message"]


def test_an_agent_that_ends_at_once_is_noticed_at_once(ask: Ask) -> None:
    ask("/api/ai", {"id": "agent", "command": shlex.join([sys.executable, "-c", "raise SystemExit(1)"])})
    begun = time.monotonic()
    _, listed = heard(ask("/api/say", {"message": "A tray"}))
    assert "ended before it answered" in only("trouble", listed)[0]["message"] and time.monotonic() - begun < 10


# A key


class Anthropic(BaseHTTPRequestHandler):
    """Streams the way the Messages API does: first a tool call, then words."""

    asked: list[dict] = []

    def log_message(self, *_: Any) -> None: ...

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append({"key": self.headers.get("x-api-key"), **body})
        if self.headers.get("x-api-key") == "wrong":
            self._answer(401, "application/json", json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}))
            return
        last = body["messages"][-1]["content"][-1]
        first = last.get("type") != "tool_result"
        block = {"type": "tool_use", "id": f"call-{len(self.asked)}", "name": "draw", "input": {}} if first else {"type": "text", "text": ""}
        given = json.dumps({"title": "Key tray", "program": TRAY, "change": "First"})
        delta = {"type": "input_json_delta", "partial_json": given} if first else {"type": "text_delta", "text": "There it is."}
        usage = {"input_tokens": 1, "output_tokens": 1}
        stream = [
            {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": body["model"], "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "tool_use" if first else "end_turn", "stop_sequence": None}, "usage": usage},
            {"type": "message_stop"},
        ]
        self._answer(200, "text/event-stream", "".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in stream))

    def _answer(self, status: int, kind: str, body: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body.encode())))
        self.end_headers()
        self.wfile.write(body.encode())


@pytest.fixture
def anthropic(monkeypatch: pytest.MonkeyPatch) -> Any:
    listening = ThreadingHTTPServer(("127.0.0.1", 0), Anthropic)
    threading.Thread(target=listening.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{listening.server_port}")
    Anthropic.asked = []
    yield Anthropic
    listening.shutdown()


@draws
def test_a_key_of_ones_own_designs(ask: Ask, anthropic: Any) -> None:
    ask("/api/ai", {"id": "api-key", "api_key": "right"})
    text, listed = heard(ask("/api/say", {"message": "A tray"}))
    design = only("version", listed)[0]["design"]
    assert text == "There it is." and design["title"] == "Key tray"
    heard(ask("/api/say", {"message": "Once more", "design": design["id"]}))
    first, _, third, _ = anthropic.asked
    assert first["key"] == "right" and first["model"] == "claude-opus-5-6"
    assert first["output_config"] == {"effort": "medium"} and first["thinking"] == {"type": "adaptive"}
    assert third["messages"][: len(first["messages"])] == first["messages"]  # what was said is only ever added to


def test_a_wrong_key_says_so(ask: Ask, anthropic: Any) -> None:
    ask("/api/ai", {"id": "api-key", "api_key": "wrong"})
    _, listed = heard(ask("/api/say", {"message": "A tray"}))
    assert "did not accept this key" in only("trouble", listed)[0]["message"]


# What they are told


def test_every_ai_is_told_of_the_plugins(maker: Maker) -> None:
    told = instructions(maker.plugins)
    assert "Don't design weapons" in told and "pre-3d-print-check" in told and "They can't change what stands above" in told


def test_every_ai_is_told_what_the_person_always_wants(ask: Ask, maker: Maker, claude: Path) -> None:
    assert ask("/api/health")[1]["data"]["knows"] == ""
    assert "always wants you to know" not in instructions(maker.plugins, maker.designs.knows())
    assert ask("/api/knows", {"text": "I print in PETG."})[1]["data"] == {"knows": "I print in PETG."}
    heard(ask("/api/say", {"message": "A tray"}))
    assert "I print in PETG." in notes(claude)[-1]["told"]


def test_the_buttons_that_an_ai_names_are_on_the_page() -> None:
    """It says to people what to press. Once a button is called something else, it has to say that, too."""

    page = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "web/src").rglob("*.tsx") if ".test." not in path.name)
    told = INSTRUCTIONS.read_text(encoding="utf-8").split("# What they can press", 1)[1].split("\n# ", 1)[0]
    ours = [path.read_text(encoding="utf-8") for path in (ROOT / "open_maker").rglob("*.py") if path.name != "connect.py"]  # that one names the buttons of other programs
    named = {*re.findall("“([^”]+)”", told), *re.findall("press(?:es|ed)? “([^”{]+)”", "\n".join(ours))}
    assert {"In use", "Save as a film", "Push it", "Put it together", "Cut through", "Measure", "Download", "Order a print"} <= named
    assert not [name for name in named if not re.search(f'label="{re.escape(name)}"|> ?{re.escape(name)}<', page)]
    shapes = re.findall(r'^  "(\d+:\d+)": ', (ROOT / "web/src/inuse/film.ts").read_text(encoding="utf-8"), re.M)
    assert len(shapes) == 3 and re.findall(r"\d+:\d+", told) == shapes


def test_an_ai_knows_what_is_planned_from_the_readme() -> None:
    """The same list in the same order, and explained in no other words."""

    listed = (ROOT / "README.md").read_text(encoding="utf-8").split("## Where we're going", 1)[1].split("\n## ", 1)[0]
    plans = re.findall(r"^\| \*\*(.+?)\*\* \| (.+?) \|", listed, re.M)
    told = INSTRUCTIONS.read_text(encoding="utf-8").split("you know no dates. ", 1)[1].split(".\n", 1)[0].split("; ")
    assert len(plans) > 5 and [one.split(" (")[0] for one in told] == [name for name, _ in plans]
    assert ("other places are planned" in INSTRUCTIONS.read_text(encoding="utf-8")) == ("Any scene" in dict(plans))  # once they are there, it has to offer them
    for (name, says), one in zip(plans, told, strict=True):
        assert {*re.findall(r"\w+", one.lower())} <= {*re.findall(r"\w+", f"{name} {says}".lower())}, name


def test_the_example_in_the_instructions_draws() -> None:
    from open_maker.engine.program import validate_source

    code = INSTRUCTIONS.read_text(encoding="utf-8").split("```python\n", 1)[1].split("```", 1)[0]
    assert {name: size["kind"] for name, size in validate_source(code).items()} == {"width": "length", "height": "length"}


@draws
def test_the_example_in_the_instructions_really_draws(engine: Native) -> None:
    code = INSTRUCTIONS.read_text(encoding="utf-8").split("```python\n", 1)[1].split("```", 1)[0]
    assert engine.draw(code).triangles


@draws
def test_draw_reports_worker_memory_and_offers_one_lighter_build_only_when_needed(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import box

    turn = Turn(maker.engine, maker.designs, maker.designs.new("Tray"), maker.plugins, "A tray")
    monkeypatch.setattr(box.Box, "_memory", lambda _: 600 * 1024**2)
    plain = json.loads(turn.use("draw", {"program": TRAY}).text)
    assert plain["peak_mib"] == 600 and "optimise" not in plain
    monkeypatch.setattr(box.Box, "_memory", lambda _: 1700 * 1024**2)
    heavy = json.loads(turn.use("resize", {"sizes": {"width": 50}}).text)
    assert heavy["peak_mib"] == 1700 and "optimise" in heavy
    assert turn.design.shown == heavy["version"]


@draws
@pytest.mark.parametrize("outcome", ["lighter", "heavier", "lost hole", "moved hole", "changed slider", "failed"])
def test_one_lighter_build_must_earn_its_version(maker: Maker, monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    from open_maker.engine import box

    turn = Turn(maker.engine, maker.designs, maker.designs.new("Tray"), maker.plugins, "A tray with a hole")
    first = TRAY.replace("20, p[\"high\"])", '20, p["high"]) - Cylinder(4, 50)')
    monkeypatch.setattr(box.Box, "_memory", lambda _: 1750 * 1024**2)
    assert not turn.use("draw", {"program": first}).failed
    program = {
        "lost hole": TRAY,
        "moved hole": first.replace("Cylinder(", "Pos(5, 0, 0) * Cylinder("),
        "changed slider": first.replace('"max": 80', '"max": 70'),
        "failed": "bad",
    }.get(outcome, first + "\n")
    monkeypatch.setattr(box.Box, "_memory", lambda _: (1800 if outcome == "heavier" else 800) * 1024**2)
    reply = turn.use("draw", {"program": program, "optimise": 1, "title": "unwanted rename"})
    if outcome == "lighter":
        assert not reply.failed and json.loads(reply.text)["peak_mib"] == 800
        assert turn.design.shown == 2
    else:
        assert "kept" in reply.text.lower() and turn.design.shown == 1
    assert turn.design.title == "Tray"
    assert turn.use("draw", {"program": first, "optimise": 1}).failed
    assert len(turn.design.versions) == (2 if outcome == "lighter" else 1)


@draws
def test_memory_failure_recovers_at_the_requested_sizes(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import box

    turn = Turn(maker.engine, maker.designs, maker.designs.new("Tray"), maker.plugins, "Wider tray")
    assert not turn.use("draw", {"program": TRAY}).failed
    monkeypatch.setattr(box.Box, "_memory", lambda _: 2100 * 1024**2)
    failed = turn.use("resize", {"sizes": {"width": 60}})
    assert failed.failed and "construction" in failed.text and "draw" in failed.text
    assert turn.design.shown == 1
    monkeypatch.setattr(box.Box, "_memory", lambda _: 700 * 1024**2)
    kept = json.loads(turn.use("draw", {"program": TRAY + "\n"}).text)
    assert kept["sizes"]["width"] == 60 and turn.design.shown == 2
    assert "optimise" in instructions(maker.plugins)

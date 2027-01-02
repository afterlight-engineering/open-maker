"""One optional recommendation, separate from the design conversation and any slice."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from test_printers import A1, a_block

from open_maker import ai
from open_maker.ai import api_key, claude_code, models, programs
from open_maker.engine.errors import MakerError
from open_maker.printing import advice
from open_maker.printing.slicers.settings import Presets
from open_maker.server import Maker
from open_maker.turn import Turn

ANSWER = '{"use":"looks","reason":"Fine layers for the visible face."}'


@pytest.fixture
def presets() -> Presets:
    return Presets(
        {"name": "Private machine", "nozzle_diameter": ["0.2"], "max_layer_height": "0.15"},
        {"layer_height": "0.1", "enable_support": "0", "post_process": ["Private command"], "brim_width": "/Private/path"},
        ({"name": "Private filament", "filament_type": ["PLA"]},),
    )


def ask(maker: Maker, presets: Presets, *, identity: ai.AdviceIdentity | None = None) -> dict[str, Any]:
    design = a_block(maker, 10, 20, 30)
    maker.designs.say(design, {"who": "you", "text": "Private conversation"})
    design.sessions["claude-code"] = "Private session"
    checks = {"plates": [{"objects": 1, "supports": True, "brim": False, "contact_mm2": 200, "steep_overhang_mm2": 0,
                          "parts": ["Private part"]}], "selected_plate": 1, "sizes": [[10, 20, 30]], "note": "Private note"}
    return advice.suggest(maker, maker.designs.version(design, 1).size_mm, 1, A1, presets, "A miniature", identity=identity, checks=checks)


def test_only_compatible_choices_and_measurements_reach_the_ai(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    def work(turn: Turn, how: models.How) -> None:
        assert not turn.watched and not turn.context(whole=True) and not turn.programs and not turn.tools
        assert turn.use("draw", {}).failed and turn.may("Allow?", [{"id": "yes"}]) is None
        turn.goes_on("claude-code", "unused")
        assert not turn.session("claude-code")
        assert "Private" not in turn.message and str(maker.settings.folder) not in turn.message
        given = json.loads(turn.message)
        assert given["goal"] == "A miniature" and given["size_mm"] == [10, 20, 30]
        assert given["printer"] == A1 and given["nozzle_mm"] == [0.2] and given["filaments"] == ["PLA"]
        assert given["parts_on_this_plate"] == 1
        assert given["checks"] == {"plates": [{"objects": 1, "supports": True, "brim": False, "contact_mm2": 200, "steep_overhang_mm2": 0}],
                                   "selected_plate": 1, "sizes": [[10, 20, 30]]}
        assert set(given["choices"]) == {"looks"}
        turn.text(ANSWER)

    monkeypatch.setattr(maker.ais.key, "work", work)
    maker.settings.set(ai="api-key", api_key="made-up")
    assert ask(maker, presets) == {"use": "looks", "reason": "Fine layers for the visible face.", "settings": {"layer_height": "0.12", "wall_loops": "2"}}
    assert presets.process["layer_height"] == "0.1" and not maker.turns


@pytest.mark.parametrize("checks", [
    {"sizes": [[10, "Private part", 30]]}, {"selected_plate": "Private plate"},
    {"plates": [{"objects": 1, "supports": "Private note", "brim": False, "contact_mm2": 200, "steep_overhang_mm2": 0}]},
])
def test_text_in_measurements_stops_before_asking(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch, checks: dict[str, Any]) -> None:
    monkeypatch.setattr(maker.ais, "advise", lambda *args, **kwargs: pytest.fail("sent private text"))
    with pytest.raises(MakerError, match="measurements"):
        advice.suggest(maker, [10, 20, 30], 1, A1, presets, "", checks={"selected_plate": 1, "sizes": [[10, 20, 30]], "plates": [], **checks})


@pytest.mark.parametrize("reply", [
    '{"use":"profile","reason":"The default."}', '{"use":"strong","reason":"Tough."}', '{"use":"looks","reason":"OK","post_process":["other"]}',
    '{"use":"looks","reason":" "}', '{"use":[],"reason":"OK"}', "x" * 2001, "not JSON",
])
def test_an_invalid_answer_changes_nothing(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch, reply: str) -> None:
    maker.settings.set(ai="api-key", api_key="made-up")
    monkeypatch.setattr(maker.ais.key, "work", lambda turn, how: turn.text(reply))
    with pytest.raises(MakerError) as error:
        ask(maker, presets)
    assert error.value.code == "slicing_advice_invalid" and presets.process["layer_height"] == "0.1"


def test_no_fitting_preset_stops_before_asking_the_ai(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    presets.machine["max_layer_height"] = "0.1"
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("no compatible settings"))
    with pytest.raises(MakerError) as error:
        ask(maker, presets)
    assert error.value.code == "slicing_incompatible"


def test_a_late_answer_is_ignored(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(turn: Turn, how: models.How) -> None:
        turn.sleep(5)
        turn.text(ANSWER)

    maker.settings.set(ai="api-key", api_key="made-up")
    monkeypatch.setattr(ai, "ADVICE_SECONDS", 0.01)
    monkeypatch.setattr(maker.ais.key, "work", slow)
    with pytest.raises(MakerError) as error:
        ask(maker, presets)
    assert error.value.code == "slicing_advice_stopped"


@pytest.mark.parametrize("provider", ["api-key", "open-maker"])
def test_api_provider_has_no_web_or_conversation(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    maker.settings.set(ai=provider, api_key="made-up", looks_up=True, ai_models={provider: "auto"})
    sent, closed = [], []

    def balance(headers: dict[str, str]) -> tuple[str, int]:
        closed.append(headers)
        return "", 1

    if provider == "open-maker":
        maker.ais.ours.safe.write("omapp_" + "a" * 43)
        session = maker.ais.ours.for_message()
        monkeypatch.setattr(session.left, "ask", balance)
    else:
        session = maker.ais.key
    monkeypatch.setattr(maker.designs, "knows", lambda: "Private notes")

    def heard(request: Any, turn: Turn, web: Any, *, included: bool) -> Any:
        assert included == (provider == "open-maker")
        assert request.keywords["model"] == "auto"
        assert web is None and request.keywords["tools"] == []
        assert request.keywords["system"] == ([{"type": "text", "text": advice.SYSTEM, "cache_control": {"type": "ephemeral"}}] if included else advice.SYSTEM)
        if included:
            assert request.keywords["extra_headers"] == {"Open-Maker-Turn": turn.number}
            assert maker.ais._one.locked()
            sent.append(turn.number)
        assert request.keywords["messages"] == [{"role": "user", "content": [{"type": "text", "text": turn.message}]}]
        yield ANSWER
        yield SimpleNamespace(stop_reason="end_turn", content=[])

    monkeypatch.setattr(api_key, "_heard", heard)
    assert ask(maker, presets)["use"] == "looks" and not session._talks
    assert closed == [{"Open-Maker-Over": number, "Open-Maker-Model": "auto"} for number in sent]
    assert not maker.ais._one.locked()


def test_open_maker_checks_credits_before_advice(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    maker.settings.set(ai="open-maker")
    maker.ais.ours.safe.write("omapp_" + "a" * 43)
    session = maker.ais.ours.for_message()
    session.left.share = 0
    monkeypatch.setattr(session.left, "ask", lambda: ("", 0))
    monkeypatch.setattr(session, "work", lambda *args: pytest.fail("sent without credits"))
    with pytest.raises(MakerError) as error:
        ask(maker, presets)
    assert error.value.code == "used_up"


def test_open_maker_advice_stops_after_another_sign_in(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    maker.settings.set(ai="open-maker")
    maker.ais.ours.safe.write("omapp_" + "a" * 43)
    before = maker.ais.advice_identity()
    assert "omapp_" not in repr(before)
    maker.ais.ours.safe.write("omapp_" + "b" * 43)
    monkeypatch.setattr(api_key, "_heard", lambda *args, **kwargs: pytest.fail("sent with another account"))
    with pytest.raises(MakerError) as error:
        ask(maker, presets, identity=before)
    assert error.value.code == "slicing_advice_changed"


@pytest.mark.parametrize("name", ["claude-code", "codex"])
def test_native_agents_have_no_web_or_tools(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    maker.settings.set(looks_up=True)
    agent = maker.ais.all[name]
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (agent, models.How()))
    monkeypatch.setattr(ai.Known, "command", lambda self: [name])
    monkeypatch.setattr(ai.Known, "says", lambda self, *args: "shell_tool")
    monkeypatch.setattr(maker.designs, "knows", lambda: "Private notes")

    class Replies:
        def __init__(self, lines: list[dict[str, Any]]) -> None:
            self.lines = lines

        def __iter__(self):
            return iter(self.lines)

        def __enter__(self) -> Replies:
            return self

        def __exit__(self, *args: Any) -> None:
            pass

    def run(turn: Turn, command: list[str], folder: Path, says: bytes, more: Any = None) -> Any:
        assert not more and b"Private" not in says and b"A miniature" in says
        if name == "codex":
            assert 'web_search="disabled"' in command and "mcp_servers" not in repr(command)
            assert advice.SYSTEM.encode() in says
            return Replies([{"type": "item.completed", "item": {"type": "agent_message", "text": ANSWER}}, {"type": "turn.completed"}])
        assert command[command.index("--tools") + 1] == "" and "--resume" not in command
        assert json.loads(Path(command[command.index("--mcp-config") + 1]).read_text()) == {"mcpServers": {}}
        assert Path(command[command.index("--system-prompt-file") + 1]).read_text() == advice.SYSTEM
        event = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": ANSWER}}
        return Replies([{"type": "stream_event", "event": event}, {"type": "result"}])

    monkeypatch.setattr(programs, "Running", run)
    assert ask(maker, presets)["use"] == "looks"


def test_an_agent_whose_own_tools_cannot_be_disabled_is_not_started(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (maker.ais.own, models.How()))
    monkeypatch.setattr(maker.ais.own, "work", lambda *args: pytest.fail("agent started"))
    with pytest.raises(MakerError, match="manually"):
        ask(maker, presets)


@pytest.mark.parametrize("changed", [
    {"api_key": "second-same"}, {"ai_models": {"api-key": "other"}}, {"ai_thinking": {"api-key": "high"}},
])
def test_advice_cannot_be_sent_with_another_key_or_model(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch, changed: dict[str, Any]) -> None:
    maker.settings.set(ai="api-key", api_key="first-same", models={"api-key": [models.model("", "Usual", thinking=("low", "high"))]}, ai_thinking={"api-key": "low"})
    before = maker.ais.advice_identity()
    assert "first-same" not in repr(before) and before == maker.ais.advice_identity()
    maker.settings.set(**changed)
    assert before != maker.ais.advice_identity()
    monkeypatch.setattr(maker.ais.key, "work", lambda *args: pytest.fail("sent with changed settings"))
    with pytest.raises(MakerError) as error:
        ask(maker, presets, identity=before)
    assert error.value.status == 409 and error.value.code == "slicing_advice_changed"


def test_advice_never_retries_with_claude_user_settings(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    agent = maker.ais.all["claude-code"]
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (agent, models.How()))

    def signed_out(turn: Turn, session: str | None, how: models.How, theirs: bool, asks: bool) -> None:
        assert not theirs
        raise claude_code.SignedOut("private account details")

    monkeypatch.setattr(agent, "_run", signed_out)
    before = maker.ais.advice_identity()
    with pytest.raises(MakerError) as error:
        ask(maker, presets, identity=before)
    assert error.value.code == "not_signed_in" and "private" not in str(error.value)
    assert before == maker.ais.advice_identity()
    monkeypatch.setattr(agent, "with_settings", True)
    assert before != maker.ais.advice_identity()


def test_advice_rechecks_the_actual_key_before_use(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    maker.settings.set(ai="api-key", api_key="first")
    before = maker.ais.advice_identity()
    work = maker.ais.key.work

    def change(turn: Turn, how: models.How) -> None:
        maker.settings.set(api_key="second")
        work(turn, how)

    monkeypatch.setattr(maker.ais.key, "work", change)
    monkeypatch.setattr(api_key, "_heard", lambda *args: pytest.fail("sent with another key"))
    with pytest.raises(MakerError) as error:
        ask(maker, presets, identity=before)
    assert error.value.code == "slicing_advice_changed"


def test_an_ai_with_its_own_address_is_not_asked_and_says_so(maker: Maker) -> None:
    """The page doesn't know it, so it read “Your AI settings changed. Ask again” each time."""

    maker.settings.set(ai="openai", openai_base="http://127.0.0.1:9/v1")
    with pytest.raises(MakerError, match="OpenAI-compatible API about print settings yet") as error:
        maker.ais.advice_identity()
    assert error.value.code == "slicing_advice_unavailable"


def test_advice_identity_distinguishes_sign_in_mode_from_key() -> None:
    assert ai.advice_account(False) != ai.advice_account("False")
    assert ai.advice_account("example") == ai.advice_account("example")
    assert ai.advice_account("example") != ai.advice_account("another")


def test_ai_can_tune_the_three_basic_values_for_the_selected_nozzle(maker: Maker, presets: Presets, monkeypatch: pytest.MonkeyPatch) -> None:
    maker.settings.set(ai="api-key", api_key="made-up")
    basic = {"layer_height": 0.11, "wall_loops": 3, "sparse_infill_density": 18}

    def work(turn: Turn, how: models.How) -> None:
        limits = json.loads(turn.message)["limits"]
        assert set(limits) == set(basic)
        assert limits["layer_height"]["max"] == 0.15
        turn.text(json.dumps({"use": "looks", "reason": "More detail.", "settings": basic}))

    monkeypatch.setattr(maker.ais.key, "work", work)
    assert ask(maker, presets)["settings"] == {"layer_height": "0.11", "wall_loops": "3", "sparse_infill_density": "18%"}
    for invalid in ({"layer_height": 0.2}, {"wall_loops": 2.5}, {"sparse_infill_density": -1}, {"post_process": "bad"}):
        reply = json.dumps({"use": "looks", "reason": "Detail.", "settings": {**basic, **invalid}})
        monkeypatch.setattr(maker.ais.key, "work", lambda turn, how, answer=reply: turn.text(answer))
        with pytest.raises(MakerError) as error:
            ask(maker, presets)
        assert error.value.code == "slicing_advice_invalid"

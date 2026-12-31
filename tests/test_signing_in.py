"""Open Maker in the app: signing in through the browser, and the pass, which nobody ever sees."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import Ask, Drawer, events

from open_maker import safe, signing_in
from open_maker.ai.ours_ai import OursAI
from open_maker.safe import CredentialStore, Keychain, Nowhere, Safe
from open_maker.server import Maker, Server, opens
from open_maker.settings import Settings

from standins.door import Door  # isort: skip


@pytest.fixture
def door(monkeypatch: pytest.MonkeyPatch) -> Iterator[Door]:
    one = Door()
    threading.Thread(target=one.serve_forever, daemon=True).start()
    monkeypatch.setattr(signing_in, "DOOR", one.address)
    monkeypatch.setattr("open_maker.server.DOOR", one.address)
    monkeypatch.setattr("open_maker.ai.ours_ai.AI", f"{one.address}/-/app/ai")
    yield one
    one.shutdown()
    one.server_close()


def browser(address: str, **headers: str) -> tuple[int, str, str]:
    """Another browser than the one that shows Open Maker: no cookie, and it goes where it's sent. The status, where it ended, and what it shows."""

    try:
        with urllib.request.urlopen(urllib.request.Request(address, headers=headers), timeout=20) as answer:
            return answer.status, answer.url, answer.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.url, exc.read().decode()


def signs_in(ask: Ask, door: Door) -> str:
    began = ask("/api/sign-in", {})[1]["data"]
    status, _, says = browser(door.press(began["address"]))
    assert status == 200
    return says


def ours(ask: Ask) -> dict[str, Any]:
    return next(one for one in ask("/api/health")[1]["data"]["ais"] if one["id"] == "open-maker")


def say(ask: Ask, message: str = "A tray") -> list[tuple[str, dict[str, Any]]]:
    status, stream = ask("/api/say", {"message": message})
    assert status == 200, stream
    return events(stream)


def test_whoever_has_no_ai_sees_ours_and_signs_in_once(door: Door, ask: Ask, maker: Maker) -> None:
    before = ours(ask)
    assert (before["state"], before["name"], before["chosen"]) == ("signed_out", "Open Maker", True)
    assert ask("/api/say", {"message": "A tray"})[0] == 409
    assert "You’re signed in" in signs_in(ask, door)
    after, health = ours(ask), ask("/api/health")[1]["data"]
    assert (after["state"], after["chosen"], after["included"]) == ("ready", True, True)
    assert health["account"].pop("session")
    assert health["account"] == {"out": f"{door.address}/account", "me": "/api/me"}
    assert "hosted" not in health  # this is still their own computer
    ask("/api/ai/look", {})
    assert [one["name"] for one in ours(ask)["models"]] == ["Auto", "Auto", "Claude Opus 5.6", "GPT-6.2 Sol"]
    assert "Gladly." in "".join(what["piece"] for kind, what in say(ask) if kind == "text")
    assert ask("/api/health")[1]["data"]["left"]["pots"][0] == {"name": "Claude", "left": 200, "of": 200}
    assert door.swapped[0]["device"] in ("Mac", "Windows", "Linux")  # and not what this computer is called


def test_google_starts_in_the_browser_and_returns_to_the_app(door: Door, ask: Ask) -> None:
    address = ask("/api/sign-in", {"do": "google"})[1]["data"]["address"]
    assert address.endswith("&provider=google")
    assert "You’re signed in" in browser(door.press(address.removesuffix("&provider=google")))[2]
    assert ours(ask)["chosen"] and ours(ask)["state"] == "ready"


def test_the_pass_is_never_anywhere_but_in_its_place(door: Door, ask: Ask, maker: Maker, capfd: pytest.CaptureFixture[str]) -> None:
    began = ask("/api/sign-in", {})[1]
    back = door.press(began["data"]["address"])
    code = back.split("code=")[1].split("&")[0]
    status, at, says = browser(back)
    [held] = door.passes
    word = door.swapped[0]["code_verifier"]
    assert status == 200 and code not in at  # the code doesn't stay among the pages that were visited
    say(ask)
    door.passes.clear()
    failed = say(ask, "Another one")
    everything = json.dumps([began, says, failed, *(ask(path)[1] for path in ("/api/health", "/api/sign-in", "/api/me", "/api/designs"))]) + "".join(capfd.readouterr())
    files = b"".join(one.read_bytes() for one in maker.settings.folder.parent.rglob("*") if one.is_file())
    for secret in (held, word):
        assert secret not in everything and secret.encode() not in files


@pytest.mark.parametrize("wrong", ["state=made-up&code=x", "code=x", "", "state=&code=x", "a=1&b=2&c=3&d=4&e=5&f=6&g=7", "state=%FF&code=%FF"])
def test_nobody_else_can_end_a_sign_in(door: Door, ask: Ask, server: Server, wrong: str) -> None:
    ask("/api/sign-in", {})
    assert "That didn’t work" in browser(f"{server.address}signed-in?{wrong}")[2]
    assert ours(ask)["state"] == "signed_out"
    assert ask("/api/sign-in")[1]["data"]["waits"]  # and the right one can still come


def test_a_code_for_somebody_else_signs_nobody_in(door: Door, ask: Ask, server: Server, tmp_path: Path) -> None:
    """A website sends this browser here with a code of its own account, so that what is drawn would go there."""

    foreign = signing_in.SigningIn(Safe(Settings(tmp_path)), lambda _pass: None)
    code = door.press(foreign.begins(server.server_port)).split("code=")[1].split("&")[0]
    assert "That didn’t work" in browser(f"{server.address}signed-in?code={code}&state=whatever")[2]  # nobody has pressed "Sign in"
    ask("/api/sign-in", {})
    state = ask("/api/sign-in", {})[1]["data"]["address"].split("state=")[1]
    assert "That didn’t work" in browser(f"{server.address}signed-in?code={code}&state={state}")[2]  # even with the right state, the word isn't theirs
    assert ours(ask)["state"] == "signed_out" and not door.passes


def test_it_works_only_once_and_only_the_newest_one(door: Door, ask: Ask) -> None:
    first = door.press(ask("/api/sign-in", {})[1]["data"]["address"])
    second = door.press(ask("/api/sign-in", {})[1]["data"]["address"])
    assert "That didn’t work" in browser(first)[2]
    assert "You’re signed in" in browser(second)[2]
    assert "That didn’t work" in browser(second)[2]
    assert ours(ask)["state"] == "ready"  # what came once more has changed nothing


def test_email_sign_in_stays_in_the_app(door: Door, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("open_maker.server.opens", lambda _: pytest.fail("opened a browser"))
    entry = {"do": "email", "email": "anaya@example.com"}
    sent = ask("/api/sign-in", entry)[1]["data"]
    assert sent["waits"] and "address" not in sent and door.ticket and door.ticket not in str(sent)
    wrong = ask("/api/sign-in", {**entry, "code": "11111111"})[1]["data"]
    assert "incorrect" in wrong["trouble"] and not wrong["signed_in"]
    done = ask("/api/sign-in", {**entry, "code": "12345678"})[1]["data"]
    assert done["signed_in"] and "omapp_" not in str(done) and ours(ask)["chosen"]
    assert ask("/api/me")[1]["data"]["sells"]


def test_cancelling_an_email_code_or_changing_address_invalidates_it(door: Door, ask: Ask) -> None:
    entry = {"do": "email", "email": "anaya@example.com"}
    ask("/api/sign-in", entry)
    assert ask("/api/sign-in", {**entry, "email": "other@example.com", "code": "12345678"})[1]["data"]["trouble"]
    assert ask("/api/sign-in", {**entry, "code": "1234"})[0] == 400
    ask("/api/sign-in", {"do": "stop"})
    assert not ask("/api/sign-in", {**entry, "code": "12345678"})[1]["data"]["signed_in"]
    assert not door.passes


def test_sign_in_link_still_works_without_a_default_browser(door: Door, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(_address: str) -> bool:
        raise OSError

    monkeypatch.setattr("open_maker.server.opens", opens)
    monkeypatch.setattr("open_maker.server.webbrowser.open", missing)
    started = ask("/api/sign-in", {})[1]["data"]
    assert not started["opened"]
    assert "You’re signed in" in browser(door.press(started["address"]))[2]


def test_not_now_too_late_and_offline_are_said(door: Door, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    browser(door.press(ask("/api/sign-in", {})[1]["data"]["address"], yes=False))
    assert ask("/api/sign-in")[1]["data"] == {"signed_in": False, "waits": False, "trouble": "", "lasts": True}
    late = door.press(ask("/api/sign-in", {})[1]["data"]["address"])
    now = time.monotonic()
    monkeypatch.setattr(signing_in.time, "monotonic", lambda: now + 601)
    assert "That didn’t work" in browser(late)[2]
    assert "took a while" in ask("/api/sign-in")[1]["data"]["trouble"]
    monkeypatch.undo()
    monkeypatch.setattr("open_maker.server.opens", lambda _address: False)
    monkeypatch.setattr(signing_in, "DOOR", door.address)
    back = door.press(ask("/api/sign-in", {})[1]["data"]["address"])
    monkeypatch.setattr(signing_in, "DOOR", "http://127.0.0.1:9")
    browser(back)
    assert "Are you online?" in ask("/api/sign-in")[1]["data"]["trouble"]


def test_the_app_comes_to_the_front_and_a_browser_gets_a_link(door: Door, ask: Ask, server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    came: list[Path] = []
    monkeypatch.setattr("open_maker.outside.the_app", lambda: Path("Open Maker.app"))
    monkeypatch.setattr("open_maker.outside.to_front", lambda app: came.append(app) or True)
    assert '<a href="/">' in signs_in(ask, door) and not came
    ask("/api/sign-out", {})
    address = ask("/api/sign-in", {})[1]["data"]["address"]
    monkeypatch.setattr(server, "secret", "the-secret-of-the-app")
    assert "<a href" not in browser(door.press(address))[2]  # in the app there is no page to go to
    for _ in range(50):
        if came:
            break
        time.sleep(0.05)
    assert came == [Path("Open Maker.app")]


def test_the_way_back_answers_nothing_else(door: Door, ask: Ask, server: Server) -> None:
    where = f"{server.address}signed-in"
    assert browser(where, Host="evil.example")[0] == 403
    assert browser(f"{server.address}api/sign-in")[0] == 403  # without the cookie nobody hears that somebody signs in
    assert browser(f"{server.address}api/me")[0] == 403
    assert ask("/api/sign-in", {}, Origin="https://evil.example")[0] == 403  # and no website can begin it


def test_nothing_of_their_own_goes_to_our_server(door: Door, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {"ANTHROPIC_API_KEY": "sk-ant-theirs", "ANTHROPIC_AUTH_TOKEN": "theirs-too", "ANTHROPIC_CUSTOM_HEADERS": "Authorization: Bearer of-their-company\nX-Company: secret", "ANTHROPIC_BASE_URL": "http://127.0.0.1:9"}.items():
        monkeypatch.setenv(name, value)
    signs_in(ask, door)
    ask("/api/ai/look", {})
    say(ask)
    ask("/api/me")
    assert {path.split("?")[0].removeprefix("/-/app") for _, path, _ in door.heard} == {"/ai/v1/models", "/ai/v1/messages", "/ai/v1/left", "/me"}
    sent = json.dumps([headers for _, _, headers in door.heard])
    assert not any(one in sent for one in ("theirs", "of-their-company", "X-Company", "Authorization"))


def test_signing_out_ends_it_here_and_there(door: Door, ask: Ask, maker: Maker) -> None:
    signs_in(ask, door)
    ask("/api/sign-out", {})
    assert not door.passes and ours(ask)["state"] == "signed_out"
    assert "account" not in ask("/api/health")[1]["data"] and ask("/api/me")[1]["data"] is None
    signs_in(ask, door)
    door.shutdown()
    door.server_close()
    ask("/api/sign-out", {})  # offline: here it counts at once
    assert ours(ask)["state"] == "signed_out"


def test_whoever_is_signed_out_on_the_website_hears_it_here(door: Door, ask: Ask) -> None:
    signs_in(ask, door)
    door.passes.clear()
    assert [what["message"] for kind, what in say(ask) if kind == "trouble"] == ["You’ve been signed out of Open Maker. Sign in again to go on."]
    assert ours(ask)["state"] == "signed_out"


def test_the_row_in_the_window_never_has_the_address(door: Door, ask: Ask) -> None:
    signs_in(ask, door)
    door.me |= {"address": "anaya@example.com", "picture": "/x"}
    assert ask("/api/me")[1]["data"].keys() == {"name", "called", "plan", "largest", "again", "sells", "credits"}


def test_an_ai_of_their_own_stays_first(door: Door, ask: Ask, maker: Maker) -> None:
    maker.settings.set(api_key="sk-ant-theirs")
    assert not ours(ask)["chosen"]
    assert next(one for one in ask("/api/health")[1]["data"]["ais"] if one["chosen"])["id"] == "api-key"
    assert not door.heard  # and nobody asks our server for anything


# What a second reader found


def in_the_background(does: Any) -> tuple[threading.Thread, list[Any]]:
    came: list[Any] = []
    one = threading.Thread(target=lambda: came.append(does()), daemon=True)
    one.start()
    return one, came


def test_the_window_waits_until_everything_is_done(door: Door, ask: Ask) -> None:
    """Our server may take a few seconds for the pass. Meanwhile the window must not say that nothing came of it."""

    door.swap_ends.clear()
    back = door.press(ask("/api/sign-in", {})[1]["data"]["address"])
    browsing, came = in_the_background(lambda: browser(back))
    assert door.swap_began.wait(10)
    assert ask("/api/sign-in")[1]["data"] == {"signed_in": False, "waits": True, "trouble": "", "lasts": True}
    door.swap_ends.set()
    browsing.join(20)
    assert "You’re signed in" in came[0][2]
    assert ask("/api/sign-in")[1]["data"] == {"signed_in": True, "waits": False, "trouble": "", "lasts": True}
    assert ours(ask)["chosen"]


def test_whoever_cancels_in_the_last_moment_is_not_signed_in(door: Door, ask: Ask, maker: Maker) -> None:
    maker.settings.set(api_key="sk-ant-theirs")
    door.swap_ends.clear()
    back = door.press(ask("/api/sign-in", {})[1]["data"]["address"])
    browsing, came = in_the_background(lambda: browser(back))
    assert door.swap_began.wait(10)
    ask("/api/sign-in", {"do": "stop"})
    door.swap_ends.set()
    browsing.join(20)
    assert "That didn’t work" in came[0][2]
    assert ours(ask)["state"] == "signed_out" and not ours(ask)["chosen"]
    assert not door.passes  # and our server has forgotten the pass that nobody wanted


def test_a_refusal_of_an_old_pass_never_takes_the_new_one(door: Door, ask: Ask, maker: Maker) -> None:
    signs_in(ask, door)
    [old] = door.passes
    door.passes.clear()
    signs_in(ask, door)
    [new] = door.passes
    assert not maker.ais.ours.safe.forget(only=old)
    assert maker.ais.ours.key() == new and ours(ask)["state"] == "ready"


def test_two_open_makers_share_one_sign_in(door: Door, ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    drawer = Drawer()
    first, second = (OursAI(maker.settings, maker.plugins) for _ in range(2))
    for one in (first, second):
        one.safe._place = drawer
    first.safe.write("omapp_" + "a" * 43)
    assert second.key() == "omapp_" + "a" * 43
    first.signs_out()
    first.safe.write("omapp_" + "b" * 43)
    assert not second.safe.forget(only="omapp_" + "a" * 43)  # what it still had was refused
    assert second.key() == first.key() == drawer.read() == "omapp_" + "b" * 43


def test_the_pass_follows_nobody_to_another_address(door: Door, ask: Ask) -> None:
    signs_in(ask, door)
    other = Door()
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        door.goes_to = other.address + "/redirected"
        assert [kind for kind, _ in say(ask)].count("trouble") == 1
        ask("/api/me")
        ask("/api/ai/look", {})
        assert not other.heard
        # A browser without a pass follows the same redirect to exactly the address we set.
        assert browser(door.address + "/-/app/me?check=1")[1] == door.goes_to
    finally:
        other.shutdown()
        other.server_close()


def test_an_answer_that_nobody_understands_is_said_and_the_code_goes(door: Door, ask: Ask, capfd: pytest.CaptureFixture[str]) -> None:
    door.garbled = True
    status, at, says = browser(door.press(ask("/api/sign-in", {})[1]["data"]["address"]))
    assert status == 200 and at.endswith("/signed-in?again") and "That didn’t work" in says
    assert "try again" in ask("/api/sign-in")[1]["data"]["trouble"]
    assert "Traceback" not in "".join(capfd.readouterr())


def test_a_full_disk_leaves_no_half_sign_in(door: Door, ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(maker.ais, "anew", lambda _id: (_ for _ in ()).throw(RuntimeError("No space left")))
    _, at, _ = browser(door.press(ask("/api/sign-in", {})[1]["data"]["address"]))
    assert at.endswith("?again") and ours(ask)["state"] == "signed_out" and not door.passes


def test_after_signing_out_the_ai_from_before_answers_again(door: Door, ask: Ask, maker: Maker) -> None:
    maker.settings.set(api_key="sk-ant-theirs", ai="api-key")
    signs_in(ask, door)
    assert ours(ask)["chosen"]
    ask("/api/sign-out", {})
    assert next(one["id"] for one in ask("/api/health")[1]["data"]["ais"] if one["chosen"]) == "api-key"


def test_nobody_asks_the_keychain_for_whoever_never_signed_in(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(maker.ais.ours.safe, "_place", None)  # any question to it would be an error
    assert ours(ask)["state"] == "signed_out"
    assert ask("/api/ai/look", {})[0] == 200


def test_a_locked_keychain_is_asked_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    drawer, now = Drawer(), [100.0]
    monkeypatch.setattr(safe, "place", lambda _folder: drawer)
    monkeypatch.setattr(safe.time, "monotonic", lambda: now[0])
    Safe(Settings(tmp_path)).write("omapp_" + "x" * 43)
    one, held = Safe(Settings(tmp_path)), drawer.read()
    drawer.forget()
    assert one.read() == ""
    drawer.write(held)
    assert one.read() == ""  # not with every question of the page
    now[0] += 31
    assert one.read() == held


# Where it lies


def test_a_computer_without_a_safe_place_keeps_it_until_it_is_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(safe, "place", lambda _folder: Nowhere())
    one = Safe(Settings(tmp_path))
    one.write("omapp_" + "x" * 43)
    assert one.read() and not one.lasts and not Safe(Settings(tmp_path)).read()
    assert not any(b"omapp_" in file.read_bytes() for file in tmp_path.rglob("*") if file.is_file())


def test_the_keychain_is_told_through_its_standard_input(monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[tuple[list[str], Any]] = []

    def run(command: list[str], **how: Any) -> Any:
        ran.append((command, how.get("input")))
        return type("Done", (), {"returncode": 0, "stdout": "omapp_" + "x" * 43 + "\n"})()

    monkeypatch.setattr(safe.subprocess, "run", run)
    assert Keychain("pass").write("omapp_" + "x" * 43)
    assert not any("omapp_" in word for command, _ in ran for word in command)
    assert ran[0][1].endswith("-w omapp_" + "x" * 43 + "\n")


def test_linux_keeps_the_pass_in_the_desktop_keyring(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    secret = "omapp_" + "x" * 43
    called: list[str] = []

    def run(command: list[str], **how: Any) -> Any:
        tool, order, *args = command
        called.append(order)
        assert tool == "/usr/bin/secret-tool" and secret not in command
        assert args[-4:-1] == ["service", "Open Maker", "account"]
        assert how["input"] == (secret if order == "store" else None)
        return safe.subprocess.CompletedProcess(command, 0, secret if order == "lookup" else "")

    monkeypatch.setattr(safe.sys, "platform", "linux")
    monkeypatch.setattr(safe.subprocess, "run", run)
    keyring = REAL(tmp_path)
    assert keyring.write(secret) and REAL(tmp_path).read() == secret
    keyring.forget()
    assert called == ["store", "lookup", "lookup", "clear"]


def test_linux_can_still_sign_in_without_secret_tool(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def missing(*args: Any, **kwargs: Any) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(safe.subprocess, "run", missing)
    monkeypatch.setattr(safe, "place", lambda _: safe.SecretService("test"))
    one = Safe(Settings(tmp_path))
    one.write("omapp_" + "x" * 43)
    assert one.read() and not one.lasts and not Safe(Settings(tmp_path)).read()
    assert one.forget() and not one.read()


def test_what_does_not_look_like_a_pass_is_never_stored(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    drawer = Drawer()
    monkeypatch.setattr(safe, "place", lambda _folder: drawer)
    Safe(Settings(tmp_path)).write('x" \n delete-keychain')
    assert not drawer.read()


def test_an_open_maker_that_is_only_tried_has_its_own(tmp_path: Path) -> None:
    from open_maker.settings import usual_folder

    names = [vars(safe_place(folder)) for safe_place in (REAL,) for folder in (usual_folder(), tmp_path)]
    assert names[0] != names[1]


REAL = safe.place


@pytest.mark.skipif(sys.platform != "darwin" or not os.environ.get("GITHUB_ACTIONS"), reason="only on GitHub's Mac, never in the keychain of whoever runs the tests")
def test_a_mac_keeps_it_and_forgets_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # its own home folder, where the keychain is
    one = Keychain("a test")
    one.forget()
    assert one.read() == ""
    assert one.write("omapp_" + "y" * 43) and Keychain("a test").read() == "omapp_" + "y" * 43
    assert one.write("omapp_" + "z" * 43) and one.read() == "omapp_" + "z" * 43
    one.forget()
    assert one.read() == ""


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has this one")
def test_windows_keeps_it_and_forgets_it() -> None:
    one = CredentialStore("a test")
    one.forget()
    assert one.read() == ""
    assert one.write("omapp_" + "y" * 43) and CredentialStore("a test").read() == "omapp_" + "y" * 43
    one.forget()
    assert one.read() == ""


def test_a_waiting_message_never_follows_someone_into_a_new_account(door: Door, ask: Ask, maker: Maker) -> None:
    signs_in(ask, door)
    # As when another design is still being drawn.
    with maker.ais._one:
        waiting = maker.say({"message": "A tray"})
        ask("/api/sign-out", {})
        signs_in(ask, door)
    events_ = list(waiting)
    assert not any("/ai/" in path for _, path, _ in door.heard)
    assert any(kind == "trouble" and "again" in what["message"] for kind, what in events_)
    assert any(kind == "text" for kind, _ in say(ask))


def test_an_offline_profile_and_credits_belong_only_to_their_sign_in(door: Door, ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    signs_in(ask, door)
    ask("/api/ai/look", {})
    assert ask("/api/me")[1]["data"]["called"] == "Anaya"
    first = ask("/api/health")[1]["data"]
    assert first["left"]["pots"]

    def offline(*args: Any, **kwargs: Any) -> None:
        raise OSError

    monkeypatch.setattr("open_maker.ai.ours_ai.at_the_door", offline)
    assert ask("/api/me")[1]["data"]["called"] == "Anaya"
    # Another instance using the same settings has replaced the pass.
    maker.ais.ours.safe.write("omapp_" + "b" * 43)
    assert ask("/api/me")[1]["data"] is None
    after = ask("/api/health")[1]["data"]
    assert "left" not in after and after["account"] != first["account"]


def test_a_message_from_an_older_window_needs_confirmation_after_an_account_change(ask: Ask, door: Door) -> None:
    signs_in(ask, door)
    session = ask("/api/health")[1]["data"]["account"]["session"]
    ask("/api/sign-out", {})
    signs_in(ask, door)
    assert ask("/api/say", {"message": "A tray", "session": session})[0] == 409
    assert not any("/ai/" in path for _, path, _ in door.heard)

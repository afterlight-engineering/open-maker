"""Who is let in: the page of the person, and neither another user of this computer nor what hides in a file."""

from __future__ import annotations

import contextlib
import http.client
import re
import socket
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

import pytest
from conftest import LEADS_OUT, Ask

from open_maker import __main__
from open_maker.brought import MAX_NAME_BYTES, plain
from open_maker.engine.errors import MakerError
from open_maker.paths import stays, within
from open_maker.roots import FIRST
from open_maker.server import Maker, Server
from open_maker.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def knock(server: Server, path: str, method: str = "GET", body: bytes | None = None, **headers: str) -> http.client.HTTPResponse:
    """As a program does it that nobody let in: no cookie, unless it is given one."""

    line = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    line.request(method, path, body, {name.replace("_", "-"): value for name, value in headers.items()})
    answer = line.getresponse()
    answer.said = answer.read()  # type: ignore[attr-defined]
    return answer


def addresses() -> set[str]:
    """Every address that stands in the code, with something in the place of what changes."""

    found = set()
    for file in (ROOT / "open_maker").rglob("*.py"):
        found |= set(re.findall(r'"(/api/[a-z/-]+)', file.read_text(encoding="utf-8")))
    return found | {"/", "/index.html", "/open/a-design", "/open/a-design.js", "/api/designs/a/1.stl", "/nothing"}


def test_no_address_answers_somebody_who_was_not_let_in(server: Server) -> None:
    assert len(addresses()) > 25
    for path in sorted(addresses()):
        assert knock(server, path).status == 403, path
        assert knock(server, path, "POST", b"{}", Content_Type="application/json").status == 403, path
        assert knock(server, path, Cookie=f"open-maker-{server.server_port}=guessed").status == 403, path
    assert b"This browser isn't known yet" in knock(server, "/").said  # type: ignore[attr-defined]
    assert not list(server.maker.designs.folder.glob("*/design.json"))


def cookie_of(answer: http.client.HTTPResponse) -> str:
    whole = answer.getheader("Set-Cookie") or ""
    assert "HttpOnly" in whole and "SameSite=Strict" in whole and "Path=/;" in whole
    return whole.split(";")[0]


def test_a_browser_is_let_in_once_and_known_after_that(server: Server, maker: Maker) -> None:
    begins = urllib.parse.urlsplit(server.way_in(once=True))
    first = knock(server, f"{begins.path}?{begins.query}", Sec_Fetch_Site="none")
    assert first.status == 303 and first.getheader("Location") == "/"  # the word stays in no list of visited pages
    known = cookie_of(first)
    assert knock(server, "/api/health", Cookie=known).status == 200 and knock(server, "/", Cookie=f"other=1; {known}").status == 200
    assert knock(server, f"{begins.path}?{begins.query}").status == 403  # every user can see with which address a browser is started
    second = urllib.parse.urlsplit(server.way_in(once=True)).query
    assert knock(server, f"/?{second}", Cookie=known).status == 303 and knock(server, f"/?{second}").status == 403  # used up by a browser that was known, too
    in_the_terminal = urllib.parse.urlsplit(server.way_in()).query
    assert knock(server, f"/?{in_the_terminal}").status == knock(server, f"/?{in_the_terminal}").status == 303
    again = Server(0, Maker(maker.designs.folder, maker.settings.folder))  # the next start
    assert again.key == server.key and again.way_in() != server.way_in()
    again.server_close()


@pytest.mark.parametrize("name", ["page.key", "mark.key"])
def test_a_key_with_nothing_in_it_is_made_anew(tmp_path: Path, name: str) -> None:
    file = tmp_path / name
    for nothing in ("", " \n", "\x1f", "abc"):
        file.write_text(nothing, encoding="utf-8")
        key = Settings(tmp_path)._key(name)
        assert len(key) == 64 and file.read_text(encoding="utf-8") == key and Settings(tmp_path)._key(name) == key


def test_an_empty_cookie_lets_nobody_in(maker: Maker) -> None:
    (maker.settings.folder / "page.key").write_text("", encoding="utf-8")
    server = Server(0, maker)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert knock(server, "/api/health", Cookie=f"open-maker-{server.server_port}=").status == 403
    finally:
        server.shutdown()
        server.server_close()


def test_a_word_leads_only_to_our_own_page(server: Server) -> None:
    word = urllib.parse.urlsplit(server.way_in()).query
    for path in ("//evil.example/", "/\\evil.example", "/open/../x", "/api/health", "/open/a-design%0d%0aX"):
        assert knock(server, f"{path}?{word}").getheader("Location") == "/", path
    assert knock(server, f"/open/a-design?{word}").getheader("Location") == "/open/a-design"
    assert knock(server, f"/?{word}", Origin="https://evil.example").status == 403 and knock(server, f"/?{word}", Sec_Fetch_Site="cross-site").status == 403


def test_the_page_of_an_older_version_comes_in_once_after_an_update(maker: Maker, tmp_path: Path) -> None:
    server = Server(0, maker)
    server.expects_its_page()
    assert not server.waits_for_its_page()  # an ordinary start, however it was started
    before = tmp_path / "home" / "previous" / "open_maker"
    before.mkdir(parents=True)
    maker.updates.home = tmp_path / "home"
    (before / "paths.py").touch()
    server.expects_its_page()
    assert not server.waits_for_its_page()  # the one before knew words, so its page has a cookie
    (before / "paths.py").unlink()
    server.expects_its_page()
    assert server.waits_for_its_page() and server.waits_for_its_page()
    server._page_until = time.monotonic() - 1
    assert not server.waits_for_its_page()
    server.server_close()
    later = Server(0, maker)  # now the key was there already
    later.expects_its_page()
    assert not later.waits_for_its_page()
    later.server_close()


def test_a_second_one_never_shares_the_address(maker: Maker) -> None:
    first = Server(0, maker)
    with pytest.raises(OSError):
        Server(first.server_port, maker)
    first.server_close()


# What hides in a file


def test_a_file_that_could_not_be_kept_is_not_read_as_the_next_request(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: Any) -> None:
        raise OSError("The disk is full")

    monkeypatch.setattr(server.maker.brought, "take_in", full)
    hidden = f"GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nCookie: {server.cookie}\r\nConnection: close\r\n\r\n".encode()
    head = f"POST /api/files HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nCookie: {server.cookie}\r\nContent-Type: application/octet-stream\r\nX-File-Name: a.stl\r\nContent-Length: {len(hidden)}\r\n\r\n"
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=10) as line:
        line.sendall(head.encode() + hidden)
        said = b""
        try:
            while piece := line.recv(65536):
                said += piece
        except ConnectionResetError:
            pass  # it closed the line without reading the rest
    assert said.count(b"HTTP/1.1 ") <= 1 and b"HTTP/1.1 200" not in said and b'"designs"' not in said


def test_who_is_refused_hears_why_whatever_they_send_along(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    """Up to 0.1.6 the answer got lost on Windows now and then: the line was closed while the rest was still on its way."""

    for size in (2, 300_000):
        for _ in range(40):
            assert knock(server, "/api/new", "POST", b"x" * size, Content_Type="application/json").status == 403
    monkeypatch.setattr("open_maker.server.REST_SECONDS", 0.3)
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=10) as line:  # and who never comes to an end is not waited for
        line.sendall(f"POST /api/new HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nContent-Length: 1000000\r\n\r\nx".encode())
        begun, said = time.monotonic(), b""
        with contextlib.suppress(ConnectionError):
            while piece := line.recv(65536):
                said += piece
            while time.monotonic() - begun < 5:
                line.sendall(b"x")
                time.sleep(0.02)
        assert said.startswith(b"HTTP/1.1 403 ") and time.monotonic() - begun < 3


def test_whatever_goes_wrong_the_line_is_closed(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    def breaks(*_: Any, **__: Any) -> None:
        raise ValueError("Nobody thought of this")

    monkeypatch.setattr(server.maker, "listed", breaks)
    monkeypatch.setattr(server.maker, "post", breaks)
    for answer in (knock(server, "/api/designs", Cookie=server.cookie), knock(server, "/api/new", "POST", b"{}", Cookie=server.cookie, Content_Type="application/json")):
        assert answer.status == 500 and answer.getheader("Connection") == "close" and b"Nobody thought" not in answer.said  # type: ignore[attr-defined]


@pytest.mark.parametrize("name", ["\u0958" * 48 + ".stl", "\U0001f600" * 99 + ".stl", "a" * 300 + ".stl", "x" * 90 + "." + "\u0958" * 11])
def test_a_name_fits_on_every_disk(name: str) -> None:
    kept = plain(name)
    assert len(kept.encode()) <= MAX_NAME_BYTES and len(kept) <= 100 and "." in kept


# Paths from elsewhere


@pytest.mark.parametrize("path", LEADS_OUT)
def test_a_path_that_leads_out_is_refused_on_every_system(tmp_path: Path, path: str) -> None:
    assert not stays(path)
    with pytest.raises(MakerError):
        within(tmp_path, path)


def test_ordinary_paths_are_taken(tmp_path: Path) -> None:
    for path in ("README.md", "skills/fits/SKILL.md", ".mcp.json", "a b/c-d_e.md", "console.md", "Größe/ß.txt", "com.md", "v1.2/x"):
        assert stays(path) and within(tmp_path, path) == tmp_path / path
    assert not stays(None) and not stays(3)


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a right there")
def test_a_link_on_the_way_is_not_followed_out(tmp_path: Path) -> None:
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "link").symlink_to(tmp_path)
    with pytest.raises(MakerError):
        within(tmp_path / "in", "link/out.txt")


def test_no_folder_from_elsewhere_leads_out_of_the_designs(maker: Maker, tmp_path: Path) -> None:
    """The place where a deleted design lay stands in a file, and the file may come from a stranger."""

    (maker.designs.folder / "cups").mkdir(parents=True)
    (tmp_path / "out").mkdir()
    assert maker.designs._inside(FIRST, "cups") == maker.designs.folder / "cups"
    for path in (*LEADS_OUT[1:], "cups\\..\\..\\out", str(tmp_path / "out"), (tmp_path / "out").as_posix()):
        with pytest.raises(MakerError):
            maker.designs._inside(FIRST, path)


def server_page() -> Path:
    from open_maker.server import PAGE

    return PAGE.resolve()


def test_the_page_is_found_only_among_our_files(ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    looked: list[str] = []
    real = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: (looked.append(str(self)), real(self, strict))[1])
    for path in ("/%5C%5Cevil%5Cshare%5Cx", "//evil/share/x", "/C:/Windows/win.ini", "/..%5C..%5Cserver.py", "/%2e%2e/server.py"):
        status, page = ask(path)
        assert status == 200 and b"<!doctype html>" in page.lower()[:200], path
    ours = str(server_page())
    assert not [one for one in looked if ("evil" in one or "win.ini" in one or "server.py" in one) and not one.startswith(ours)]


# What runs on somebody's computer while it is installed


def test_everything_that_builds_open_maker_has_its_version() -> None:
    import tomllib

    about = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pinned = [*about["build-system"]["requires"], *about["tool"]["uv"]["build-constraint-dependencies"]]
    assert all(re.fullmatch(r"[a-z-]+==[\d.]+", one) for one in pinned), pinned
    # hatchling 1.33.0, and what it asks for itself, also when it builds for the folder that is being worked in
    assert {one.split("==")[0] for one in pinned} == {"hatchling", "editables", "packaging", "pathspec", "pluggy", "tomlkit", "trove-classifiers"}


def test_the_address_in_the_terminal_lets_one_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    opened: list[str] = []
    monkeypatch.setattr("sys.argv", ["open-maker", "--port", "0", "--designs", str(tmp_path / "d"), "--settings", str(tmp_path / "s")])
    monkeypatch.setattr("open_maker.__main__.webbrowser.open", opened.append)
    monkeypatch.setattr(Server, "serve_forever", lambda self: time.sleep(0.6))
    monkeypatch.setattr("open_maker.__main__.signal.signal", lambda *_: None)
    assert __main__.main() == 0
    (address,) = re.findall(r"http://127\.0\.0\.1:\d+/\?word=[\w-]+", capsys.readouterr().out)
    assert len(opened) == 1 and opened[0].startswith(address.split("?")[0] + "?word=") and opened[0] != address

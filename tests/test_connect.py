"""`open-maker connect` and `disconnect`, in made-up home folders. No real settings are read or written."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import needs_links

from open_maker import __main__, connect
from open_maker.connect import AGENTS, NAME, Json, Toml, Unclear, Yaml
from open_maker.settings import usual_folder

WRITTEN = [agent for agent in AGENTS if agent.form]
BY_HAND = {agent.id for agent in AGENTS if not agent.form}
ENTRY = {"command": "/opt/open maker/open-maker", "args": ["mcp"], "timeout": 300, "enabled": True}
NAMED = {"name": NAME, **ENTRY}

JSONS = {
    "new": "",
    "empty": "{}",
    "with others": '{\n  "theme": "dark",\n  "mcpServers": {\n    "github": {\n      "command": "npx",\n      "args": ["-y", "x"]\n    }\n  }\n}\n',
    "others elsewhere": '{\n\t"theme": "dark"\n}',
    "an empty place": '{\n    "mcpServers": {},\n    "z": 1\n}\n',
    "comments": '// mine\n{\n  // the servers\n  "mcpServers": {\n    // {"open-maker": {}} was here\n    "a": { "url": "https://a.example/x" }, /* } */\n  },\n}\n',
    "only a comment inside": '{\n  "mcpServers": {\n    // none yet\n  }\n}\n',
    "json5": "{\n  gateway: { mode: 'local', port: 0x10 },\n  mcpServers: { 'it\\'s': { url: 'https://a' } },\n}\n",
    "one line": '{"mcpServers": {"a": {"command": "b"}}, "c": [1, {"d": null}]}',
    "windows": '{\r\n  "a": "\\"}{",\r\n  "mcpServers": {\r\n    "b": {}\r\n  }\r\n}\r\n',
}
TOMLS = {
    "new": "",
    "with others": 'model = "x"\n\n[mcp_servers.github]\ncommand = "npx"\n\n[mcp_servers.github.env]\nA = "1"\n',
    "comments": '# mine\nmodel = "x" # why\n\n# [mcp_servers.open-maker]\n[projects."/a b"]\ntrust = "yes"\n# the end\n',
    "many lines": 'said = """\n[b.c]\nno = 1\n"""\nlist = [\n  [1],\n]\n',
    "no end of line": "[a]\nb = 1",
    "windows": "[a]\r\nb = 1\r\n",
}
LISTS = {
    "new": "",
    "with others": 'a = 1\n\n[[mcp_servers]]\nname = "b"\ncommand = "c"\n\n[mcp_servers.env]\nA = "1"\n\n[other]\nx = 2\n',
    "an empty list": "a = 1\nmcp_servers = []\n\n[other]\nx = 2\n",
    "comments": "# mine\na = 1 # why\n",
}
YAMLS = {
    "new": "",
    "with others": "model: x\nmcp_servers:\n  github:\n    command: npx\n    args: [-y, x]\nother:\n  - a\n  - b\n",
    "others elsewhere": "---\nmodel:\n  name: 'x: y'\nlist:\n- one\n- two\ntext: |\n  mcp_servers:\n    open-maker: no\n",
    "comments": "# mine\nmcp_servers: # the servers\n    # none of ours\n    a:\n        url: https://a # why\n\n# the end\nz: 1\n",
    "an empty place": "a: 1\nmcp_servers: {}\nb: 2\n",
    "windows": "a: 1\r\nmcp_servers:\r\n  b:\r\n    url: c\r\n",
}
FORMS = [
    *(pytest.param(Json("mcpServers"), ENTRY, text, id=f"json, {name}") for name, text in JSONS.items()),
    *(pytest.param(Json("mcp", "servers"), ENTRY, text, id=f"json, deeper, {name}") for name, text in JSONS.items()),
    *(pytest.param(Toml("mcp_servers"), ENTRY, text, id=f"toml, {name}") for name, text in TOMLS.items()),
    *(pytest.param(Toml("mcp_servers", listed=True), NAMED, text, id=f"toml, a list, {name}") for name, text in LISTS.items()),
    *(pytest.param(Yaml("mcp_servers"), ENTRY, text, id=f"yaml, {name}") for name, text in YAMLS.items()),
]


@pytest.fixture(autouse=True)
def _a_home_of_its_own(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "home").mkdir()
    for agent in AGENTS:
        monkeypatch.delenv(agent.moved_by[0] or "NOTHING", raising=False)
    monkeypatch.delenv("OPEN_MAKER_HOME", raising=False)


def run(*words: str, monkeypatch: pytest.MonkeyPatch, says: str | None = None) -> int:
    def answer(_question: str) -> str:
        if says is None:
            raise EOFError
        return says

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(sys, "argv", ["open-maker", *words])
    return __main__.main()


# The forms


@pytest.mark.parametrize(("form", "entry", "text"), FORMS)
def test_our_entry_goes_in_and_out_and_nothing_else_changes(form: connect.Form, entry: dict, text: str) -> None:
    made = form.missing(text)
    there = form.put(text, entry)
    assert form.find(text) is None
    assert form.find(there)["command"] == ENTRY["command"]
    assert form.put(there, entry) == there  # again, and nothing happens
    at = 0
    for line in text.splitlines():  # every line of theirs is still there, in its order. Only an empty place opens up
        if line.strip() not in ("{}", '"mcpServers": {},', "mcp_servers: {}", "mcp_servers = []") and not line.strip().startswith(('{"mcp', "mcpServers: {")):
            at = there.index(line, at) + len(line)
    changed = form.put(there, {**entry, "command": "/elsewhere"})
    assert form.find(changed)["command"] == "/elsewhere"
    assert form.put(changed, entry) == there
    assert form.take(there, made).strip() == (text.strip() or ("{}" if isinstance(form, Json) else ""))


def test_what_the_agents_themselves_would_read() -> None:
    there = Json("mcp", "servers").put(JSONS["with others"], ENTRY)
    assert json.loads(there)["mcp"]["servers"] == {NAME: ENTRY} and json.loads(there)["theme"] == "dark"
    there = Toml("mcp_servers").put(TOMLS["with others"], ENTRY)
    assert tomllib.loads(there)["mcp_servers"] == {"github": {"command": "npx", "env": {"A": "1"}}, NAME: ENTRY}
    for text in LISTS.values():
        assert tomllib.loads(Toml("mcp_servers", listed=True).put(text, NAMED))["mcp_servers"][-1] == NAMED
    there = Yaml("mcp_servers").put(YAMLS["with others"], ENTRY)
    assert there == YAMLS["with others"].replace("mcp_servers:\n", 'mcp_servers:\n  open-maker:\n    command: "/opt/open maker/open-maker"\n    args: ["mcp"]\n    timeout: 300\n    enabled: true\n')


@pytest.mark.parametrize(
    ("form", "text"),
    [
        (Json("mcpServers"), '{"a": 1'), (Json("mcpServers"), '{"a" 1}'), (Json("mcpServers"), "[]"), (Json("mcpServers"), '{"mcpServers": []}'), (Json("mcpServers"), '{"a": "b\n"}'), (Json("mcpServers"), "{} {}"), (Json("mcpServers"), "{/* }"),
        (Toml("mcp_servers"), "a = \n"), (Toml("mcp_servers"), 'mcp_servers = { a = { command = "b" } }\n'), (Toml("mcp_servers"), "[a]\n[a]\n"),
        (Toml("mcp_servers", listed=True), 'mcp_servers = [{ name = "a" }]\n'), (Toml("mcp_servers", listed=True), "[mcp_servers.a]\n"),
        (Yaml("mcp_servers"), "a: 1\n\tb: 2\n"), (Yaml("mcp_servers"), "{a: 1}\n"), (Yaml("mcp_servers"), "mcp_servers: {a: {url: b}}\n"), (Yaml("mcp_servers"), "what is this\n"), (Yaml("mcp_servers"), 'a: "b\nc: 1\n'),
        (Yaml("mcp_servers"), "mcp_servers:\n- a\n"), (Yaml("mcp_servers"), "a: 1\n---\nb: 1\n"),
    ],
)  # fmt: skip
def test_what_is_broken_or_written_another_way_is_left_alone(form: connect.Form, text: str) -> None:
    with pytest.raises(Unclear):
        form.put(text, ENTRY)


def test_what_the_agent_added_to_our_entry_stays_and_goes_with_it() -> None:
    form = Toml("mcp_servers")
    text = form.put("a = 1\n", ENTRY) + '\n[mcp_servers.open-maker.tools.look]\napproval_mode = "approve"\n\n[b]\nc = 1\n'
    again = form.put(text, {**ENTRY, "command": "/elsewhere"})
    assert tomllib.loads(again)["mcp_servers"][NAME]["tools"] == {"look": {"approval_mode": "approve"}}
    assert tomllib.loads(form.take(again, 0)) == {"a": 1, "b": {"c": 1}}
    kiro = Json("mcpServers")
    text = kiro.put("", ENTRY).replace('"timeout"', '"autoApprove": ["look"], "timeout"')
    assert kiro.find(kiro.put(text, {**ENTRY, "command": "/elsewhere"}))["autoApprove"] == ["look"]


# The command


def _closed(file: Path) -> bool:
    """To others. On Windows the home folder is closed to them, with all that is in it."""

    return sys.platform == "win32" or file.stat().st_mode & 0o777 == 0o600


def test_claude_desktop_is_found_where_it_keeps_its_settings_on_windows(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(connect.sys, "platform", "win32")
    monkeypatch.setattr(connect, "ELSEWHERE", connect.ON_WINDOWS)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    claude = next(agent for agent in AGENTS if agent.id == "claude-desktop")
    for folder in ("Roaming/Claude", "Local/Packages/Claude_abc/LocalCache/Roaming/Claude", "Local/Claude-Data/claude_abc"):  # the newest place counts most
        (tmp_path / folder).mkdir(parents=True)
        assert connect._file(claude) == tmp_path / folder / "claude_desktop_config.json"
    (tmp_path / "Local/Claude-Data/claude_other").mkdir()
    (tmp_path / "Local/Claude-Data/claude_other/claude_desktop_config.json").write_text("{}")  # of two, the one that is in use
    assert connect._file(claude).parent.name == "claude_other"


@pytest.mark.parametrize("agent", WRITTEN, ids=lambda agent: agent.id)
def test_each_agent_is_connected_and_let_go(agent: connect.Agent, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    file = connect._file(agent)
    assert run("connect", agent.id, "--yes", monkeypatch=monkeypatch) == 0
    said = capsys.readouterr().out
    assert str(file) in said and NAME in said and _closed(file)
    entry = agent.form.find(file.read_text())
    starts = entry.get("command", entry.get("cmd"))
    starts = starts if isinstance(starts, list) else [starts, *(entry.get("args") or ["mcp"])]
    assert Path(starts[0]).is_file() and starts[-1] == "mcp"
    assert run("connect", agent.id, monkeypatch=monkeypatch) == 0  # it does not even ask
    assert "already" in capsys.readouterr().out
    assert run("connect", monkeypatch=monkeypatch) == 0
    assert any(line.split()[0] == agent.id and line.endswith("connected") for line in capsys.readouterr().out.splitlines() if line.strip())
    assert run("disconnect", agent.id, "--yes", monkeypatch=monkeypatch) == 0
    assert not file.exists()
    assert not list((usual_folder() / "connected").iterdir())


@needs_links
def test_disconnect_leaves_the_file_as_it_was(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    kept = tmp_path / "dotfiles.json"  # some keep their settings elsewhere, with a link
    kept.write_text(JSONS["comments"])
    kept.chmod(0o640)
    file = Path.home() / ".cursor/mcp.json"
    file.parent.mkdir()
    file.symlink_to(kept)
    assert run("connect", "cursor", "--yes", monkeypatch=monkeypatch) == 0
    copy = next((usual_folder() / "connected").glob("*-dotfiles.json"))
    assert copy.read_text() == JSONS["comments"] and copy.stat().st_mode & 0o777 == 0o600
    monkeypatch.setattr(connect, "_start", lambda _given: ("/a/newer/open-maker", ["mcp"]))
    assert run("connect", "cursor", "--yes", monkeypatch=monkeypatch) == 0
    assert "/a/newer/open-maker" in kept.read_text() and copy.read_text() == JSONS["comments"]
    assert run("disconnect", "cursor", "--yes", monkeypatch=monkeypatch) == 0
    assert file.is_symlink() and kept.read_text() == JSONS["comments"] and kept.stat().st_mode & 0o777 == 0o640


def test_what_changed_meanwhile_stays(monkeypatch: pytest.MonkeyPatch) -> None:
    file = Path.home() / ".gemini/settings.json"
    file.parent.mkdir()
    file.write_bytes(b'{\n  "a": 1\n}\n')
    run("connect", "gemini", "--yes", monkeypatch=monkeypatch)
    file.write_bytes(file.read_bytes().replace(b'"a": 1', b'"a": 2'))
    run("disconnect", "gemini", "--yes", monkeypatch=monkeypatch)
    assert file.read_bytes() == b'{\n  "a": 2\n}\n'  # and its line ends are the same on every system


def test_it_asks_once_and_a_no_writes_nothing(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    file = Path.home() / ".codex/config.toml"
    for no in ("", "no", None):
        assert run("connect", "codex", monkeypatch=monkeypatch, says=no) == 1
        assert not file.parent.exists()
    assert '    + [mcp_servers.open-maker]\n    + command = "' in capsys.readouterr().out
    assert run("connect", "codex", monkeypatch=monkeypatch, says="yes") == 0
    before = file.read_text()
    assert run("disconnect", "codex", monkeypatch=monkeypatch, says="no") == 1 and file.read_text() == before


def test_a_broken_file_is_left_alone_and_the_lines_are_printed(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    file = Path.home() / ".copilot/mcp-config.json"
    file.parent.mkdir()
    file.write_text('{"mcpServers": {')
    assert run("connect", "vscode", "--yes", monkeypatch=monkeypatch) == 1
    said = capsys.readouterr().out
    assert file.read_text() == '{"mcpServers": {' and "leaves" in said and "Line 1" in said
    assert json.loads(said[said.index("{\n") :])["mcpServers"][NAME]["args"] == ["mcp"]
    run("connect", monkeypatch=monkeypatch)
    assert capsys.readouterr().out.count("its settings can't be read") == 2  # Copilot CLI has the same file


@pytest.mark.parametrize("name", sorted(BY_HAND))
def test_where_the_documentation_leaves_it_open_the_lines_are_printed(name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert run("connect", name, "--yes", monkeypatch=monkeypatch) == 1
    said = capsys.readouterr().out
    assert NAME in said and '"mcp"' in said and "<" not in said
    assert not any(Path.home().rglob("*"))
    assert run("disconnect", name, "--yes", monkeypatch=monkeypatch) == 1


def test_a_variable_that_moves_an_agents_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "work"))
    monkeypatch.setenv("CLINE_MCP_SETTINGS_PATH", str(tmp_path / "work/cline.json"))
    for name in ("codex", "cline"):
        run("connect", name, "--yes", monkeypatch=monkeypatch)
    assert {file.name for file in (tmp_path / "work").iterdir()} == {"config.toml", "cline.json"}


def test_opencode_may_have_its_settings_with_comments(monkeypatch: pytest.MonkeyPatch) -> None:
    file = Path.home() / ".config/opencode/opencode.jsonc"
    file.parent.mkdir(parents=True)
    file.write_text("{\n  // mine\n}\n")
    run("connect", "opencode", "--yes", monkeypatch=monkeypatch)
    assert [one.name for one in file.parent.iterdir()] == ["opencode.jsonc"] and "// mine" in file.read_text()


def test_another_folder_for_the_designs_goes_along(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    run("connect", "cursor", "--yes", "--designs", str(tmp_path / "d"), monkeypatch=monkeypatch)
    entry = json.loads((Path.home() / ".cursor/mcp.json").read_text())["mcpServers"][NAME]
    assert entry["args"][-3:] == ["mcp", "--designs", str((tmp_path / "d").resolve())]


def test_an_installed_one_is_named_so_that_it_outlasts_an_update(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    lasting = tmp_path / "current/.venv/bin/open-maker"
    lasting.parent.mkdir(parents=True)
    lasting.touch()
    monkeypatch.setenv("OPEN_MAKER_HOME", str(tmp_path))
    run("connect", "claude-code", "--yes", monkeypatch=monkeypatch)
    assert json.loads((Path.home() / ".claude.json").read_text())["mcpServers"][NAME] == {"type": "stdio", "command": str(lasting), "args": ["mcp"]}


@pytest.mark.parametrize("words", [["connect", "nobody"], ["disconnect"], ["dance"], ["connect", "codex", "cursor"]])
def test_what_it_does_not_know_it_says(words: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    assert run(*words, monkeypatch=monkeypatch) == 2


def test_the_table() -> None:
    assert len({agent.id for agent in AGENTS}) == len(AGENTS) == 21
    assert {"trae", "dsh"} == BY_HAND
    assert all(agent.paste for agent in AGENTS if not agent.form)
    source = Path(connect.__file__).read_text(encoding="utf-8").split("AGENTS = (")[1].splitlines()
    for number, line in enumerate(source):  # above each one stands where that comes from
        if line.startswith("    Agent("):
            above = next(part for part in reversed(source[:number]) if "https://" in part or part.startswith("    Agent("))
            assert "https://" in above, line

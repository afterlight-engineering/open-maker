"""The plugin for Claude in `claude-plugin`: its files, and its small launcher with the real `open-maker mcp` behind it. Nothing here asks Claude."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import venv
from collections.abc import Callable
from fnmatch import fnmatch
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from open_maker import __version__, mcp_slices
from open_maker.mcp_server import ABOUT, TOOLS

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "claude-plugin"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not on this computer")
HELLO = {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "claude-code", "version": "1"}}
Speak = Callable[..., list[dict[str, Any]]]


def text(name: str) -> str:
    return (PLUGIN / name).read_text(encoding="utf-8")


# The launcher


@pytest.fixture
def speak(tmp_path: Path) -> Speak:
    """Starts it as Claude does, says all of these, one in each line, and closes the line. The home folder is an empty one."""

    home = tmp_path / "somebody"
    home.mkdir()
    around = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "LOCALAPPDATA": str(home / "AppData" / "Local")}

    def say(*messages: tuple[str, dict[str, Any]] | str) -> list[dict[str, Any]]:
        lines = [one if isinstance(one, str) else json.dumps({"jsonrpc": "2.0", "id": at, "method": one[0], "params": one[1]}) for at, one in enumerate(messages, 1)]
        done = subprocess.run([str(NODE), str(PLUGIN / "server.mjs")], input="".join(f"{line}\n" for line in lines), env=around, cwd=home, capture_output=True, encoding="utf-8", timeout=60, check=False)
        assert done.returncode == 0 and not done.stderr, done.stderr
        return [json.loads(line) for line in done.stdout.splitlines()]

    say.home = home  # type: ignore[attr-defined]
    return say


def install(home: Path) -> None:
    """Open Maker where its installers put it, only that it is the one of this folder, with designs and settings of its own."""

    where = ["--designs", str(home / "designs"), "--settings", str(home / "settings")]
    if sys.platform != "win32":
        command = home / ".open-maker" / "open-maker"
        command.parent.mkdir()
        command.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I -m open_maker "$@" {" ".join(where)}\n')
        command.chmod(0o755)
        return
    app = home / "AppData/Local/Programs/open-maker-app/resources/open-maker"
    venv.create(app, with_pip=False)
    (app / "Scripts").rename(app / "python")  # as it is called in the app
    ours = [str(ROOT), *(one for one in sys.path if one.endswith("site-packages"))]
    (app / "Lib/site-packages/open_maker_where.py").write_text(f"import sys\nsys.path[:0] = {ours!r}\nsys.argv += {where!r}\nfrom open_maker.__main__ import main\nraise SystemExit(main())\n", encoding="utf-8")


@needs_node
def test_claude_speaks_with_the_open_maker_that_is_installed(speak: Speak) -> None:
    home = speak.home  # type: ignore[attr-defined]
    install(home)
    hello, tools = speak(("initialize", HELLO), ("tools/list", {}))
    assert hello["result"]["serverInfo"] == {"name": "open-maker", "title": "Open Maker", "version": __version__}
    assert hello["result"]["instructions"] == ABOUT and tools["result"]["tools"] == TOOLS
    assert not (home / "settings").exists()  # nothing was started yet: Claude only looked


@needs_node
def test_claude_can_read_the_installed_slicing_guide_before_starting_a_design(speak: Speak) -> None:
    home = speak.home  # type: ignore[attr-defined]
    install(home)
    uri = "open-maker://how-to-slice"
    _, listed, page = speak(("initialize", HELLO), ("resources/list", {}), ("resources/read", {"uri": uri}))
    assert uri in {item["uri"] for item in listed["result"]["resources"]}
    [content] = page["result"]["contents"]
    assert content["uri"] == uri and content["mimeType"] == "text/markdown"
    assert content["text"] == (ROOT / "open_maker/ai/how-to-slice.md").read_text(encoding="utf-8")
    assert uri in text("skills/design-for-3d-printing/SKILL.md")
    assert not (home / "settings").exists()


def test_slicing_example_uses_the_public_tool_arguments() -> None:
    guide = (ROOT / "open_maker/ai/how-to-slice.md").read_text(encoding="utf-8")
    calls = json.loads(guide.split("```json\n")[1].split("```")[0])
    assert [call["name"] for call in calls] == ["plan_slice", "slice", "slice_status", "open_window"]
    tools = {tool["name"]: tool["inputSchema"] for tool in TOOLS}
    for call in calls:
        name, args = call["name"], call["arguments"]
        assert set(tools[name]["required"]) <= args.keys() <= tools[name]["properties"].keys()
        mcp_slices.validate(name, args)


@needs_node
@pytest.mark.skipif(sys.platform == "darwin" and Path("/Applications/Open Maker.app").exists(), reason="the app is on this Mac, and the plugin says so")
def test_without_open_maker_it_says_where_to_get_it(speak: Speak) -> None:
    said = speak(("initialize", HELLO), ("tools/list", {}), ("tools/call", {"name": "how_to_get_open_maker", "arguments": {}}), ("tools/call", {"name": "draw"}), ("ping", {}), ("server/discover", {}), "what?", "", '{"jsonrpc": "2.0", "method": "notifications/initialized"}')
    assert [one["id"] for one in said] == [1, 2, 3, 4, 5, 6, None]
    hello, tools, asked, unknown, ping, newer, junk = said
    assert hello["result"]["protocolVersion"] == "2025-11-25" and "isn't installed" in hello["result"]["instructions"]
    [tool] = tools["result"]["tools"]
    assert tool["name"] == "how_to_get_open_maker" and tool["title"] and tool["annotations"]["readOnlyHint"] is True
    for one, failed in ((asked, False), (unknown, True)):
        assert one["result"]["isError"] is failed
        assert re.findall(r"https?://\S+", one["result"]["content"][0]["text"]) == ["https://open-maker.app/"]  # there, and nowhere else
    assert ping["result"] == {} and newer["error"]["code"] == -32601 and junk["error"]["code"] == -32700


@needs_node
def test_it_speaks_the_revision_that_was_asked_for(speak: Speak) -> None:
    [old, unknown] = speak(("initialize", {**HELLO, "protocolVersion": "2025-06-18"}), ("initialize", {**HELLO, "protocolVersion": "2031-01-01"}))
    assert old["result"]["protocolVersion"] == "2025-06-18" and unknown["result"]["protocolVersion"] == "2025-11-25"


def test_it_looks_where_the_installers_put_it() -> None:
    app = json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
    assert f'"{app["name"]}", "resources", "open-maker", "python", "python.exe"' in text("server.mjs")
    assert '"python", "python.exe"' in (ROOT / "desktop/src/inside.ts").read_text(encoding="utf-8")
    assert 'home="$HOME/.open-maker"' in (ROOT / "install.sh").read_text(encoding="utf-8")


def test_it_can_only_start_open_maker() -> None:
    """What the README promises: it fetches nothing and has nothing of others."""

    code = text("server.mjs")
    assert set(re.findall(r'^import .* from "([^"]+)";$', code, re.MULTILINE)) == {"node:child_process", "node:fs", "node:os", "node:path", "node:readline"}
    assert code.count("import") == code.count("\nimport ") and not re.search(r"\bfetch\(|\beval\(|\bFunction\(|require\(|shell:", code)
    assert code.count("spawn(") == 1


# The folder


def test_what_claude_reads_about_the_plugin() -> None:
    about = json.loads(text(".claude-plugin/plugin.json"))
    assert about["name"] == "open-maker"  # for good: people install it by this name
    assert about["version"] == __version__ and about["license"] == "AGPL-3.0-only"
    assert (PLUGIN / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert (PLUGIN / about["icon"]).read_bytes().startswith(b"\x89PNG")
    server = json.loads(text(".mcp.json"))["mcpServers"]["open-maker"]
    assert server == {"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/server.mjs"]}  # another form waits for somebody who looks at it


def test_it_names_everything_that_open_maker_fetches() -> None:
    """Claude's directory looks for what a plugin doesn't say. A new address in the code belongs into the plugin's README as well."""

    about = json.loads(text(".claude-plugin/plugin.json"))
    assert all(about[link].startswith("https://") for link in ("homepage", "documentationUrl", "supportUrl", "privacyPolicyUrl"))
    fetched = {urlsplit(found).hostname for name in ("github.py", "ours.py", "updates.py") for found in re.findall(r"https://[a-z][^\s\"'{]+", (ROOT / "open_maker" / name).read_text(encoding="utf-8"))}
    assert {"api.github.com", "raw.githubusercontent.com", "afterlight.engineering"} <= fetched
    assert all(any(fnmatch(str(host), known) for known in about["network"]["hosts"]) for host in fetched), fetched
    assert all(word in text("README.md") for word in ("from GitHub", "from afterlight.engineering", about["privacyPolicyUrl"]))


def test_the_directory_takes_every_file() -> None:
    files = [file for file in PLUGIN.rglob("*") if file.is_file()]
    assert {file.relative_to(PLUGIN).as_posix() for file in files} == {".claude-plugin/plugin.json", ".mcp.json", "LICENSE", "README.md", "logo.png", "server.mjs", "skills/design-for-3d-printing/SKILL.md"}
    assert all(file.stat().st_size < 256 * 1024 for file in files)


def test_what_is_said_about_the_tools_is_true() -> None:
    names = {tool["name"] for tool in TOOLS} | {"how_to_get_open_maker"}
    skill = text("skills/design-for-3d-printing/SKILL.md")
    assert skill.startswith("---\nname: design-for-3d-printing\ndescription: ")
    assert {"plan_slice", "slice", "slice_status", "open_window"} <= set(re.findall(r"`(\w+)`", skill)) <= names
    assert len(TOOLS) == 15 and "Claude gets fifteen tools" in text("README.md")
    assert len(re.findall(r"^- “.+”$", text("README.md"), re.MULTILINE)) >= 3  # examples, which the directory asks for

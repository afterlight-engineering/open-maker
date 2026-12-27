"""``open-maker connect codex``: lets an agent that you sit in use Open Maker's tools, and ``disconnect`` takes that back.

It writes one entry into that agent's own settings: "for Open Maker, start this program" (``mcp_server.py``). It shows the
lines first and asks once. Everything else in the file stays as it is, letter for letter: comments, order and spaces.
So the forms below don't read the settings and write them anew. They put a piece of text into the file and take it out
again, and then look whether the file still says the same apart from that.

Where an agent keeps its settings stands in one table, ``AGENTS``. When a file is not as expected, or an agent's
documentation leaves it open, nothing is guessed: the lines to paste are printed.
"""

from __future__ import annotations

import argparse
import contextlib
import difflib
import hashlib
import json
import os
import re
import sys
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from .ai import programs
from .designs import as_json
from .settings import private, usual_folder

NAME = "open-maker"
COMMAND, ARGS, ALL = "<command>", "<args>", "<command and args>"  # filled in below


class Unclear(Exception):
    """This file is left alone. The message says why."""


# The forms that settings come in


class Form(Protocol):
    def find(self, text: str) -> dict[str, Any] | None:
        """Our entry, if it is there."""

    def missing(self, text: str) -> int:
        """How many of the places around our entry are not there yet."""

    def put(self, text: str, entry: dict[str, Any]) -> str: ...

    def take(self, text: str, made: int) -> str:
        """Without our entry, and without the places around it that we had made ourselves, if nothing else is in them."""


@dataclass
class _Value:
    """A piece of JSON: what it says, and where in the text it stands."""

    says: Any
    start: int
    end: int
    members: list[tuple[str, int, _Value]] = field(default_factory=list)  # name, where the name begins, value

    def member(self, name: str) -> _Value | None:
        return next((value for key, _, value in reversed(self.members) if key == name), None)


class Json:
    """An object in an object. Comments, commas at the end and names without quotes may stand in it, as in JSONC and JSON5."""

    _SPACE = re.compile(r"(?:[\s\ufeff]+|//[^\n]*|/\*.*?\*/)*", re.DOTALL)
    _STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'', re.DOTALL)
    _WORD = re.compile(r"[^\s,:{}\[\]\"'/]+")

    def __init__(self, *path: str) -> None:
        self.path = path
        self._read = lru_cache(maxsize=4)(self._read_anew)  # some of these files have millions of letters

    # Reading

    def _read_anew(self, text: str) -> _Value:
        value = self._value(text, self._after(text, 0))
        if self._after(text, value.end) != len(text):
            raise self._odd(text, value.end)
        if not isinstance(value.says, dict):
            raise Unclear("It does not begin with a { as expected.")
        return value

    def _after(self, text: str, at: int) -> int:
        return self._SPACE.match(text, at).end()  # type: ignore[union-attr] - it matches nothing, too

    @staticmethod
    def _odd(text: str, at: int) -> Unclear:
        return Unclear(f"Line {text.count(chr(10), 0, at) + 1} can't be read.")

    def _value(self, text: str, at: int) -> _Value:
        letter = text[at : at + 1]
        if letter in ("{", "["):
            return self._group(text, at, "}" if letter == "{" else "]")
        if found := self._STRING.match(text, at):
            return _Value(self._string(text, found), at, found.end())
        if found := self._WORD.match(text, at):
            try:
                return _Value(json.loads(found[0]), at, found.end())
            except ValueError:
                return _Value(found[0], at, found.end())  # a number the way JSON5 writes it, for example
        raise self._odd(text, at)

    def _string(self, text: str, found: re.Match[str]) -> str:
        inside = found[0]
        if inside[0] == "'":
            inside = '"' + inside[1:-1].replace("\\'", "'").replace('"', '\\"') + '"'
        try:
            return json.loads(inside.replace("\\\n", ""), strict=False)
        except ValueError:
            raise self._odd(text, found.start()) from None

    def _group(self, text: str, start: int, ends: str) -> _Value:
        members: list[tuple[str, int, _Value]] = []
        at = self._after(text, start + 1)
        while text[at : at + 1] != ends:
            begins, name = at, ""
            if ends == "}":
                if found := self._STRING.match(text, at):
                    name = self._string(text, found)
                elif found := self._WORD.match(text, at):
                    name = found[0]
                else:
                    raise self._odd(text, at)
                at = self._after(text, found.end())
                if text[at : at + 1] != ":":
                    raise self._odd(text, at)
                at = self._after(text, at + 1)
            value = self._value(text, at)
            members.append((name, begins, value))
            at = self._after(text, value.end)
            if text[at : at + 1] == ",":
                at = self._after(text, at + 1)
            elif text[at : at + 1] != ends:
                raise self._odd(text, at)
        says = {name: value.says for name, _, value in members} if ends == "}" else [value.says for _, _, value in members]
        return _Value(says, start, at + 1, members)

    def _places(self, text: str) -> list[_Value]:
        """The whole, and then as many of the places on the path as there are."""

        places = [self._read(text if text.strip() else "{}")]
        for name in self.path:
            place = places[-1].member(name)
            if place is None:
                break
            if not isinstance(place.says, dict):
                raise Unclear(f"“{name}” in it is not what it should be.")
            places.append(place)
        return places

    # Our entry

    def find(self, text: str) -> dict[str, Any] | None:
        places = self._places(text)
        found = places[-1].member(NAME) if len(places) > len(self.path) else None
        return (found.says if isinstance(found.says, dict) else {}) if found else None

    def missing(self, text: str) -> int:
        return len(self.path) + 1 - len(self._places(text))

    def put(self, text: str, entry: dict[str, Any]) -> str:
        before = self.find(text)
        entry = {**(before or {}), **entry}  # what the agent added to it, such as what it need not ask about, stays
        if before == entry:
            return text
        text = text if text.strip() else "{}\n"
        places = self._places(text)
        place, rest = places[-1], [*self.path[len(places) - 1 :], NAME]
        found = place.member(NAME) if len(rest) == 1 else None
        indent, step = self._indents(text, place)
        if found:
            new = text[: found.start] + self._write(entry, indent, step, text) + text[found.end :]
        else:
            says: Any = entry
            for name in reversed(rest[1:]):
                says = {name: says}
            member = f"{json.dumps(rest[0])}: {self._write(says, indent, step, text)}"
            line = "" if indent is None else _line_end(text) + indent
            inside = text[place.start + 1 : place.end - 1]
            if place.members:
                member += "," if line else ", "
            elif not inside.strip():
                inside = line.removesuffix(step)
            new = text[: place.start + 1] + line + member + inside + text[place.end - 1 :]
        self._same(text, new, entry)
        return new

    def take(self, text: str, made: int) -> str:
        new = text
        for path in [(*self.path, NAME), *(self.path[: len(self.path) - up] for up in range(made))]:
            place: _Value | None = self._read(new)
            for name in path[:-1]:
                place = place.member(name) if place else None
            value = place.member(path[-1]) if place else None
            if place is None or value is None or (len(path) <= len(self.path) and value.says != {}):
                break
            new = self._cut(new, place, value)
        self._same(text, new, None)
        return new

    def _cut(self, text: str, place: _Value, value: _Value) -> str:
        at = next(number for number, member in enumerate(place.members) if member[2] is value)
        begins, ends = place.members[at][1], value.end
        while text[begins - 1].isspace():
            begins -= 1
        comma = self._after(text, ends)
        if text[comma] == ",":
            ends = comma + 1
            if begins == place.start + 1 and text[ends : ends + 1] == " " and "\n" not in text[place.start : ends]:
                ends += 1  # all of it stands on one line
        elif at:  # it was the last one, so the comma before it goes as well
            before = self._after(text, place.members[at - 1][2].end)
            return text[:before] + text[before + 1 : begins] + text[ends:]
        left = text[:begins] + text[ends:]
        rest = text[ends : place.end - 1]
        return text[:begins] + text[place.end - 1 :] if len(place.members) == 1 and begins == place.start + 1 and not rest.strip() else left

    def _same(self, before: str, after: str, entry: dict[str, Any] | None) -> None:
        """Nothing else may have changed."""

        def others(text: str) -> Any:
            says = dict(self._read(text if text.strip() else "{}").says)
            place, around = says, []
            for name in self.path:
                around.append((place, name))
                place[name] = dict(place.get(name, {}))
                place = place[name]
            place.pop(NAME, None)
            for outer, name in reversed(around):
                if not outer.get(name, True):
                    del outer[name]  # an empty place is as good as none
            return says

        if others(before) != others(after) or self.find(after) != entry:
            raise Unclear("Our lines would not fit into it.")

    @staticmethod
    def _indents(text: str, place: _Value) -> tuple[str | None, str]:
        """Of what stands in this place, and of one step further in. ``None`` if it all stands on one line."""

        line = text[text.rfind("\n", 0, place.start) + 1 :]
        mine = line[: len(line) - len(line.lstrip(" \t"))]
        if place.members:
            before = text[place.start + 1 : place.members[0][1]]
            if "\n" not in before:
                return None, "  "
            inner = before.rsplit("\n", 1)[1]
            return inner, inner.removeprefix(mine) or "  "
        first = re.search(r"\n([ \t]+)\S", text)
        step = first[1] if first else "  "
        return mine + step, step

    @staticmethod
    def _write(says: Any, indent: str | None, step: str, text: str) -> str:
        if indent is None:
            return json.dumps(says, ensure_ascii=False)
        return json.dumps(says, ensure_ascii=False, indent=step).replace("\n", _line_end(text) + indent)


class Toml:
    """``[place.open-maker]``, or with ``listed`` one more ``[[place]]`` that carries our name."""

    def __init__(self, place: str, *, listed: bool = False) -> None:
        self.place, self.listed = place, listed
        self._none = re.compile(rf"^{place}[ \t]*=[ \t]*\[\s*\][ \t]*$", re.MULTILINE)  # an empty list, written out
        self._only = re.compile(rf'^{place} = \[\{{ name = "{NAME}".*\}}\]$', re.MULTILINE)  # and with us in it

    @staticmethod
    def _read(text: str) -> dict[str, Any]:
        try:
            return tomllib.loads(text.replace("\r\n", "\n"))
        except tomllib.TOMLDecodeError as exc:
            raise Unclear(f"It can't be read: {exc}.") from None

    def find(self, text: str) -> dict[str, Any] | None:
        place = self._read(text).get(self.place)
        if isinstance(place, list):
            return next((one for one in place if isinstance(one, dict) and one.get("name") == NAME), None)
        found = place.get(NAME) if isinstance(place, dict) else None
        return {name: value for name, value in found.items() if not isinstance(value, dict)} if isinstance(found, dict) else None

    def missing(self, text: str) -> int:
        self._read(text)
        return 0  # nothing has to stand around our lines

    def put(self, text: str, entry: dict[str, Any]) -> str:
        before = self.find(text)
        entry = {**(before or {}), **entry}
        if before == entry:
            return text
        end, lines = _line_end(text), [f"{name} = {_plain(value)}" for name, value in entry.items()]
        ours = [f"[[{self.place}]]" if self.listed else f"[{self.place}.{NAME}]", *lines]
        block = next(self._blocks(text, main=True), None) if before else None
        if block:
            new = text[: block[0]] + end.join(ours) + end + text[block[1] :]
        elif self.listed and (self._none.search(text) or self._only.search(text)):
            line = f"{self.place} = [{{ {', '.join(lines)} }}]"
            new = (self._none if self._none.search(text) else self._only).sub(lambda _: line, text, count=1)
        else:
            new = text + (end if text and not text.endswith("\n") else "") + (end if text.strip() else "") + end.join(ours) + end
        self._same(text, new, entry)
        return new

    def take(self, text: str, made: int) -> str:
        del made
        new = text
        for begins, ends in reversed(list(self._blocks(text, main=False))):
            new = re.sub(r"(\r?\n)\r?\n\Z", r"\1", new[:begins]) + new[ends:] if not new[ends:].strip() else new[:begins] + new[ends:].lstrip("\r\n")
        if new == text:
            new = self._only.sub(f"{self.place} = []", text)
        self._same(text, new, None)
        return new

    def _blocks(self, text: str, *, main: bool) -> Iterator[tuple[int, int]]:
        """Where our lines begin and end. The agent may have added some below them, such as what it may do without asking.
        ``main``: only those that we wrote."""

        heads = [*re.finditer(r"^[ \t]*\[.*$", text, re.MULTILINE)]
        ours = False
        for head, ends in zip(heads, [*(after.start() for after in heads[1:]), len(text)], strict=False):
            try:
                above = tomllib.loads(head[0].strip() + "\n")
                if self.listed and isinstance(above.get(self.place), list):  # a new one begins
                    ours = tomllib.loads(text[head.start() : ends].replace("\r\n", "\n"))[self.place][0].get("name") == NAME
                    is_main = True
                else:
                    ours = isinstance(above.get(self.place), dict) and (ours if self.listed else NAME in above[self.place])
                    is_main = not self.listed and ours and above[self.place][NAME] == {}
            except (tomllib.TOMLDecodeError, KeyError):
                ours = is_main = False
            if ours and (is_main or not main):
                lines = text[head.start() : ends].splitlines(keepends=True)
                while not lines[-1].strip() or lines[-1].lstrip().startswith("#"):  # a comment at the end is about what follows
                    lines.pop()
                yield head.start(), head.start() + len("".join(lines))

    def _same(self, before: str, after: str, entry: dict[str, Any] | None) -> None:
        def others(text: str) -> Any:
            says = self._read(text)
            place = says.get(self.place)
            if isinstance(place, list):
                says[self.place] = [one for one in place if not (isinstance(one, dict) and one.get("name") == NAME)]
            elif isinstance(place, dict):
                place.pop(NAME, None)
            if not says.get(self.place):
                says.pop(self.place, None)
            return says

        if others(before) != others(after) or self.find(after) != entry:
            raise Unclear("Our lines would not fit into it.")


class Yaml:
    """A few lines below one name at the left edge. Open Maker has no reader for all of YAML, so what is not plain there is
    left alone."""

    _HEAD = re.compile(r"""(?:[\w.$/-]+|"[^"]*"|'[^']*')[ \t]*:(?=\s|$)""")
    _OPEN = re.compile(r":\s*(#.*)?$")  # its value follows below
    _CUT_OFF = re.compile(r""":\s+(?:"(?:[^"\\]|\\.)*|'[^']*)$""")  # a text that nobody ended

    def __init__(self, place: str) -> None:
        self.place = place
        self._empty = re.compile(rf"{place}:[ \t]*(?:\{{[ \t]*\}}|null|~)?[ \t]*(#.*)?\r?\n?\Z")
        self._ours = re.compile(rf"""[ ]+["']?{NAME}["']?[ \t]*:""")

    def _look(self, text: str) -> tuple[list[str], int | None, int, str]:
        """The lines, which one names our place, where that place ends, and how far in its lines stand."""

        lines, at, ends, indent = text.splitlines(keepends=True), None, 0, ""
        ours, top, last = False, "", ""
        for number, line in enumerate(lines):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if re.match(r" *\t", line):
                raise Unclear(f"Line {number + 1} begins with a tab, which YAML does not allow.")
            if line[0] == " ":
                if ours:
                    indent, ends = indent or line[: len(line) - len(line.lstrip(" "))], number + 1
            elif not (line.startswith("- ") and self._OPEN.search(top) and not ours):  # a list may stand at the left edge
                if not self._HEAD.match(line) and (line.strip() != "---" or last) or self._CUT_OFF.search(last.rstrip()):
                    raise Unclear(f"Line {number + 1} can't be read.")
                top, ours = line, re.match(rf"{self.place}[ \t]*:", line) is not None
                if ours:
                    if at is not None or not self._empty.match(line):
                        raise Unclear(f"“{self.place}” in it is written in a way that Open Maker does not know.")
                    at, ends = number, number + 1
            last = line
        return lines, at, ends, indent

    def _block(self, lines: list[str], at: int | None, ends: int, indent: str) -> tuple[int, int] | None:
        for number in range(at + 1 if at is not None else ends, ends):
            if self._ours.match(lines[number]) and lines[number].startswith(indent) and lines[number][len(indent)] != " ":
                stops = number + 1
                while stops < ends and (not lines[stops].strip() or lines[stops].startswith(indent + " ")):
                    stops += 1
                while not lines[stops - 1].strip():
                    stops -= 1
                return number, stops
        return None

    def find(self, text: str) -> dict[str, Any] | None:
        lines, *place = self._look(text)
        block = self._block(lines, *place)
        if block is None:
            return None
        found = re.search(r"^\s*(?:command|cmd):[ \t]*(.*?)[ \t\r]*$", "".join(lines[block[0] : block[1]]), re.MULTILINE)
        return {"command": self._said(found[1]) if found else ""}

    @staticmethod
    def _said(value: str) -> str:
        with contextlib.suppress(ValueError):  # a path of Windows, whose \\ we wrote twice
            return str(json.loads(value)) if value.startswith('"') else value.strip("'")
        return value.strip("\"'")

    def missing(self, text: str) -> int:
        return int(self._look(text)[1] is None)

    def put(self, text: str, entry: dict[str, Any]) -> str:
        lines, at, ends, indent = self._look(text)
        end, inner = _line_end(text), indent or "  "
        ours = [f"{inner}{NAME}:{end}", *(f"{inner}{inner}{name}: {_plain(value)}{end}" for name, value in entry.items())]
        block = self._block(lines, at, ends, indent)
        if block:
            lines[block[0] : block[1]] = ours
        elif at is None:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += end
            lines += [*([end] if text.strip() else []), f"{self.place}:{end}", *ours]
        else:
            comment = self._empty.match(lines[at])[1]  # type: ignore[index] - `_look` has seen it
            lines[at : at + 1] = [f"{self.place}:{f' {comment}' if comment else ''}{end}" if not indent else lines[at], *ours]
        new = "".join(lines)
        if indent and self.take(new, 0) != self.take(text, 0) or self._block(*self._look(new)) is None:
            raise Unclear("Our lines would not fit into it.")
        return new

    def take(self, text: str, made: int) -> str:
        lines, at, ends, indent = self._look(text)
        block = self._block(lines, at, ends, indent)
        if block is None or at is None:
            return text
        del lines[block[0] : block[1]]
        if not any(line.strip() and not line.lstrip().startswith("#") for line in lines[at + 1 : ends - (block[1] - block[0])]):
            if made:
                del lines[at - 1 if at and not lines[at - 1].strip() else at : at + 1]
            else:
                lines[at] = re.sub(r":", ": {}", lines[at], count=1)
        return "".join(lines)


def _plain(value: Any) -> str:
    """A text, a number, yes or no, or a list of them, which TOML and YAML write as JSON does."""

    return json.dumps(value, ensure_ascii=False)


def _line_end(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


# The agents


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    signs: tuple[str, ...]  # what shows that it is on this computer: a program, or a place
    file: str = ""  # its settings, from the home folder. Without one, or without a form, the lines are printed
    form: Form | None = None
    entry: dict[str, Any] = field(default_factory=lambda: {"command": COMMAND, "args": ARGS})
    moved_by: tuple[str, str] = ("", "")  # a variable that names another folder, and the file in there ("" if it names the file)
    paste: str = ""  # where the lines go by hand
    lines: str = ""  # what they are, where JSON is not
    then: str = "Start it anew"  # so that it sees the change


STDIO = {"type": "stdio", "command": COMMAND, "args": ARGS}
MCP = Json("mcpServers")
VS_CODE_READS_IT_TOO = "Start it anew. VS Code and Copilot CLI read the same file, so both have it now"
# Some wait only 60 seconds for a tool. The first drawing after an install can take longer: the Mac looks through the new
# drawing library once. So where an agent's documentation names a setting for that, it gets five minutes.

AGENTS = (
    # https://code.claude.com/docs/en/mcp, and for the folder https://code.claude.com/docs/en/env-vars
    Agent("claude-code", "Claude Code", ("claude",), ".claude.json", MCP, STDIO, ("CLAUDE_CONFIG_DIR", ".claude.json"), then="Start a new session"),
    # https://modelcontextprotocol.io/docs/develop/connect-local-servers
    Agent("claude-desktop", "Claude Desktop", ("/Applications/Claude.app", "~/Applications/Claude.app"), "Library/Application Support/Claude/claude_desktop_config.json", MCP, then="Quit it and open it again"),
    # https://learn.chatgpt.com/docs/extend/mcp (the app and the extension read the same file), and for the folder
    # https://developers.openai.com/codex/environment-variables
    Agent("codex", "Codex CLI", ("codex",), ".codex/config.toml", Toml("mcp_servers"), {"command": COMMAND, "args": ARGS, "startup_timeout_sec": 30, "tool_timeout_sec": 300}, ("CODEX_HOME", "config.toml")),
    # https://cursor.com/docs/mcp
    Agent("cursor", "Cursor", ("cursor", "cursor-agent", "/Applications/Cursor.app"), ".cursor/mcp.json", MCP, STDIO),
    # https://code.visualstudio.com/docs/agents/reference/mcp-configuration: this file, and no longer the profile's mcp.json
    Agent("vscode", "VS Code with GitHub Copilot", ("code", "/Applications/Visual Studio Code.app"), ".copilot/mcp-config.json", MCP, {**STDIO, "tools": ["*"]}, ("COPILOT_HOME", "mcp-config.json"), then=VS_CODE_READS_IT_TOO),
    # https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers
    Agent("copilot", "GitHub Copilot CLI", ("copilot",), ".copilot/mcp-config.json", MCP, {**STDIO, "tools": ["*"]}, ("COPILOT_HOME", "mcp-config.json"), then=VS_CODE_READS_IT_TOO),
    # https://opencode.ai/docs/mcp-servers/ and https://opencode.ai/docs/migrate-v1/: the form of version 1, which version 2 reads too
    Agent("opencode", "OpenCode", ("opencode",), ".config/opencode/opencode.json", Json("mcp"), {"type": "local", "command": ALL, "enabled": True}),
    # https://docs.openclaw.ai/cli/mcp/transports and https://docs.openclaw.ai/gateway/configuration (JSON5)
    Agent("openclaw", "OpenClaw", ("openclaw",), ".openclaw/openclaw.json", Json("mcp", "servers"), moved_by=("OPENCLAW_CONFIG_PATH", ""), then="Its Gateway sees the change by itself"),
    # https://antigravity.google/docs/mcp: the app, the editor and the CLI read the same file
    Agent("antigravity", "Antigravity", ("agy", "antigravity", "/Applications/Antigravity.app"), ".gemini/config/mcp_config.json", MCP),
    # https://docs.cline.bot/mcp/adding-and-configuring-servers
    Agent("cline", "Cline", ("cline", "~/.vscode/extensions/saoudrizwan.claude-dev-*"), ".cline/data/settings/cline_mcp_settings.json", MCP, moved_by=("CLINE_MCP_SETTINGS_PATH", ""), then="Start it anew. If Cline in VS Code does not show it, open MCP Servers > Configure there and paste the same lines"),
    # https://docs.trae.ai/ide/add-mcp-servers: names a button and no file
    Agent("trae", "Trae", ("trae", "/Applications/Trae.app"), paste="In Trae's settings under MCP, press “Raw Config (JSON)” and paste them there"),
    # https://www.kimi.com/code/docs/en/kimi-code-cli/customization/mcp.html
    Agent("kimi", "Kimi CLI", ("kimi",), ".kimi-code/mcp.json", MCP, {"command": COMMAND, "args": ARGS, "toolTimeoutMs": 300_000}, ("KIMI_CODE_HOME", "mcp.json")),
    # https://kiro.dev/docs/mcp/configuration/: the editor and the CLI read the same file
    Agent("kiro", "Kiro", ("kiro", "kiro-cli", "/Applications/Kiro.app"), ".kiro/settings/mcp.json", MCP),
    # https://pi.dev/docs/latest/mcp: since its version 0.99. The timeout is in seconds
    Agent("pi", "Pi", ("pi",), ".pi/agent/mcp.json", MCP, {"command": COMMAND, "args": ARGS, "timeout": 300, "description": "Design things to 3D print, in Open Maker on this computer"}, ("PI_CODING_AGENT_DIR", "mcp.json"), then="Start it anew. It needs Pi 0.99 or newer"),
    # https://docs.mistral.ai/vibe/code/cli/mcp-servers and https://docs.mistral.ai/vibe/code/cli/configuration
    Agent("vibe", "Mistral Vibe CLI", ("vibe",), ".vibe/config.toml", Toml("mcp_servers", listed=True), {"name": NAME, "transport": "stdio", "command": COMMAND, "args": ARGS, "startup_timeout_sec": 30, "tool_timeout_sec": 300}, ("VIBE_HOME", "config.toml")),
    # https://hermesagent.com/docs/user-guide/features/mcp
    Agent("hermes", "Hermes", ("hermes",), ".hermes/config.yaml", Yaml("mcp_servers"), {"command": COMMAND, "args": ARGS, "timeout": 300}, ("HERMES_HOME", "config.yaml"), then="Start it anew, or type /reload-mcp"),
    # https://github.com/esengine/DeepSeek-Reasonix/blob/main-v2/docs/GUIDE.md#plugins-mcp
    Agent("reasonix", "DeepSeek Reasonix", ("reasonix",), ".reasonix/config.toml", Toml("plugins", listed=True), {"name": NAME, "command": COMMAND, "args": ARGS}),
    # https://github.com/deepseek-ai/deepseek-harness/blob/HEAD/docs/user/guide/mcp-memory.md#bring-another-mcp-server: a list
    # of patches, in a preview that says it will still change
    Agent(
        "dsh", "DeepSeek Harness", ("dsh",), paste="Add them to ~/.dsh/cordis.patch.yml, and keep what stands there already",
        lines="- insert:\n    - id: open-maker\n      name: '@deepseek-ai/dsh-mcp-client'\n      config:\n        serverName: open-maker\n        transport: stdio\n        command: <command>\n        args: <args>\n",
    ),  # fmt: skip
    # https://github.com/EverMind-AI/Raven/blob/main/docs/browser-and-desktop.md#same-machine, and for the file
    # https://evermind-ai.github.io/Raven/quick-start/
    Agent("raven", "Raven", ("raven",), ".raven/config.json", Json("tools", "mcpServers"), {**STDIO, "toolTimeout": 300}),
    # https://geminicli.com/docs/tools/mcp-server/
    Agent("gemini", "Gemini CLI", ("gemini",), ".gemini/settings.json", MCP, moved_by=("GEMINI_CLI_HOME", ".gemini/settings.json")),
    # https://goose-docs.ai/docs/getting-started/using-extensions
    Agent("goose", "Goose", ("goose", "/Applications/Goose.app"), ".config/goose/config.yaml", Yaml("extensions"), {"name": "Open Maker", "type": "stdio", "cmd": COMMAND, "args": ARGS, "enabled": True, "timeout": 300}),
)  # fmt: skip


# Where these two keep it on Windows, from the folder for the settings of programs. The others have it in the home folder there, too.
# https://modelcontextprotocol.io/docs/develop/connect-local-servers and https://goose-docs.ai/docs/guides/config-files
ON_WINDOWS = {"claude-desktop": "Claude/claude_desktop_config.json", "goose": "Block/goose/config/config.yaml"}
# On Linux only the first one keeps it elsewhere than on a Mac.
ON_LINUX = {"claude-desktop": "Claude/claude_desktop_config.json"}
ELSEWHERE = ON_WINDOWS if sys.platform == "win32" else ON_LINUX if sys.platform.startswith("linux") else {}


def _of_claude(name: str) -> Iterator[Path]:
    """Where Claude Desktop reads its settings on Windows, the likeliest first. Since the autumn of 2026 they lie in a folder of their own,
    as a README.txt in there says. Before that, the one from Microsoft's shop had them among its own things.
    https://github.com/anthropics/claude-code/issues/26073"""

    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    for folders in (local.glob("Claude-Data/claude_*"), local.glob("Packages/Claude_*/LocalCache/Roaming/Claude")):
        files = [folder / name for folder in folders if folder.is_dir()]
        yield from sorted(files, key=lambda file: file.stat().st_mtime if file.is_file() else 0.0, reverse=True)


def _file(agent: Agent) -> Path:
    variable, inside = agent.moved_by
    moved = os.environ.get(variable, "").strip() if variable else ""
    file = Path(moved).expanduser() / inside if moved else Path.home() / agent.file
    if not moved and agent.id in ELSEWHERE:
        settings = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming" if sys.platform == "win32" else os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
        file = Path(settings) / ELSEWHERE[agent.id]
        if sys.platform == "win32" and agent.id == "claude-desktop":
            file = next(_of_claude(file.name), file)
    if agent.id == "opencode" and not file.exists() and file.with_suffix(".jsonc").exists():
        file = file.with_suffix(".jsonc")
    return file.resolve()  # a link stays a link, and what it leads to is changed


def _is_here(agent: Agent) -> bool:
    for sign in agent.signs:
        place = Path(sign).expanduser()
        if place.is_absolute() and any(place.parent.glob(place.name)) or "/" not in sign and programs.find(sign):
            return True
    return agent.id in ELSEWHERE and _file(agent).parent.is_dir()


def _start(given: argparse.Namespace) -> tuple[str, list[str]]:
    """What the agent has to start. It should still be there after an update."""

    home, here = os.environ.get("OPEN_MAKER_HOME"), Path(sys.executable).with_name("open-maker.exe" if sys.platform == "win32" else "open-maker")
    lasting = Path(home) / "current/.venv/bin/open-maker" if home else here
    command = [str(lasting)] if lasting.is_file() else [str(here)] if here.is_file() else [sys.executable, "-I", "-m", "open_maker"]
    more = ["mcp"]
    for name, chosen, usual in (("--designs", given.designs, None), ("--settings", given.settings, usual_folder())):
        if chosen != usual:
            more += [name, str(chosen.expanduser().resolve())]
    return command[0], [*command[1:], *more]


def _filled(entry: dict[str, Any], command: str, args: list[str]) -> dict[str, Any]:
    return {name: {COMMAND: command, ARGS: args, ALL: [command, *args]}[value] if value in (COMMAND, ARGS, ALL) else value for name, value in entry.items()}


# What was there before


class Kept:
    """The copy of a file as it was, and what is needed to bring that back. Only this person can read it: keys may be in it."""

    def __init__(self, settings: Path, file: Path) -> None:
        self.folder = settings / "connected"
        self.copy = self.folder / f"{hashlib.sha256(str(file).encode()).hexdigest()[:8]}-{file.name}"
        self._about = self.copy.with_name(f"{self.copy.name}.about.json")
        try:
            about = json.loads(self._about.read_text(encoding="utf-8"))
            self.after, self.made, self.was_there = str(about["after"]), int(about["made"]), bool(about["was_there"])
            self.before = self.copy.read_bytes().decode("utf-8") if self.was_there else None
            self.known = True
        except (OSError, ValueError, KeyError, TypeError):
            self.after, self.made, self.was_there, self.before, self.known = "", 0, False, None, False

    def is_as_we_left_it(self, text: str | None) -> bool:
        return self.known and text is not None and _sum(text) == self.after

    def keep(self, before: str | None, after: str, made: int, file: Path) -> None:
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if before is not None:
            private(self.copy, before)
        private(self._about, as_json({"file": str(file), "after": _sum(after), "made": made, "was_there": before is not None}))

    def forget(self) -> None:
        for file in (self.copy, self._about):
            file.unlink(missing_ok=True)


def _sum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read(file: Path) -> str | None:
    try:
        return file.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError:
        raise Unclear("It is not a text file.") from None
    except OSError as exc:
        raise Unclear(f"It can't be read: {exc.strerror}.") from None


def _write(file: Path, text: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    mode = file.stat().st_mode & 0o777 if file.exists() else 0o600
    private(file, text)
    file.chmod(mode)


# What one types


def arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("do", nargs="*", metavar="command", help="“connect codex” lets Codex use Open Maker, “disconnect codex” takes that back, and “connect” alone lists the agents. “mcp” is what they start")
    parser.add_argument("--yes", action="store_true", help="connect or disconnect without asking")


def main(given: argparse.Namespace) -> int:
    what, *names = given.do
    if what == "mcp" and not names:
        from .mcp_server import serve

        return serve(given.designs.expanduser().resolve() if given.designs else None, given.settings.expanduser().resolve())
    if what == "connect" and not names:
        return _list(given)
    if what not in ("connect", "disconnect") or len(names) != 1:
        print("Type open-maker connect, open-maker connect <agent>, or open-maker disconnect <agent>.", file=sys.stderr)
        return 2
    agent = next((agent for agent in AGENTS if agent.id == names[0].lower()), None)
    if agent is None:
        print(f"Open Maker does not know “{names[0]}”. These it knows: {', '.join(agent.id for agent in AGENTS)}.", file=sys.stderr)
        return 2
    try:
        return (_connect if what == "connect" else _disconnect)(agent, given)
    except OSError as exc:
        print(f"Nothing was written: {exc}", file=sys.stderr)
        return 1


def _list(given: argparse.Namespace) -> int:
    command, _ = _start(given)
    print("\n  Agents that can use Open Maker from their own window\n")
    for agent in AGENTS:
        print(f"  {agent.id:<16}{agent.name:<30}{'on this computer' if _is_here(agent) else '-':<19}{_state(agent, command)}".rstrip())
    print("\n  Connect one:          open-maker connect codex\n  Take it out again:    open-maker disconnect codex\n")
    return 0


def _state(agent: Agent, command: str) -> str:
    if agent.form is None:
        return "by hand"
    try:
        found = agent.form.find(_read(_file(agent)) or "")
    except Unclear:
        return "its settings can't be read"
    if found is None:
        return ""
    starts = found.get("command", found.get("cmd"))
    starts = starts[0] if isinstance(starts, list) and starts else starts
    return "connected" if starts == command else f"connected with another Open Maker, {starts}"


def _connect(agent: Agent, given: argparse.Namespace) -> int:
    command, args = _start(given)
    entry = _filled(agent.entry, command, args)
    if agent.form is None:
        return _by_hand(agent, entry, "", command, args)
    if not _is_here(agent):
        print(f"{agent.name} does not seem to be on this computer. That does not matter if you know better.\n")
    file = _file(agent)

    def change(text: str | None) -> str:
        return agent.form.put(text or "", entry)  # type: ignore[union-attr]

    try:
        before = _read(file)
        if change(before) == before:
            print(f"{agent.name} is connected already. Nothing was written.")
            return 0
        print(f"{agent.name} reads its settings from {file}.\n{'This changes there, and nothing else:' if before else 'That file is new, and this is all of it:'}\n")
        _show(before or "", change(before))
        print(f"\nWith that, {agent.name} may see the designs in Open Maker on this computer and draw new ones. It starts Open Maker if it isn't running.")
        if not _agreed(given):
            return 1
        before = _read(file)  # the agent may have changed it while the person was reading
        after, kept = change(before), Kept(given.settings.expanduser().resolve(), file)
        if kept.is_as_we_left_it(before):
            original, made = kept.before, kept.made
        elif before and agent.form.find(before) is not None:
            made = kept.made
            original = agent.form.take(before, made)
        else:
            original, made = before, agent.form.missing(before or "")
        kept.keep(original, after, made, file)  # first the copy
        _write(file, after)
    except Unclear as exc:
        return _by_hand(agent, entry, f"Open Maker leaves {file} alone. {exc}", command, args)
    print(f"{agent.name} is connected. {f'A copy of the file as it was: {kept.copy}' if original is not None else 'The file did not exist before.'}")
    print(f"{agent.then}. Then say there, for example: “Design me a stand for my phone, in Open Maker.”")
    return 0


def _disconnect(agent: Agent, given: argparse.Namespace) -> int:
    if agent.form is None:
        print(f"{agent.name} was connected by hand, so take the lines with “{NAME}” out by hand as well. {agent.paste.split(',')[0]}.")
        return 1
    file, settings = _file(agent), given.settings.expanduser().resolve()

    def change(text: str) -> str | None:
        kept = Kept(settings, file)
        return kept.before if kept.is_as_we_left_it(text) else agent.form.take(text, kept.made)  # type: ignore[union-attr]

    try:
        before = _read(file)
        if before is None or agent.form.find(before) is None:
            print(f"{agent.name} is not connected. Nothing was written.")
            return 0
        after = change(before)
        print(f"This goes out of {file}, and nothing else changes:\n" if after is not None else f"This is all that stands in {file}, and it did not exist before. So it goes:\n")
        _show(before, after or "")
        if not _agreed(given):
            return 1
        before = _read(file)
        after = change(before) if before is not None else None
        if after is None:
            file.unlink(missing_ok=True)
        else:
            _write(file, after)
    except Unclear as exc:
        print(f"Open Maker leaves {file} alone. {exc} Take the lines with “{NAME}” out by hand.", file=sys.stderr)
        return 1
    Kept(settings, file).forget()
    print(f"{agent.name} is not connected any more.")
    return 0


def _by_hand(agent: Agent, entry: dict[str, Any], why: str, command: str, args: list[str]) -> int:
    if agent.lines:
        lines = agent.lines.replace(COMMAND, _plain(command)).replace(ARGS, _plain(args))
    else:
        lines = (agent.form or MCP).put("", entry)
    where = agent.paste or f"Paste them into {_file(agent)}"
    print(f"{why or f'{agent.name} is connected by hand.'} {where}:\n\n{lines}")
    return 1


def _show(before: str, after: str) -> None:
    old, new = before.splitlines(), after.splitlines()
    same = len(os.path.commonprefix([old, new]))  # these files can be long
    old, new = old[same:], new[same:]
    while old and new and old[-1] == new[-1]:
        del old[-1], new[-1]
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag != "equal":
            print("\n".join([*(f"    - {line}" for line in old[a:b]), *(f"    + {line}" for line in new[c:d])]))


def _agreed(given: argparse.Namespace) -> bool:
    if given.yes:
        return True
    try:
        answer = input("\nWrite it? Type yes: ")
    except EOFError:
        print()
        answer = ""
    if answer.strip().lower() in ("yes", "y"):
        return True
    print("Nothing was written.")
    return False

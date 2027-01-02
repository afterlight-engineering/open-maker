"""The agents that Open Maker knows by name. Each is one small file in ``agents``, and a new one is a new file.

Only those stand here that ask before they do something of their own, or whose own tools can be switched off. Goose runs
commands without a question unless it is told otherwise, and then it asks for Open Maker's tools as well, so it isn't here yet.
Gemini CLI comes back when somebody has tried it with an order of ours.

    name            as its makers write it
    program         what is looked for on this computer
    start           what follows it, so that it speaks the Agent Client Protocol (without it, there is a file for it in this folder)
    get             the page that says how to get it
    sign_in         what to type in the Terminal to sign in
    signs_in        what follows the program, so that it opens the browser for that and needs no Terminal
    signed_in       asks it whether somebody is signed in, without a message to its AI
    signed_in_when  what it says then, as a pattern
    tool_in_input   its question for a permission doesn't name the tool. Its own note of the call, right before, does
    tells_models    it says which models it has when it is only opened, and never opens a page to sign in for that
    more            what stands in its environment, so that it asks before it does something of its own
    rules           files that are put into the empty folder where it starts, with what it may not do
    tried           one of us has made designs with it
    logo            a picture beside this file, unchanged, and only with a yes from its makers. Without it our own sign stands there
"""

from __future__ import annotations

import base64
import mimetypes
import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import programs

FOLDER = Path(__file__).with_name("agents")
ORDER = ("claude-code", "codex", "cursor", "opencode", "copilot", "qwen")  # any other comes after them


@dataclass(frozen=True)
class Known:
    id: str
    name: str
    program: str
    get: str
    sign_in: str
    start: tuple[str, ...] = ()
    signs_in: tuple[str, ...] = ()
    signed_in: tuple[str, ...] = ()
    signed_in_when: str = ""
    tool_in_input: bool = False
    tells_models: bool = False
    tried: bool = False
    more: dict[str, str] = field(default_factory=dict)
    rules: dict[str, str] = field(default_factory=dict)
    logo: str = ""

    def command(self) -> list[str] | None:
        found = programs.find(self.program)
        return [*found, *self.start] if found else None

    def is_signed_in(self) -> bool | None:
        """``None`` when it can't be asked, or does not answer."""

        program = programs.find(self.program)
        if not self.signed_in or program is None:
            return None
        try:
            said = subprocess.run([*program, *self.signed_in], env=programs.environment(), stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=15, check=False)
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            return None
        return re.search(self.signed_in_when, re.sub(r"\x1b\[[0-9;]*m", "", said.stdout + said.stderr), re.MULTILINE) is not None

    def version(self) -> str:
        """Its first two numbers, as people say them: 2.1."""

        found = re.search(r"\d+\.\d+", self.says("--version"))
        return found[0] if found else ""

    def says(self, *asked: str, told: str = "", folder: Path | None = None) -> str:
        """What the program prints when it is asked something that needs no AI. Nothing, when it can't be asked."""

        program = programs.find(self.program)
        if program is None:
            return ""
        try:
            return subprocess.run([*program, *asked], env=programs.environment(), input=told, cwd=folder, capture_output=True, encoding="utf-8", errors="replace", timeout=20, check=False).stdout
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            return ""

    def how_to_sign_in(self) -> str:
        return f"{self.name} is not signed in. Open the Terminal, type {self.sign_in}, sign in there, and come back."


def agents() -> dict[str, Known]:
    found = {}
    for file in FOLDER.glob("*.toml"):
        about = tomllib.loads(file.read_text(encoding="utf-8"))
        if logo := about.get("logo"):  # so the page needs no address for it
            about["logo"] = f"data:{mimetypes.guess_type(logo)[0]};base64,{base64.b64encode(file.with_name(logo).read_bytes()).decode()}"
        found[file.stem] = Known(id=file.stem, **{name: tuple(value) if isinstance(value, list) else value for name, value in about.items()})
    return dict(sorted(found.items(), key=lambda one: (ORDER.index(one[0]) if one[0] in ORDER else len(ORDER), one[0])))

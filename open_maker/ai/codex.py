"""Starts your own Codex, the way its makers mean it for programs: ``codex exec``.

It is signed in by you, and starts without your settings. It gets Open Maker's tools, sees no files of yours that it could
change (its own sandbox only lets it read), and its commands, its browser and its helpers are switched off.

Codex is a product of OpenAI. Open Maker is not made or endorsed by them.
"""

from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..turn import Turn
from . import ONLY_OURS, instructions, programs
from .known import Known
from .models import How, from_codex
from .tools import NAME, ToolDoor

COMMANDS = ("shell_tool", "unified_exec")  # always named: a Codex that calls them otherwise should rather not start than run commands
# The others only when it knows them, because it doesn't start with a name that it doesn't know. `view_image` opens any picture on the computer.
OFF = ("view_image", "goals", "apps", "browser_use", "browser_use_external", "computer_use", "in_app_browser", "image_generation", "multi_agent", "multi_agent_v2", "plugins", "hooks")


class Codex:
    id = "codex"

    def __init__(self, known: Known, settings: Settings, plugins: Plugins, door: ToolDoor) -> None:
        self.known, self.settings, self.plugins, self.door = known, settings, plugins, door
        self.folder = settings.folder / "work"

    def models(self) -> list[dict[str, Any]]:
        return from_codex(self.known.says("debug", "models"))

    def _off(self) -> list[str]:
        known = {line.split()[0] for line in self.known.says("features", "list").splitlines() if line.strip()}
        if COMMANDS[0] not in known:  # it was not heard. Then nobody knows what else would stay switched on
            raise MakerError(502, "agent_failed", "Codex didn't say which tools it has of its own, so Open Maker can't switch them off and doesn't start it. Try it again. If that doesn't help, update Codex.")
        return [*COMMANDS, *(one for one in OFF if one in known)]

    def _first(self) -> str:
        """The makers' first one, which the page shows as the usual one. So what it says is what works."""

        told = (self.settings.get("models") or {}).get(self.id) or []
        return next((one["id"] for one in told if one.get("id")), "")

    def work(self, turn: Turn, how: How) -> None:
        program = self.known.command()
        if program is None:
            raise MakerError(409, "missing", "Codex is not on this computer.")
        word = self.door.open(turn)
        servers = {NAME: self.door.program(word), **turn.programs} if turn.tools else {}
        failed = ""
        try:
            with tempfile.TemporaryDirectory(prefix="open-maker-") as held:
                says = [turn.system_prompt] if turn.system_prompt else [instructions(self.plugins, turn.designs.knows()), ONLY_OURS, turn.context(whole=True)]
                pictures = []
                for number, (about, picture) in enumerate(turn.pictures(), 1):
                    file = Path(held) / f"{number}.{picture.media_type.rsplit('/', 1)[-1]}"
                    file.write_bytes(base64.b64decode(picture.data))
                    pictures += ["--image", str(file)]
                    says.append(f"{about} It is picture {number}.")
                says.append(f"The person says:\n\n{turn.message}")
                command = [*program, "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--sandbox", "read-only", "--cd", str(self.folder)]
                command += [part for feature in self._off() for part in ("--disable", feature)]
                command += ["--config", 'web_search="disabled"']  # it is on by itself
                command += [part for name, what in servers.items() for part in _server(name, what)]
                command += [*(["--model", its] if (its := how.model or self._first()) else []), *(["--config", f"model_reasoning_effort={json.dumps(how.thinking)}"] if how.thinking else []), *pictures, "-"]
                with programs.Running(turn, command, self.folder, "\n\n".join(part for part in says if part).encode(), servers.get(NAME, {}).get("env")) as running:
                    for said in running:
                        item = said.get("item") if isinstance(said.get("item"), dict) else {}
                        if said.get("type") == "item.completed" and item.get("type") == "agent_message":
                            turn.text(f"{item.get('text', '')}\n\n")
                        elif said.get("type") == "item.started" and item.get("type") in ("command_execution", "file_change", "web_search"):
                            turn.line(f"Codex, on its own: {item['type'].replace('_', ' ')}", "done")
                        elif said.get("type") == "turn.completed":
                            return
                        elif said.get("type") in ("turn.failed", "error"):
                            why = said.get("error") if isinstance(said.get("error"), dict) else said
                            failed = str(why.get("message") or "")
        finally:
            self.door.shut(word)
        if not turn.stopped:
            why = failed or running.complaints()
            if "401" in why or "not logged in" in why.lower():
                raise MakerError(409, "not_signed_in", self.known.how_to_sign_in())
            raise MakerError(502, "agent_failed", f"Codex stopped. It says: {why.splitlines()[-1][:300] if why else 'nothing'}")


def _server(name: str, what: dict) -> list[str]:
    """One set of tools, as Codex reads it from its command line. Our word for this turn goes by the environment, unseen by others."""

    name = name.replace(".", "_")  # a dot would begin a setting inside of it
    settings = {"command": what["command"], "args": what["args"], "default_tools_approval_mode": "approve" if name == NAME else "prompt"}
    if name == NAME:
        settings["env_vars"] = sorted(what["env"])
    told = [part for key, value in settings.items() for part in ("--config", f"mcp_servers.{name}.{key}={json.dumps(value)}")]
    if name != NAME and what["env"]:
        told += ["--config", f"mcp_servers.{name}.env={{{', '.join(f'{json.dumps(key)}={json.dumps(value)}' for key, value in what['env'].items())}}}"]
    return told

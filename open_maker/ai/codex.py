"""Starts your own Codex, the way its makers mean it for programs: ``codex exec``.

It is signed in by you, and starts without your settings. It gets Open Maker's tools, sees no files of yours that it could
change (its own sandbox only lets it read), and its commands, its browser and its helpers are switched off.

It may search the web, and only in the copy that OpenAI keeps of it: no website hears of it (:mod:`looking_up`). It can't ask before
a search, so beside the programs of a plugin it doesn't search at all. When it doesn't know our order for that, because it works in
another way than we know, it is started once more without the web.

Codex is a product of OpenAI. Open Maker is not made or endorsed by them.
"""

from __future__ import annotations

import base64
import json
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..system import end
from ..turn import Turn
from . import ONLY_OURS, instructions, looking_up, programs
from .known import Known
from .models import How, from_codex
from .tools import NAME, ToolDoor

# What it notes, as we know it. Whatever else it does while it may use the web is shown, and is the end of the web.
NOTES = {"agent_message", "reasoning", "command_execution", "file_change", "mcp_tool_call", "collab_tool_call", "web_search", "todo_list", "error"}
ON_THE_WEB = {"search", "open_page", "find_in_page", "other"}
COMMANDS = ("shell_tool", "unified_exec")  # always named: a Codex that calls them otherwise should rather not start than run commands
# The others only when it knows them, because it doesn't start with a name that it doesn't know. `view_image` opens any picture on the computer.
OFF = ("view_image", "goals", "apps", "browser_use", "browser_use_external", "computer_use", "in_app_browser", "image_generation", "multi_agent", "multi_agent_v2", "plugins", "hooks")


class Codex:
    id = "codex"

    def __init__(self, known: Known, settings: Settings, plugins: Plugins, door: ToolDoor) -> None:
        self.known, self.settings, self.plugins, self.door = known, settings, plugins, door
        self.folder = settings.folder / "work"
        self.looks_up = True  # until it shows that it works in another way than we know
        self._searching: set[programs.Running] = set()  # those that may use the web right now
        self._starting = threading.Lock()

    def end_searches(self) -> None:
        with self._starting:
            active = list(self._searching)
        for running in active:
            end(running.process)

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
        notes = "" if turn.system_prompt else turn.designs.knows()
        cant = looking_up.why_not(turn, self.settings, able=self.looks_up, programs=bool(turn.programs)) or looking_up.ask_first(turn, notes)
        if not turn.stopped and not self._run(turn, how, cant, notes):
            self._run(turn, how, looking_up.CANT, notes)

    def _run(self, turn: Turn, how: How, cant: str, notes: str) -> bool:
        """``cant``: why it has no web. ``False`` when it ended with the web before it had said or done anything: perhaps it works without."""

        web = not cant
        program = self.known.command()
        if program is None:
            raise MakerError(409, "missing", "Codex is not on this computer.")
        word = self.door.open(turn)
        servers = {NAME: self.door.program(word), **turn.programs} if turn.tools else {}
        failed, heard, before = "", False, len(turn.lines)
        running: programs.Running | None = None
        try:
            with tempfile.TemporaryDirectory(prefix="open-maker-") as held:
                says = [turn.system_prompt] if turn.system_prompt else [instructions(self.plugins, notes), ONLY_OURS, turn.context(whole=True), "" if cant else looking_up.told("")]
                pictures = []
                for number, (about, picture) in enumerate(turn.pictures(), 1):
                    file = Path(held) / f"{number}.{picture.media_type.rsplit('/', 1)[-1]}"
                    file.write_bytes(base64.b64decode(picture.data))
                    pictures += ["--image", str(file)]
                    says.append(f"{about} It is picture {number}.")
                says.append(f"The person says:\n\n{turn.message}")
                if cant and turn.tools:  # at the very end: anywhere before, it was forgotten, and Codex promised to look something up
                    says.append(looking_up.told(cant))
                command = [*program, "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--sandbox", "read-only", "--cd", str(self.folder)]
                command += [part for feature in self._off() for part in ("--disable", feature)]
                # Without a word about it, it searches. And a word that it doesn't know has to be an error, and not a search that nobody wanted.
                command += [*(["--strict-config"] if web else []), "--config", f"web_search={json.dumps('cached' if web else 'disabled')}"]
                command += [part for name, what in servers.items() for part in _server(name, what)]
                command += [*(["--model", its] if (its := how.model or (self._first() if turn.tools else "")) else []), *(["--config", f"model_reasoning_effort={json.dumps(how.thinking)}"] if how.thinking else []), *pictures, "-"]
                # Switching off either prevents the start or sees the process before it gets the message.
                with self._starting:
                    if web and not looking_up.is_on(self.settings):
                        raise MakerError(409, "web_off", looking_up.SWITCHED_OFF)
                    running = programs.Running(turn, command, self.folder, "\n\n".join(part for part in says if part).encode(), servers[NAME]["env"] if servers else None)
                    if web:
                        self._searching.add(running)
                with running:
                    for said in running:
                        if web and not looking_up.is_on(self.settings):
                            break
                        heard = True
                        item: dict[str, Any] = its if isinstance(its := said.get("item"), dict) else {}
                        if said.get("type") == "item.completed" and item.get("type") == "agent_message":
                            turn.text(f"{item.get('text', '')}\n\n")
                        elif item.get("type") == "web_search" and not web:
                            raise MakerError(502, "agent_failed", "Codex began to search the web, although it was told not to. So Open Maker has stopped it.")
                        elif said.get("type") == "item.completed" and item.get("type") == "web_search":
                            for line, links in _looked_up(item):
                                turn.line(line, "done", links)
                            self.looks_up = self.looks_up and isinstance(item.get("action"), dict) and item["action"].get("type") in ON_THE_WEB
                        elif web and item and item.get("type") not in NOTES:
                            turn.line(f"Codex, on its own: {looking_up.seen(str(item.get('type')))}", "done", [])
                            self.looks_up = False
                        elif said.get("type") == "item.started" and item.get("type") in ("command_execution", "file_change"):
                            turn.line(f"Codex, on its own: {item['type'].replace('_', ' ')}", "done")
                        elif said.get("type") == "turn.completed":
                            return True
                        elif said.get("type") in ("turn.failed", "error"):
                            why = said.get("error") if isinstance(said.get("error"), dict) else said
                            failed = str(why.get("message") or "")
        finally:
            if running:
                with self._starting:
                    self._searching.discard(running)
            self.door.shut(word)
        if web and not turn.stopped and not looking_up.is_on(self.settings):
            raise MakerError(409, "web_off", looking_up.SWITCHED_OFF)
        if web and not (turn.stopped or turn.said or len(turn.lines) > before or turn.made or turn.questions):
            self.looks_up = self.looks_up and heard  # without a word: it doesn't know our order
            return False
        if not turn.stopped:
            why = failed or (running.complaints() if running else "")
            if "401" in why or "not logged in" in why.lower():
                raise MakerError(409, "not_signed_in", self.known.how_to_sign_in())
            raise MakerError(502, "agent_failed", f"Codex stopped. It says: {why.splitlines()[-1][:300] if why else 'nothing'}")
        return True


def _looked_up(item: dict[str, Any]) -> Iterator[tuple[str, list[str]]]:
    """What it looked up, as its notes say it: each search and each page, whole. ``query`` alone leaves out all but the first of several."""

    did = item["action"] if isinstance(item.get("action"), dict) else {}
    results = item["results"] if isinstance(item.get("results"), list) else []
    back = [one["url"] for one in results if isinstance(one, dict) and isinstance(one.get("url"), str)]
    words = [one for one in (did["queries"] if isinstance(did.get("queries"), list) else [did.get("query")]) if one]
    if did.get("type") == "search" and words:
        for number, one in enumerate(words, 1):
            yield looking_up.search(str(one)), looking_up.links(back) if number == len(words) else []
        return
    if did.get("type") == "find_in_page" and did.get("pattern"):
        yield f"{looking_up.search(str(did['pattern']))}, on a page it had found", []
        return
    # A page that it opens by the number of a result has its address only in what came back.
    pages = [did["url"]] if isinstance(did.get("url"), str) else back
    for one in pages:
        yield looking_up.page(one), [one] if one in back and looking_up.is_plain(one) else []  # nobody shall press an address that it made up
    if not pages:
        yield f"Web search: {looking_up.seen(str(item.get('query') or 'Codex doesn’t say for what'))}", []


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

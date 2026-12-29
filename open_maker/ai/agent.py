"""Starts any other agent that you installed, through the Agent Client Protocol (https://agentclientprotocol.com).

Open Maker offers it no files and no terminal of its own, only the tools for this design. What else an agent does on your
computer is up to the agent and to how you set it up. When it asks for a permission, Open Maker asks you, and never answers
for you. The one exception is Open Maker's own tools, and only when the agent names them exactly.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import tempfile
import time
from collections.abc import AsyncIterator, Coroutine
from pathlib import Path
from typing import Any

from acp import PROTOCOL_VERSION, Client, RequestError, connect_to_agent
from acp.schema import (
    AgentMessageChunk,
    AllowedOutcome,
    ClientCapabilities,
    DeniedOutcome,
    EnvVariable,
    ImageContentBlock,
    Implementation,
    McpServerStdio,
    RequestPermissionResponse,
    SessionConfigOptionSelect,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
)

from .. import __version__
from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..system import WINDOWS, end_tree
from ..turn import TOOLS, Turn
from ..words import line_by_line, whole
from . import ONLY_OURS, instructions, programs
from .known import Known, agents
from .models import How, from_agent
from .tools import NAME, ToolDoor

OURS = {before + tool["name"] for tool in TOOLS for before in (f"mcp__{NAME}__", f"mcp_{NAME}_", f"{NAME}_", f"{NAME}__", f"{NAME}/", f"{NAME}:")}
BEGIN_SECONDS = 60
ASK_SECONDS = 20
LONGEST_LINE = 32_000_000  # a picture goes as one line


class AcpAgent:
    """One of the agents that Open Maker knows, or any other by the command that starts it."""

    def __init__(self, known: Known, settings: Settings, plugins: Plugins, door: ToolDoor) -> None:
        self.id, self.known = known.id, known
        self.settings, self.plugins, self.door = settings, plugins, door
        self.folder = settings.folder / "work"
        self._running: set[int] = set()  # each in a group of its own, so nothing else ends it when Open Maker does

    def end_all(self) -> None:
        """When Open Maker ends in the middle of asking one for its models. Whoever draws has been stopped before."""

        for pid in list(self._running):
            end_tree(pid, strongly=True, ended=False)
        until = time.monotonic() + 2
        while self._running and time.monotonic() < until:  # whoever asked it hears of its end, while there is still somebody to hear
            time.sleep(0.02)

    def command(self) -> list[str] | None:
        return self.known.command()

    def _make_folder(self) -> None:
        """Where it starts: empty, but for what it may not do. Written anew each time, so nobody can have changed it."""

        self.folder.mkdir(parents=True, exist_ok=True)
        for name, says in self.known.rules.items():
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_text(says, encoding="utf-8")

    def models(self) -> list[dict[str, Any]]:
        """Asked by opening a conversation and closing it again. No message goes to an AI. Only those are asked that are known to
        answer without a sign-in page: another one could open a browser window that nobody wanted."""

        command = self.command()
        if command is None or not self.known.tells_models or self.known.is_signed_in() is False:
            return []
        self._make_folder()
        try:
            return asyncio.run(self._ask(command))
        except (MakerError, RequestError, OSError, TimeoutError, ConnectionError):
            return []

    async def _ask(self, command: list[str]) -> list[dict[str, Any]]:
        with tempfile.TemporaryFile() as complaints:
            async with self._started(_Nobody(), command, complaints.fileno()) as (agent, process), asyncio.timeout(ASK_SECONDS):
                me = Implementation(name="open-maker", title="Open Maker", version=__version__)
                await _while_it_runs(process, agent.initialize(PROTOCOL_VERSION, ClientCapabilities(), me))
                session = await _while_it_runs(process, agent.new_session(cwd=str(self.folder), mcp_servers=[]))
        options = {option.category: option for option in session.config_options or [] if isinstance(option, SessionConfigOptionSelect)}
        its = options.get("model")
        return from_agent(its.current_value, _choices(its), _choices(options.get("thought_level"))) if its else []

    @contextlib.asynccontextmanager
    async def _started(self, client: Client, command: list[str], complaints: int) -> AsyncIterator[tuple[Any, asyncio.subprocess.Process]]:
        """The agent, in a group of its own, so that it ends together with everything that it started."""

        process = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=complaints, limit=LONGEST_LINE,
            env={**programs.environment(), **self.known.more}, cwd=self.folder, start_new_session=True,
        )  # fmt: skip
        self._running.add(process.pid)
        agent = connect_to_agent(client, process.stdin, process.stdout)
        try:
            yield agent, process
        finally:
            await _end(process)
            self._running.discard(process.pid)
            await agent.close()

    def work(self, turn: Turn, how: How) -> None:
        command = self.command()
        if command is None:
            raise MakerError(409, "missing", f"{self.known.name} is not on this computer.")
        self._make_folder()
        word = self.door.open(turn)
        try:
            with tempfile.TemporaryFile() as complaints:
                try:
                    asyncio.run(self._turn(turn, command, word, how, complaints.fileno()))
                except MakerError as exc:
                    if turn.stopped:  # then its end is no surprise
                        return
                    if exc.code not in ("agent_silent", "agent_ended"):
                        raise
                    complaint = _complaint(complaints)
                    raise MakerError(exc.status, exc.code, f"{exc} It says: {complaint}" if complaint else str(exc)) from exc
                except (RequestError, OSError, TimeoutError, ConnectionError) as exc:
                    if turn.stopped:
                        return
                    why = str(exc)[:300]
                    if self.known.signed_in and self.known.is_signed_in() is False:
                        raise MakerError(409, "not_signed_in", self.known.how_to_sign_in()) from exc
                    raise MakerError(502, "agent_failed", f"{self.known.name} stopped. It says: {_complaint(complaints) or why or 'nothing'}") from exc
        finally:
            self.door.shut(word)

    async def _turn(self, turn: Turn, command: list[str], word: str, how: How, complaints: int) -> None:
        loop, client = asyncio.get_running_loop(), _Page(turn, tool_in_input=self.known.tool_in_input)
        async with self._started(client, command, complaints) as (agent, process):
            talks: list[str] = []  # the number of the conversation, once there is one

            def stop() -> None:
                async def cancel() -> None:
                    if talks:
                        with contextlib.suppress(Exception):
                            await asyncio.wait_for(agent.cancel(session_id=talks[0]), 2)
                    await _end(process)

                with contextlib.suppress(RuntimeError):  # the turn is over already
                    asyncio.run_coroutine_threadsafe(cancel(), loop)

            turn.on_stop(stop)  # from its very beginning: it may take a minute until it answers
            try:
                async with asyncio.timeout(BEGIN_SECONDS):
                    me = Implementation(name="open-maker", title="Open Maker", version=__version__)
                    hello = await _while_it_runs(process, agent.initialize(PROTOCOL_VERSION, ClientCapabilities(), me))
                    # A new conversation for each message, told everything that matters. So every agent works the same
                    # way, also those that cannot go on with an old one.
                    session = await _while_it_runs(process, agent.new_session(cwd=str(self.folder), mcp_servers=self._servers(turn, word)))
                    talks.append(session.session_id)
                    await self._set_up(agent, session, how)
            except TimeoutError as exc:
                raise MakerError(502, "agent_silent", f"{self.known.name} started, but did not answer within {BEGIN_SECONDS} seconds. Try it in the Terminal: {programs.join([Path(command[0]).name, *command[1:]])}") from exc

            sees = bool(hello.agent_capabilities and hello.agent_capabilities.prompt_capabilities and hello.agent_capabilities.prompt_capabilities.image)
            done = await _while_it_runs(process, agent.prompt(session_id=session.session_id, prompt=self._message(turn, sees=sees)))
            if done.stop_reason == "refusal":
                raise MakerError(422, "declined", "The agent declined to answer this. Try saying it another way.")

    async def _set_up(self, agent: Any, session: Any, how: How) -> None:
        """Which models it offers, how hard it can think, and what of both the person chose."""

        options = {option.category: option for option in session.config_options or [] if isinstance(option, SessionConfigOptionSelect)}
        its = options.get("model")
        if its is None:
            return
        levels, offered = _choices(options.get("thought_level")), _choices(its)
        self.settings.set(models={**(self.settings.get("models") or {}), self.id: from_agent(its.current_value, offered, levels)})
        for option, wanted, among in ((its, how.model, offered), (options.get("thought_level"), how.thinking, levels)):
            if option and wanted in among and wanted != option.current_value:
                await agent.set_config_option(config_id=option.id, session_id=session.session_id, value=wanted)

    def _servers(self, turn: Turn, word: str) -> list[McpServerStdio]:
        if not turn.tools:
            return []
        return [
            McpServerStdio(name=name, command=what["command"], args=what["args"], env=[EnvVariable(name=key, value=value) for key, value in what["env"].items()])
            for name, what in {NAME: self.door.program(word), **turn.programs}.items()
        ]

    def _message(self, turn: Turn, *, sees: bool) -> list[Any]:
        says = [turn.system_prompt] if turn.system_prompt else [instructions(self.plugins, turn.designs.knows()), ONLY_OURS, turn.context(whole=True)]
        blocks: list[Any] = [TextContentBlock(type="text", text="\n\n".join(part for part in says if part))]
        for about, picture in turn.pictures():
            blocks.append(TextContentBlock(type="text", text=about if sees else about + " (You can't see pictures, so ask if you need to know more.)"))
            if sees:
                blocks.append(ImageContentBlock(type="image", data=picture.data, mime_type=picture.media_type))
        return [*blocks, TextContentBlock(type="text", text=f"The person says:\n\n{turn.message}")]


class _Nobody(Client):
    """Stands at the page's end while an agent is only asked for its models: no message goes out, so nothing comes back."""


class OwnAgent(AcpAgent):
    """The one that the person names by its command.

    It always gets the rules of OpenCode and Cursor, whichever it is. Which one a command starts can't be read from it for certain: there is
    a path before it, the name of a model behind it, or a script around it. And what is meant for one agent means nothing to another. The
    rules of Copilot and Qwen stand in their commands, so whoever types those in has to bring them.
    """

    def __init__(self, settings: Settings, plugins: Plugins, door: ToolDoor) -> None:
        more, rules = ({name: says for one in agents().values() for name, says in getattr(one, kind).items()} for kind in ("more", "rules"))
        super().__init__(Known(id="agent", name="Another agent", program="", get="https://agentclientprotocol.com", sign_in="it", more=more, rules=rules), settings, plugins, door)

    def command(self) -> list[str] | None:
        try:
            parts = programs.split(self.settings.get("agent_command", ""))
        except ValueError:
            return None
        program = programs.find(parts[0]) if parts else None
        return [*program, *parts[1:]] if program else None


def _choices(option: Any) -> dict[str, str]:
    """Value and name of each. They may come in groups."""

    return {one.value: one.name for group in option.options for one in getattr(group, "options", [group])} if option else {}


def _complaint(file: Any) -> str:
    """What the agent wrote for its own Terminal: its first line that says what went wrong, or else its last one."""

    file.seek(0)
    lines = [line.strip() for line in re.sub(r"\x1b\[[0-9;]*m", "", file.read()[-200_000:].decode("utf-8", "replace")).splitlines()]
    told = [line for line in lines if re.search(r"error\b.*: .{12}|not logged in|unauthori[sz]ed", line, re.IGNORECASE)]
    return (told[0].rsplit("Error: ", 1)[-1] if told else next((line for line in reversed(lines) if line), ""))[:300]  # without the names of its errors


async def _end(process: asyncio.subprocess.Process) -> None:
    """It hears that nobody writes to it any more, and may end by itself. Then it is made to, together with what it started.

    Not on Windows: once an agent has ended by itself there, nobody finds what it had started. So all of it is ended first."""

    if WINDOWS and process.returncode is None:
        await asyncio.to_thread(end_tree, process.pid, strongly=True, ended=False)
    if process.stdin:
        process.stdin.close()
    for strongly in (False, True):
        if process.returncode is None:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(process.wait(), 1)
        await asyncio.to_thread(end_tree, process.pid, strongly=strongly, ended=process.returncode is not None)
    await process.wait()


async def _while_it_runs(process: asyncio.subprocess.Process, answer: Coroutine[Any, Any, Any]) -> Any:
    """The answer, or an error as soon as the agent has ended: a program that is gone does not answer."""

    asked, ended = asyncio.ensure_future(answer), asyncio.ensure_future(process.wait())
    try:
        await asyncio.wait({asked, ended}, return_when=asyncio.FIRST_COMPLETED)
        if asked.done() and not isinstance(asked.exception(), ConnectionError):  # a closed connection means the same
            return asked.result()
        raise MakerError(502, "agent_ended", "The agent ended before it answered. Start it in the Terminal once by itself: it may want you to sign in.")
    finally:
        for waiting in (asked, ended):
            waiting.cancel()


class _Page(Client):
    """What the agent tells and asks, passed on to the page."""

    def __init__(self, turn: Turn, *, tool_in_input: bool = False) -> None:
        self.turn, self.tool_in_input = turn, tool_in_input
        self._calls_of_ours: set[str] = set()  # by the number that the agent itself gave them
        self._given: dict[str, Any] = {}  # what each call was given, by the same number. Some agents don't say it again when they ask
        self._did_something = False  # since its last words: then the next ones are a paragraph of their own

    async def session_update(self, session_id: str, update: Any, **_more: Any) -> None:
        del session_id
        if self.tool_in_input and isinstance(update, (ToolCallStart, ToolCallProgress)) and isinstance(update.raw_input, dict) and update.raw_input:
            (self._calls_of_ours.add if _ours_by_input(update.raw_input) else self._calls_of_ours.discard)(update.tool_call_id)
        if isinstance(update, (ToolCallStart, ToolCallProgress)) and update.raw_input:
            self._given[update.tool_call_id] = update.raw_input
        if isinstance(update, ToolCallStart):
            self._did_something = True
        if isinstance(update, AgentMessageChunk) and isinstance(update.content, TextContentBlock):
            if self._did_something and self.turn.said:
                self.turn.text("\n\n")
            self._did_something = False
            self.turn.text(update.content.text)
        elif isinstance(update, ToolCallStart) and update.kind in ("edit", "delete", "move", "execute", "fetch") and not _ours(update):
            self.turn.line(f"The agent, on its own: {update.title[:160]}", "done")

    async def request_permission(self, session_id: str, tool_call: Any, options: list[Any], **_more: Any) -> RequestPermissionResponse:
        del session_id
        if not self.turn.tools:
            return RequestPermissionResponse(outcome=DeniedOutcome(outcome="cancelled"))
        if _ours(tool_call) or (tool_call.tool_call_id in self._calls_of_ours and tool_call.kind == "other"):
            once = next((option for option in options if option.kind == "allow_once"), None)
            if once:
                return RequestPermissionResponse(outcome=AllowedOutcome(outcome="selected", option_id=once.option_id))
        given = line_by_line(tool_call.raw_input or self._given.get(tool_call.tool_call_id))
        where = "\n".join(place.path for place in tool_call.locations or [] if json.dumps(place.path, ensure_ascii=False)[1:-1] not in given and place.path not in given)
        wants = whole("\n".join(part for part in (" ".join((tool_call.title or tool_call.name or "something it does not name").split()), given, where) if part))
        shown = [{"id": option.option_id, "says": option.name[:80], "kind": option.kind} for option in options]
        picked = await asyncio.to_thread(self.turn.may, wants, shown)
        if picked is None or picked not in {option.option_id for option in options}:
            return RequestPermissionResponse(outcome=DeniedOutcome(outcome="cancelled"))
        return RequestPermissionResponse(outcome=AllowedOutcome(outcome="selected", option_id=picked))


def _ours_by_input(said: dict[str, Any]) -> bool:
    """As Cursor notes a call: which server, which tool, and apart from them what the model gave it."""

    return set(said) == {"providerIdentifier", "toolName", "args"} and said["providerIdentifier"] == NAME and said["toolName"] in {tool["name"] for tool in TOOLS}


def _ours(tool_call: Any) -> bool:
    """Only by the tool's exact name. A title may hold words that the model chose, so it proves nothing."""

    return tool_call.name in OURS and tool_call.kind in (None, "other")

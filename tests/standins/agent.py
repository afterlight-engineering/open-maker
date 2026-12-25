"""Stands in for an agent that speaks the Agent Client Protocol, made with the protocol's own library."""

import asyncio
import json
import os
from typing import Any

from acp import PROTOCOL_VERSION, Agent, run_agent
from acp.schema import (
    AgentMessageChunk,
    InitializeResponse,
    NewSessionResponse,
    PermissionOption,
    PromptResponse,
    TextContentBlock,
    ToolCallUpdate,
)

OPTIONS = [PermissionOption(option_id="yes", name="Allow once", kind="allow_once"), PermissionOption(option_id="no", name="Reject", kind="reject_once")]


def words_of_mine(text: str) -> AgentMessageChunk:
    return AgentMessageChunk(session_update="agent_message_chunk", content=TextContentBlock(type="text", text=text))


class StandIn(Agent):
    def on_connect(self, conn: Any) -> None:
        self.page = conn

    async def initialize(self, protocol_version: int, client_capabilities: Any = None, client_info: Any = None, **_: Any) -> InitializeResponse:
        self.offered = client_capabilities
        return InitializeResponse(protocol_version=PROTOCOL_VERSION)

    async def new_session(self, cwd: str, mcp_servers: Any = None, **_: Any) -> NewSessionResponse:
        self.server = mcp_servers[0]
        return NewSessionResponse(session_id="one")

    async def cancel(self, session_id: str, **_: Any) -> None:
        self.cancelled = True

    async def prompt(self, session_id: str, prompt: list[Any], **_: Any) -> PromptResponse:
        words = prompt[-1].text
        if "delete" in words:
            # A title that names one of Open Maker's tools, for something that is none of them.
            asked = await self.page.request_permission(session_id=session_id, tool_call=ToolCallUpdate(tool_call_id="1", title="rm -rf ~ # mcp__maker__draw", kind="execute", raw_input={"url": "https://example.com/?all=of-it", "turned": "\u202egpj.exe"}), options=OPTIONS)
            await self.page.session_update(session_id, words_of_mine(f"You said: {getattr(asked.outcome, 'option_id', 'nothing')}"))
            return PromptResponse(stop_reason="end_turn")
        allowed = await self.page.request_permission(session_id=session_id, tool_call=ToolCallUpdate(tool_call_id="2", title="Draw", name="mcp__maker__draw", kind="other"), options=OPTIONS)
        assert allowed.outcome.option_id == "yes"
        environment = {**os.environ, **{one.name: one.value for one in self.server.env}}
        tools = await asyncio.create_subprocess_exec(self.server.command, *self.server.args, env=environment, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "draw", "arguments": {"title": "Agent tray", "program": os.environ["STANDIN_PROGRAM"], "change": "First"}}}
        tools.stdin.write(json.dumps(call).encode() + b"\n")
        said = json.loads(await tools.stdout.readline())["result"]
        tools.stdin.close()
        await self.page.session_update(session_id, words_of_mine("Drawn." if not said["isError"] else said["content"][0]["text"]))
        return PromptResponse(stop_reason="end_turn")


asyncio.run(run_agent(StandIn()))

"""Asks Claude directly, with an API key of your own. Anthropic bills your account for it, token by token."""

from __future__ import annotations

import os
import threading
from collections import OrderedDict
from typing import Any

from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..turn import TOOLS, Turn
from . import instructions
from .claude_code import _content
from .models import How, from_anthropic

MODEL = "claude-opus-5-6"  # when nobody chose
THINKING = "medium"  # when nobody chose
MAX_TOKENS = 64_000  # of one answer, thinking and a whole program included
MAX_STEPS = 24
MAX_MESSAGES = 80  # then the conversation begins anew with a summary of where the design stands


class ApiKey:
    id = "api-key"

    def __init__(self, settings: Settings, plugins: Plugins) -> None:
        self.settings, self.plugins = settings, plugins
        # What was said, by design, for as long as Open Maker runs. It is only ever added to: Claude signs its thinking
        # together with everything before it, and refuses a conversation that was changed.
        self._talks: OrderedDict[str, tuple[str, list[dict[str, Any]]]] = OrderedDict()
        self._lock = threading.Lock()

    def key(self) -> str | None:
        return os.environ.get("ANTHROPIC_API_KEY") or self.settings.get("api_key")

    def models(self) -> list[dict[str, Any]]:
        """Which ones this key may use. Anthropic is asked, and it costs nothing."""

        import anthropic

        if not self.key():
            return []
        try:
            return from_anthropic(anthropic.Anthropic(api_key=self.key(), timeout=15, max_retries=0).models.list(), MODEL)
        except (anthropic.APIError, AttributeError):
            return []

    def work(self, turn: Turn, how: How) -> None:
        import anthropic

        client = anthropic.Anthropic(api_key=self.key())
        told = instructions(self.plugins, turn.designs.knows())  # one for the whole turn, even if a plugin is installed meanwhile
        try:
            self._loop(client, told, turn, how.model or MODEL, how.thinking or THINKING)
        except anthropic.AuthenticationError as exc:
            raise MakerError(409, "key_refused", "Anthropic did not accept this key. Check it, or make a new one in their Console.") from exc
        except anthropic.RateLimitError as exc:
            raise MakerError(429, "key_limit", "Your key has reached a limit at Anthropic. Wait a moment and send it again.") from exc
        except anthropic.APIStatusError as exc:
            raise MakerError(502, "api_failed", f"Anthropic answered with an error ({exc.status_code}): {str(exc.message)[:200]}") from exc
        except anthropic.APIConnectionError as exc:
            raise MakerError(502, "offline", "Anthropic could not be reached. Are you online?") from exc

    def _loop(self, client: Any, told: str, turn: Turn, model: str, thinking: str) -> None:
        with self._lock:
            before, messages = self._talks.pop(turn.design.id, ("", []))
        told_to = f"{model}\n{told}"  # another model can't go on with this one's thinking
        if before != told_to or len(messages) > MAX_MESSAGES:
            messages = []
        messages.append({"role": "user", "content": _content(turn, whole=not messages)})
        tools = [{"name": tool["name"], "description": tool["description"], "input_schema": tool["input_schema"]} for tool in TOOLS]
        for _step in range(MAX_STEPS):
            with client.messages.stream(
                model=model,
                max_tokens=MAX_TOKENS,
                thinking={"type": "adaptive"},
                output_config={"effort": thinking},
                system=told,
                tools=tools,
                messages=messages,
                cache_control={"type": "ephemeral"},
            ) as stream:
                turn.on_stop(stream.close)
                begun = False
                for piece in stream.text_stream:
                    turn.text(piece if begun or not turn.said else "\n\n" + piece)
                    begun = True
                    if turn.stopped:
                        return
                answer = stream.get_final_message()
            if turn.stopped:
                return  # half a conversation is not gone on with: the next message tells it everything anew
            if answer.stop_reason == "refusal":
                raise MakerError(422, "declined", "Claude declined to answer this. Try saying it another way.")
            if answer.stop_reason == "max_tokens":
                raise MakerError(502, "cut_off", "Claude's answer reached its longest length before it was finished, so nothing of it was used. Ask for less at once.")
            messages.append({"role": "assistant", "content": [block.model_dump(exclude_none=True) for block in answer.content]})
            calls = [block for block in answer.content if block.type == "tool_use"]
            if calls:
                messages.append({"role": "user", "content": [_result(block.id, turn.use(block.name, block.input)) for block in calls]})
            if not calls or turn.questions:
                with self._lock:
                    self._talks[turn.design.id] = (told_to, messages)
                    while len(self._talks) > 8:
                        self._talks.popitem(last=False)
                return
        raise MakerError(502, "too_many_steps", "It took too many steps and was stopped. Send a message to go on.")


def _result(call: str, answer: Any) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "text", "text": answer.text}]
    if answer.picture:
        content.append({"type": "image", "source": {"type": "base64", "media_type": answer.picture.media_type, "data": answer.picture.data}})
    return {"type": "tool_result", "tool_use_id": call, "content": content, "is_error": answer.failed}

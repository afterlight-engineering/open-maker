"""Open Maker, for whoever has none of their own: the same models and the same credits as at open-maker.app, from the app on somebody's computer.

It works like a key at Anthropic's, only that our server stands in front, and that in the place of a key there is a pass that somebody gets by signing in
(:mod:`..signing_in`). What is said, the pictures that come along and the program of the design go there. The designs themselves stay on this computer.
"""

from __future__ import annotations

import contextlib
import http.client
import urllib.error
from typing import Any

from ..engine.errors import MakerError
from ..plugins import Plugins
from ..safe import Safe
from ..settings import Settings
from ..signing_in import AI, SigningIn, at_the_door
from ..turn import Turn
from .api_key import ApiKey
from .models import How

SIGNED_OUT = "You’ve been signed out of Open Maker. Sign in again to go on."
AGAIN = "You signed in anew while this was going on. Send it again."


class OursAI(ApiKey):
    id = "open-maker"
    @property
    def included(self) -> bool:
        return True

    @property
    def looks_up(self) -> bool:
        return False  # the credit service accepts only Open Maker's tools

    def __init__(self, settings: Settings, plugins: Plugins) -> None:
        super().__init__(settings, plugins)
        self.safe = Safe(settings)
        self.signing_in = SigningIn(self.safe, self._gives_back)
        self.me: dict[str, Any] | None = None

    def key(self) -> str | None:
        return self.safe.read() or None

    def client(self, **how: Any) -> Any:
        """Only to our server, and with nothing but the pass. The library would also send what somebody has set for a gateway of their own, and would follow our server
        to another one with the pass in its hand."""

        import anthropic

        client = anthropic.Anthropic(api_key=self.key() or "", base_url=AI, max_retries=0, http_client=anthropic.DefaultHttpxClient(follow_redirects=False), **how)
        client._custom_headers = {}  # what stood in ANTHROPIC_CUSTOM_HEADERS. There is no other way to leave it out  # noqa: SLF001
        return client

    def work(self, turn: Turn, how: How) -> None:
        try:
            super().work(turn, how)
        except MakerError as exc:
            import anthropic

            if not isinstance(exc.__cause__, anthropic.APIStatusError) or exc.__cause__.status_code != 401:
                raise
            refused = exc.__cause__.response.request.headers.get("x-api-key", "")
            raise MakerError(409, "signed_out", SIGNED_OUT if self._was_refused(refused) else AGAIN) from None

    def _was_refused(self, one: str) -> bool:
        """Our server doesn't know this pass any more. ``False``: there is a newer one by now, and that one stays."""

        if not self.safe.forget(only=one):
            return False
        self.me = None
        return True

    def who(self) -> dict[str, Any] | None:
        """Name, plan and credits, for the row in the window. The last answer stays when nobody answers now."""

        one = self.key()
        if not one:
            self.me = None
            return None
        try:
            said = at_the_door(one, "/-/app/me")
            if self.key() != one:
                return self.me
            self.me = {name: said[name] for name in ("name", "called", "plan", "largest", "again", "sells", "credits") if name in said}
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                self._was_refused(one)
        except (OSError, http.client.HTTPException, TypeError, ValueError):
            pass
        return self.me

    def signs_out(self) -> None:
        """Here at once. Our server hears it when it can be reached. If it can't, the app stays on the Account page until somebody takes it back there."""

        self.safe.again()
        gone = self.key()
        self.safe.forget()
        self.me = None
        if gone:
            self._gives_back(gone)

    @staticmethod
    def _gives_back(one: str) -> None:
        with contextlib.suppress(OSError, http.client.HTTPException, ValueError):
            at_the_door(one, "/-/app/pass", "DELETE")

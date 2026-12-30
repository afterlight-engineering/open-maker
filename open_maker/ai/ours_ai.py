"""Open Maker, for whoever has none of their own: the same models and the same credits as at open-maker.app, from the app on somebody's computer.

It works like a key at Anthropic's, only that our server stands in front, and that in the place of a key there is a pass that somebody gets by signing in
(:mod:`..signing_in`). What is said, the pictures that come along and the program of the design go there. The designs themselves stay on this computer.
"""

from __future__ import annotations

import contextlib
import http.client
import secrets
import threading
import urllib.error
from typing import Any

from .. import hosted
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


class OursAI:
    id = "open-maker"
    included = True
    looks_up = False

    def __init__(self, settings: Settings, plugins: Plugins) -> None:
        self.settings, self.plugins = settings, plugins
        self.safe = Safe(settings)
        self.signing_in = SigningIn(self.safe, self._gives_back)
        self._lock = threading.Lock()
        self._session: Session | None = None

    def key(self) -> str | None:
        return self.safe.read() or None

    def session(self) -> Session | None:
        """A new pass means a new profile, credit balance and conversation cache."""
        with self._lock:
            key = self.key()
            if not key:
                self._session = None
            elif self._session is None or self._session.key() != key:
                self._session = Session(self, key)
            return self._session

    def for_message(self) -> Session:
        session = self.session()
        if session is None:
            raise MakerError(409, "signed_out", SIGNED_OUT)
        return session

    def work(self, turn: Turn, how: How) -> None:
        self.for_message().work(turn, how)

    def models(self) -> list[dict[str, Any]]:
        session = self.session()
        return session.models() if session else []

    def who(self) -> dict[str, Any] | None:
        session = self.session()
        if session is None:
            return None
        try:
            said = at_the_door(session.key(), "/-/app/me")
            session.me = {name: said[name] for name in ("name", "called", "plan", "largest", "again", "sells", "credits") if name in said}
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                self.safe.forget(only=session.key())
        except (OSError, http.client.HTTPException, TypeError, ValueError):
            pass
        return session.me if self.session() is session else None

    def signs_out(self) -> None:
        """Here at once. Our server hears it when it can be reached. If it can't, the app stays on the Account page until somebody takes it back there."""

        self.safe.again()
        gone = self.key()
        self.safe.forget()
        self.session()
        if gone:
            self._gives_back(gone)

    @staticmethod
    def _gives_back(one: str) -> None:
        with contextlib.suppress(OSError, http.client.HTTPException, ValueError):
            at_the_door(one, "/-/app/pass", "DELETE")


class Session(ApiKey):
    """One sign-in. A queued message and its final credit check always use the same pass."""

    id = OursAI.id

    def __init__(self, owner: OursAI, key: str) -> None:
        super().__init__(owner.settings, owner.plugins)
        self.owner, self._key = owner, key
        self.number = secrets.token_hex(12)  # Only a change marker for the page, unrelated to the pass.
        self.me: dict[str, Any] | None = None
        self.left = hosted.Left(self.client)

    @property
    def included(self) -> bool:
        return True

    @property
    def looks_up(self) -> bool:
        return False

    def key(self) -> str:
        return self._key

    def client(self, **how: Any) -> Any:
        """Only to our server, and with nothing but the pass. The library would also send what somebody has set for a gateway of their own, and would follow our server
        to another one with the pass in its hand."""

        import anthropic

        client = anthropic.Anthropic(api_key=self.key() or "", base_url=AI, max_retries=0, http_client=anthropic.DefaultHttpxClient(follow_redirects=False), **how)
        client._custom_headers = {}  # what stood in ANTHROPIC_CUSTOM_HEADERS. There is no other way to leave it out  # noqa: SLF001
        return client

    def work(self, turn: Turn, how: How) -> None:
        # A different design may have held the queue while somebody signed out.
        if self.owner.session() is not self:
            raise MakerError(409, "signed_out", AGAIN if self.owner.key() else SIGNED_OUT)
        try:
            super().work(turn, how)
        except MakerError as exc:
            import anthropic

            if not isinstance(exc.__cause__, anthropic.APIStatusError) or exc.__cause__.status_code != 401:
                raise
            refused = exc.__cause__.response.request.headers.get("x-api-key", "")
            raise MakerError(409, "signed_out", SIGNED_OUT if self.owner.safe.forget(only=refused) else AGAIN) from None

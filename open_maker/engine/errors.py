"""The envelope that every answer of the server comes in, and the errors a person can do something about."""

from __future__ import annotations

from typing import Any


class MakerError(ValueError):
    """An expected error, in words that the page can show."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        fields: dict[str, str] | None = None,
        traceback: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.fields = fields
        self.traceback = traceback


def envelope(*, data: Any = None, error: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"ok": error is None, "data": data if error is None else None, "error": error}


def error_payload(error: MakerError) -> dict[str, Any]:
    body: dict[str, Any] = {"code": error.code, "message": str(error)}
    if error.fields:
        body["fields"] = error.fields
    if error.traceback:
        body["traceback"] = error.traceback
    return envelope(error=body)


def require_object(payload: Any, name: str = "Request JSON") -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise MakerError(400, "invalid_request", f"{name} must be an object.")
    return payload

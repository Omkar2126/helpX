"""Context variables shared across the request lifecycle."""

from __future__ import annotations

from contextvars import ContextVar

request_id_ctx: ContextVar[str | None] = ContextVar("helpx_request_id", default=None)
client_ip_ctx: ContextVar[str | None] = ContextVar("helpx_client_ip", default=None)


def get_request_id() -> str | None:
    return request_id_ctx.get()

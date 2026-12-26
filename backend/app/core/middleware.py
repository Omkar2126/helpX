"""ASGI middleware: request-id correlation, access logs, security headers, body-size cap, metrics."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core import metrics
from app.core.config import get_settings
from app.core.context import client_ip_ctx, request_id_ctx

access_logger = logging.getLogger("helpx.access")
error_logger = logging.getLogger("helpx.http")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(self)"),
    (b"cross-origin-opener-policy", b"same-origin"),
]


class _BodyTooLarge(Exception):
    pass


def _error_body(code: str, message: str, request_id: str) -> bytes:
    return json.dumps(
        {"error": {"code": code, "message": message, "details": {}, "request_id": request_id}}
    ).encode("utf-8")


class HelpXMiddleware:
    """Single pure-ASGI middleware so it composes cleanly with streaming/websockets."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def _send_json(
        self, send: Send, status: int, payload: bytes, request_id: str, extra_headers: list[tuple[bytes, bytes]] | None = None
    ) -> None:
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(payload)).encode()),
            (b"x-request-id", request_id.encode()),
            (b"cache-control", b"no-store"),
            *extra_headers_or_empty(extra_headers),
        ]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": payload})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        headers = Headers(scope=scope)
        incoming = headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex
        method = scope.get("method", "GET")
        path = scope.get("path", "/")

        client_ip: str | None = None
        if settings.TRUST_PROXY_HEADERS:
            forwarded = headers.get("x-forwarded-for")
            if forwarded:
                client_ip = forwarded.split(",")[0].strip()[:64]
        if not client_ip:
            client = scope.get("client")
            if client:
                client_ip = str(client[0])[:64]

        token = request_id_ctx.set(request_id)
        ip_token = client_ip_ctx.set(client_ip)
        started = time.perf_counter()
        metrics.inc_in_flight(1)

        status_code = 500
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = int(message["status"])
                raw_headers = list(message.get("headers") or [])
                existing = {name.lower() for name, _ in raw_headers}
                raw_headers.append((b"x-request-id", request_id.encode()))
                if path.startswith(("/api/", "/storage/")) and b"cache-control" not in existing:
                    raw_headers.append((b"cache-control", b"no-store"))
                for name, value in _SECURITY_HEADERS:
                    if name not in existing:
                        raw_headers.append((name, value))
                if settings.is_production and b"strict-transport-security" not in existing:
                    raw_headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message = {**message, "headers": raw_headers}
            await send(message)

        try:
            content_length = headers.get("content-length")
            max_bytes = None if path.startswith("/api/v1/storage/local/") else settings.MAX_JSON_BODY_BYTES
            if content_length is not None and max_bytes is not None:
                try:
                    declared = int(content_length)
                except ValueError:
                    declared = 0
                if declared > max_bytes:
                    status_code = 413
                    await self._send_json(
                        send, 413, _error_body("PAYLOAD_TOO_LARGE", "Request body is too large.", request_id), request_id
                    )
                    return

            received = 0
            raw_receive = receive

            async def limited_receive() -> Message:
                nonlocal received
                message = await raw_receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b"") or b"")
                    if max_bytes is not None and received > max_bytes:
                        raise _BodyTooLarge()
                return message

            await self.app(scope, limited_receive, send_wrapper)
        except _BodyTooLarge:
            if not response_started:
                await self._send_json(
                    send, 413, _error_body("PAYLOAD_TOO_LARGE", "Request body is too large.", request_id), request_id
                )
            status_code = 413
        except Exception:
            error_logger.exception("Unhandled error while processing %s %s", method, path)
            if not response_started:
                try:
                    await self._send_json(
                        send,
                        500,
                        _error_body("INTERNAL_ERROR", "An unexpected error occurred.", request_id),
                        request_id,
                    )
                except Exception:  # pragma: no cover - connection already gone
                    pass
            status_code = 500
            return
        finally:
            elapsed = time.perf_counter() - started
            metrics.inc_in_flight(-1)
            route = scope.get("route")
            path_template = getattr(route, "path", None) or ("unmatched" if status_code == 404 else path)
            metrics.observe_request(method, path_template, status_code, elapsed)
            access_logger.info(
                "%s %s -> %s (%.1f ms)",
                method,
                path,
                status_code,
                elapsed * 1000.0,
                extra={
                    "http_method": method,
                    "http_path": path,
                    "http_status": status_code,
                    "duration_ms": round(elapsed * 1000.0, 2),
                    "client_ip": client_ip,
                },
            )
            request_id_ctx.reset(token)
            client_ip_ctx.reset(ip_token)


def extra_headers_or_empty(value: list[tuple[bytes, bytes]] | None) -> list[tuple[bytes, bytes]]:
    return list(value or [])

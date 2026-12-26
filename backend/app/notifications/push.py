"""Push notification senders (Expo Push and logging/dev).

Expo Push is the only real push provider. Expo delivers to Android through
FCM/APNs on its own infrastructure using the ``ExpoPushToken`` registered by
the device; this backend holds no FCM credentials and makes no direct FCM/APNs
calls.

Provider calls are only made by the outbox worker — never inside an API request
transaction. Missing configuration surfaces as per-message failures so the
outbox can retry or record them honestly.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PushMessage:
    token: str
    title: str
    body: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PushResult:
    token: str
    ok: bool
    invalid_token: bool = False
    error: str | None = None


class PushSender(Protocol):
    def send(self, messages: list[PushMessage]) -> list[PushResult]:  # pragma: no cover - protocol
        ...


def _stringify_data(data: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in (data or {}).items():
        if value is None:
            continue
        if isinstance(value, bool):
            result[str(key)] = "true" if value else "false"
        elif isinstance(value, (dict, list)):
            result[str(key)] = json.dumps(value, default=str)[:1000]
        else:
            result[str(key)] = str(value)[:1000]
    return result


class LogPushSender:
    """Development sender: logs payloads instead of delivering them."""

    def send(self, messages: list[PushMessage]) -> list[PushResult]:
        for message in messages:
            logger.info(
                "push.log token=%s… title=%r", message.token[:10], message.title,
                extra={"push_token": message.token[:12], "push_title": message.title},
            )
        return [PushResult(token=m.token, ok=True) for m in messages]


_EXPO_INVALID_TOKEN_ERRORS = {"DeviceNotRegistered", "InvalidCredentials", "MismatchSenderId"}


class ExpoPushSender:
    def __init__(self, url: str, access_token: str = "", timeout: float = 10.0) -> None:
        self.url = url
        self.access_token = access_token
        self.timeout = timeout

    def _send_batch(self, batch: list[PushMessage]) -> list[PushResult]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        payload = [
            {
                "to": message.token,
                "title": message.title[:160],
                "body": message.body[:1000],
                "data": _stringify_data(message.data),
                "sound": "default",
                "priority": "high",
                "channelId": "helpx-alerts",
            }
            for message in batch
        ]
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(self.url, json=payload, headers=headers)
            if response.status_code >= 400:
                error = f"expo HTTP {response.status_code}"
                return [PushResult(token=m.token, ok=False, error=error) for m in batch]
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            error = f"expo transport error: {exc.__class__.__name__}"
            return [PushResult(token=m.token, ok=False, error=error) for m in batch]

        tickets = body.get("data") if isinstance(body, dict) else None
        if not isinstance(tickets, list) or len(tickets) != len(batch):
            return [PushResult(token=m.token, ok=False, error="expo returned unexpected response") for m in batch]
        results: list[PushResult] = []
        for message, ticket in zip(batch, tickets):
            if isinstance(ticket, dict) and ticket.get("status") == "ok":
                results.append(PushResult(token=message.token, ok=True))
                continue
            error_code = ""
            error_message = "expo rejected message"
            if isinstance(ticket, dict):
                details = ticket.get("details") or {}
                error_code = str(details.get("error") or ticket.get("message") or "")
                error_message = str(ticket.get("message") or error_code or error_message)
            results.append(
                PushResult(
                    token=message.token,
                    ok=False,
                    invalid_token=error_code in _EXPO_INVALID_TOKEN_ERRORS,
                    error=error_message[:400],
                )
            )
        return results

    def send(self, messages: list[PushMessage]) -> list[PushResult]:
        results: list[PushResult] = []
        for start in range(0, len(messages), 100):
            results.extend(self._send_batch(messages[start : start + 100]))
        return results


@lru_cache(maxsize=8)
def _build_sender(provider: str, expo_url: str, expo_token: str) -> PushSender:
    if provider == "expo":
        return ExpoPushSender(expo_url, expo_token)
    return LogPushSender()


def get_push_sender(provider: str | None = None) -> PushSender:
    settings = get_settings()
    chosen = provider or settings.PUSH_PROVIDER
    return _build_sender(chosen, settings.EXPO_PUSH_URL, settings.EXPO_ACCESS_TOKEN)


def clear_push_sender_cache() -> None:
    _build_sender.cache_clear()

"""Rate limiter unit tests and end-to-end 429 behaviour."""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.core.errors import RateLimitError
from app.core.rate_limit import check_rate_limit, reset_rate_limits


def test_check_rate_limit_disabled_by_default():
    settings = get_settings()
    assert settings.RATE_LIMIT_ENABLED is False
    reset_rate_limits()
    for _ in range(50):
        result = check_rate_limit("unit:disabled", limit=2, window_seconds=60)
        assert result.allowed is True
        assert result.limit == 2
        assert result.remaining == 2
        assert result.reset_after == 0


def test_check_rate_limit_fixed_window_and_reset():
    settings = get_settings()
    settings.RATE_LIMIT_ENABLED = True
    reset_rate_limits()
    try:
        first = check_rate_limit("unit:window", limit=3, window_seconds=60)
        assert (first.allowed, first.remaining, first.reset_after >= 1) == (True, 2, True)
        second = check_rate_limit("unit:window", limit=3, window_seconds=60)
        assert second.remaining == 1
        third = check_rate_limit("unit:window", limit=3, window_seconds=60)
        assert third.remaining == 0
        with pytest.raises(RateLimitError) as excinfo:
            check_rate_limit("unit:window", limit=3, window_seconds=60)
        error = excinfo.value
        assert error.status_code == 429
        assert error.code == "RATE_LIMITED"
        assert error.retry_after >= 1
        assert "try again" in error.message.lower()

        # Exceeding the limit does not poison a different bucket.
        other = check_rate_limit("unit:other", limit=3, window_seconds=60)
        assert other.remaining == 2

        # Reset clears the in-memory buckets.
        reset_rate_limits()
        again = check_rate_limit("unit:window", limit=3, window_seconds=60)
        assert again.remaining == 2
    finally:
        settings.RATE_LIMIT_ENABLED = False
        reset_rate_limits()


def test_check_rate_limit_is_in_process_only():
    # There is no shared store: buckets live in this process's memory and are
    # keyed independently per identity/route scope.
    settings = get_settings()
    assert not hasattr(settings, "REDIS_URL")
    settings.RATE_LIMIT_ENABLED = True
    reset_rate_limits()
    try:
        for _ in range(2):
            assert check_rate_limit("unit:memory-a", limit=2, window_seconds=60).allowed
        with pytest.raises(RateLimitError):
            check_rate_limit("unit:memory-a", limit=2, window_seconds=60)
        # Another key is unaffected.
        assert check_rate_limit("unit:memory-b", limit=2, window_seconds=60).allowed
    finally:
        settings.RATE_LIMIT_ENABLED = False
        reset_rate_limits()


def test_http_rate_limit_envelope_headers_and_recovery(api, monkeypatch, citizen, volunteer):
    # Create the actor before switching the limiter on so setup traffic is unaffected.
    settings = get_settings()
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    reset_rate_limits()
    try:
        payload = {
            "reported_account_id": volunteer.id,
            "category": "other",
            "description": "Rate-limit test safety report, filed for exercising limits.",
        }
        for i in range(10):
            response = api.post("/safety/reports", citizen, json=payload)
            assert response.status_code == 201, (i, response.text)

        blocked = api.post("/safety/reports", citizen, json=payload)
        assert blocked.status_code == 429, blocked.text
        body = blocked.json()
        assert body["error"]["code"] == "RATE_LIMITED"
        assert body["error"]["request_id"]
        assert "try again" in body["error"]["message"].lower()
        retry_after = blocked.headers.get("Retry-After")
        assert retry_after is not None and retry_after.isdigit() and int(retry_after) >= 1
        # 429 is not a bearer-challenge failure.
        assert "WWW-Authenticate" not in blocked.headers

        # The limit is per identity: another verified citizen has their own bucket.
        other = api.ready_citizen(None, "ratelimit-other")
        allowed = api.post("/safety/reports", other, json=payload)
        assert allowed.status_code == 201, allowed.text

        # Clearing buckets (as a new window would) restores access.
        reset_rate_limits()
        recovered = api.post("/safety/reports", citizen, json=payload)
        assert recovered.status_code == 201, recovered.text
    finally:
        reset_rate_limits()


def test_http_rate_limit_unauthenticated_scope_is_per_ip(api, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    reset_rate_limits()
    try:
        # The public taxonomy endpoint is limited to 120 requests/minute per IP.
        for i in range(120):
            response = api.get("/categories")
            assert response.status_code == 200, (i, response.text)
        blocked = api.get("/categories")
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"
        assert int(blocked.headers["Retry-After"]) >= 1
        # A different scope on the same IP is independent.
        institutions = api.get("/institutions")
        assert institutions.status_code == 200
    finally:
        reset_rate_limits()

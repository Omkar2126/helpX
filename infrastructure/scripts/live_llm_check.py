#!/usr/bin/env python3
"""Live end-to-end check of LLM-backed request classification.

Run inside the API container AFTER pointing the API at an OpenAI-compatible
provider. The optional local Ollama profile works without any paid API key:

    # infrastructure/.env
    AI_PROVIDER=openai_compatible
    AI_BASE_URL=http://ollama:11434/v1
    AI_API_KEY=ollama
    AI_MODEL=qwen2.5:1.5b
    AI_TIMEOUT_SECONDS=120

    docker compose --profile scanner --profile llm up -d --build api worker

(``docker compose --profile llm up -d ollama`` + ``docker compose --profile llm
run --rm ollama-pull`` fetches the model; see README.)

Then, from infrastructure/:

    Get-Content -Raw scripts/live_llm_check.py | docker compose exec -T api python -

The script registers a throwaway citizen and calls ``POST /api/v1/ai/classify``
twice. It asserts that the stored classification row really came from the LLM
(``provider == "openai_compatible"``, ``fallback_used == False``) and that the
emergency safety rules still force the medical-emergency category / high
priority. If no provider is configured it exits with a clear message instead
of pretending an LLM was used.
"""

from __future__ import annotations

import os
import sys
import time
import traceback
import uuid

import httpx
from sqlalchemy import select

BASE = os.environ.get("LIVE_BASE_URL", "http://127.0.0.1:8000")
API = "/api/v1"
PASSWORD = "LiveLlmCheck!2026"

EMERGENCY_TEXT = (
    "My father has severe chest pain and cannot breathe properly, please help urgently!"
)
PRACTICAL_TEXT = (
    "The ceiling fan in my bedroom sparks and buzzes whenever I switch it on. "
    "I need an electrician or someone with electrical safety training to check the wiring."
)


def run() -> None:
    from app.core.config import get_settings
    from app.db.session import get_session_factory
    from app.models.requests import AIClassification
    from app.models.taxonomy import HelpCategory

    settings = get_settings()
    if settings.AI_PROVIDER != "openai_compatible" or not settings.AI_API_KEY:
        raise AssertionError(
            "No live LLM provider is configured for this API container "
            f"(AI_PROVIDER={settings.AI_PROVIDER!r}, AI_API_KEY set={bool(settings.AI_API_KEY)}). "
            "Set AI_PROVIDER=openai_compatible, AI_BASE_URL, AI_API_KEY and AI_MODEL in "
            "infrastructure/.env and recreate api/worker."
        )
    if settings.AI_BASE_URL.startswith("https://api.openai.com"):
        raise AssertionError(
            "AI_BASE_URL is still the default OpenAI URL; configure the provider you intend to verify."
        )

    suffix = time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6]
    with httpx.Client(base_url=BASE, timeout=180.0) as client:
        reg = client.post(
            f"{API}/auth/register",
            json={
                "role": "citizen",
                "full_name": "Live LLM Check Citizen",
                "email": f"live-llm-{suffix}@example.com",
                "password": PASSWORD,
                "date_of_birth": "1991-04-12",
                "city": "New Delhi",
                "state": "Delhi",
                "locality": "Central Delhi",
            },
        )
        assert reg.status_code == 201, f"register failed: {reg.status_code} {reg.text[:400]}"
        headers = {"Authorization": f"Bearer {reg.json()['tokens']['access_token']}"}

        def classify(label: str, text: str) -> dict:
            started = time.perf_counter()
            response = client.post(f"{API}/ai/classify", headers=headers, json={"text": text})
            elapsed = time.perf_counter() - started
            assert response.status_code == 200, (
                f"{label} classify failed: {response.status_code} {response.text[:600]}"
            )
            body = response.json()
            body["_elapsed_seconds"] = round(elapsed, 2)
            return body

        practical = classify("practical", PRACTICAL_TEXT)
        emergency = classify("emergency", EMERGENCY_TEXT)

        # ── Practical request: the LLM itself must produce the classification ──
        assert practical["provider"] == "openai_compatible", practical
        assert practical["model"] == settings.AI_MODEL, practical
        assert practical["fallback_used"] is False, practical
        assert practical["suggested_category_slug"], practical
        assert practical["category"] is not None, practical
        assert practical["priority_tier"] in ("low", "medium", "high"), practical
        assert practical["urgency"] in ("low", "normal", "high", "critical"), practical
        assert practical["explanation"].strip(), practical

        # ── Emergency request: safety policy can never be weakened by the LLM ──
        assert emergency["provider"] == "openai_compatible", emergency
        assert emergency["model"] == settings.AI_MODEL, emergency
        assert emergency["fallback_used"] is False, emergency
        assert emergency["suggested_category_slug"] == "medical_emergency", emergency
        assert emergency["priority_tier"] == "high", emergency
        assert emergency["urgency"] in ("high", "critical"), emergency
        assert emergency["professional_assistance_recommended"] is True, emergency
        assert "possible_medical_emergency" in (emergency["risk_indicators"] or []), emergency

        # ── Verify the persisted audit rows actually came from the LLM ──
        db = get_session_factory()()
        try:
            active_slugs = set(db.scalars(select(HelpCategory.slug)).all())
            assert practical["suggested_category_slug"] in active_slugs, practical
            for body, label in ((practical, "practical"), (emergency, "emergency")):
                row = db.get(AIClassification, uuid.UUID(body["id"]))
                assert row is not None, f"{label}: AIClassification row not found"
                assert row.provider == "openai_compatible", (label, row.provider)
                assert row.model == settings.AI_MODEL, (label, row.model)
                assert row.fallback_used is False, (label, row.fallback_used)
        finally:
            db.close()

        print("LIVE LLM CLASSIFICATION CHECK PASSED", flush=True)
        print(
            f"  provider={settings.AI_PROVIDER} model={settings.AI_MODEL} "
            f"base_url={settings.AI_BASE_URL}",
            flush=True,
        )
        for label, body in (("practical", practical), ("emergency", emergency)):
            print(
                f"  [{label}] {body['_elapsed_seconds']}s -> "
                f"category={body['suggested_category_slug']} subcategory={body['subcategory']} "
                f"priority={body['priority_tier']} urgency={body['urgency']} "
                f"skills={body['required_skills']} risks={body['risk_indicators']} "
                f"professional={body['professional_assistance_recommended']} "
                f"clarification={body['clarification_required']} confidence={body['confidence']}",
                flush=True,
            )
            print(f"    explanation={body['explanation']!r}", flush=True)


if __name__ == "__main__":
    try:
        run()
    except Exception:
        print("\n==== LIVE LLM CLASSIFICATION CHECK FAILED ====", flush=True)
        traceback.print_exc()
        sys.exit(1)

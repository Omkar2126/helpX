"""AI classification: deterministic fallback, provider failures and safety escalation rules."""

from __future__ import annotations

from sqlalchemy import select

from app.ai import classifier
from app.ai.schemas import AIClassificationOutput
from app.ai.provider import AIProviderError
from app.models.requests import AIClassification
from tests.conftest import API

EMERGENCY_TEXT = "My father has severe chest pain and cannot breathe properly, please help urgently!"
LOW_TEXT = "I need someone to help me clean my kitchen and wash the dishes this evening, nothing urgent."


class FakeProvider:
    def __init__(self, result=None, exc=None):
        self.result = result
        self.exc = exc
        self.calls = 0

    def complete_json(self, system_prompt: str, user_prompt: str):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.result


def test_classify_emergency_text_uses_rules_fallback(api, citizen):
    response = api.post("/ai/classify", citizen, json={"text": EMERGENCY_TEXT})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "rules-fallback"
    assert body["fallback_used"] is True
    assert body["suggested_category_slug"] == "medical_emergency"
    assert body["priority_tier"] == "high"
    assert body["urgency"] == "critical"
    assert body["professional_assistance_recommended"] is True
    assert "possible_medical_emergency" in body["risk_indicators"]
    assert "112" in body["explanation"]


def test_classify_low_priority_text(api, citizen):
    body = api.post("/ai/classify", citizen, json={"text": LOW_TEXT}).json()
    assert body["suggested_category_slug"] == "daily_assistance"
    assert body["priority_tier"] == "low"
    assert body["urgency"] == "normal"
    assert body["professional_assistance_recommended"] is False
    assert body["clarification_required"] is False


def test_classify_unclear_text_requests_clarification_and_persists(api, citizen, db):
    body = api.post(
        "/ai/classify", citizen, json={"text": "Something maybe perhaps I am not sure what I need."}
    ).json()
    assert body["suggested_category_slug"] == "other"
    assert body["clarification_required"] is True
    assert body["clarification_question"]
    assert body["confidence"] <= 0.3

    rows = list(db.scalars(select(AIClassification)).all())
    assert len(rows) == 1
    assert rows[0].id == __import__("uuid").UUID(body["id"])
    assert rows[0].input_text.startswith("Something maybe")


def test_short_or_invalid_text_rejected(api, citizen):
    too_short = api.post("/ai/classify", citizen, json={"text": "hi"})
    assert too_short.status_code == 422
    extra = api.post("/ai/classify", citizen, json={"text": LOW_TEXT, "evil": True})
    assert extra.status_code == 422


def test_llm_output_cannot_downgrade_an_emergency(api, citizen, db, monkeypatch):
    fake = FakeProvider(
        result={
            "category_slug": "daily_assistance",
            "subcategory": "household_chores",
            "priority_tier": "low",
            "urgency": "low",
            "required_skills": ["household_chores"],
            "risk_indicators": [],
            "professional_assistance_recommended": False,
            "clarification_required": False,
            "explanation": "Just some cleaning help.",
            "confidence": 0.97,
        }
    )
    monkeypatch.setattr(classifier, "get_ai_provider", lambda: fake)

    response = api.post("/ai/classify", citizen, json={"text": EMERGENCY_TEXT})
    assert response.status_code == 200, response.text
    body = response.json()
    assert fake.calls == 1
    assert body["provider"] == "openai_compatible"
    assert body["fallback_used"] is False
    # The LLM tried to classify a medical emergency as low-priority cleaning; safety rules overrode it.
    assert body["suggested_category_slug"] == "medical_emergency"
    assert body["subcategory"] != "household_chores"
    assert body["priority_tier"] == "high"
    assert body["urgency"] in ("high", "critical")
    assert body["professional_assistance_recommended"] is True
    assert "possible_medical_emergency" in body["risk_indicators"]
    assert body["confidence"] <= 0.75
    assert "Emergency keywords detected" in body["explanation"]

    # Raw model output is kept for audit.
    row = db.scalar(select(AIClassification))
    assert row.raw_output["priority_tier"] == "low"
    assert row.fallback_used is False


def test_llm_output_cannot_lower_category_tier(api, citizen, monkeypatch):
    fake = FakeProvider(
        result={
            "category_slug": "educational_support",
            "subcategory": "tutoring",
            "priority_tier": "low",
            "urgency": "low",
            "required_skills": [],
            "risk_indicators": [],
            "professional_assistance_recommended": False,
            "clarification_required": False,
            "explanation": "Tutoring help.",
            "confidence": 0.9,
        }
    )
    monkeypatch.setattr(classifier, "get_ai_provider", lambda: fake)
    body = api.post(
        "/ai/classify",
        citizen,
        json={"text": "I need a maths tutor for my daughter's exam preparation next week."},
    ).json()
    # educational_support is a Medium-priority category; the model said low → raised to medium.
    assert body["suggested_category_slug"] == "educational_support"
    assert body["priority_tier"] == "medium"
    # Skills are derived from the trusted catalogue, never from arbitrary model output.
    assert body["required_skills"] == ["tutoring"]


def test_llm_unknown_slug_or_bad_payload_falls_back(api, citizen, monkeypatch):
    fake = FakeProvider(
        result={
            "category_slug": "definitely_not_a_category",
            "priority_tier": "low",
            "urgency": "low",
        }
    )
    monkeypatch.setattr(classifier, "get_ai_provider", lambda: fake)
    body = api.post("/ai/classify", citizen, json={"text": EMERGENCY_TEXT}).json()
    assert body["fallback_used"] is True
    assert body["provider"] == "rules-fallback"
    assert body["suggested_category_slug"] == "medical_emergency"
    assert body["priority_tier"] == "high"


def test_llm_provider_error_falls_back(api, citizen, monkeypatch):
    fake = FakeProvider(exc=AIProviderError("timeout"))
    monkeypatch.setattr(classifier, "get_ai_provider", lambda: fake)
    body = api.post("/ai/classify", citizen, json={"text": LOW_TEXT}).json()
    assert body["fallback_used"] is True
    assert body["provider"] == "rules-fallback"
    assert body["suggested_category_slug"] == "daily_assistance"


def test_llm_invalid_json_shape_falls_back(api, citizen, monkeypatch):
    fake = FakeProvider(result={"category_slug": "daily_assistance", "priority_tier": "super-high"})
    monkeypatch.setattr(classifier, "get_ai_provider", lambda: fake)
    body = api.post("/ai/classify", citizen, json={"text": LOW_TEXT}).json()
    assert body["fallback_used"] is True
    assert body["suggested_category_slug"] == "daily_assistance"


def test_ai_provider_direct_helper_on_rules(api, citizen, db):
    from app.services.seed import seed_reference_data  # already seeded by fixture
    from app.models.account import Account
    import uuid

    account = db.get(Account, uuid.UUID(citizen.id))
    result = classifier.fallback_classify(
        "The electric switchboard is sparking and there is a burning smell",
        classifier._load_categories(db),
    )
    assert result.category_slug == "specialized_services"
    assert "electrical_hazard" in result.risk_indicators
    assert result.professional_assistance_recommended is True
    assert "electrical_safety" in result.required_skills
    detail = classifier.classify_text(db, account.id, "The electric switchboard is sparking badly")
    assert detail.required_skills == ["electrical_safety"]

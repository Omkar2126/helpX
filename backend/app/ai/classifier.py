"""AI request classifier: LLM (optional) → strict validation → safety sanitisation → fallback.

Guarantees:
- Never raises because of AI/provider failure; falls back to deterministic rules.
- AI can never lower the category's priority tier or downgrade an emergency.
- Only active taxonomy slugs/subcategories and catalog skills are accepted.
- Output is persisted in ai_classifications for auditability.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.fallback import URGENCY_ORDER, detect_risk_indicators, fallback_classify
from app.ai.provider import AIProviderError, get_ai_provider
from app.ai.schemas import AIClassificationOutput
from app.core.config import get_settings
from app.models.enums import PRIORITY_ORDER, PriorityTier, RiskLevel, Urgency
from app.models.requests import AIClassification
from app.models.taxonomy import HelpCategory
from app.services.requirements import get_requirements

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the HelpX request classification assistant for a community assistance platform.
You classify a citizen's request for help into an approved taxonomy. You are an assistant only:
you never authorize regulated work, never dispatch responders and never claim help is arranged.

Return ONLY a JSON object with exactly these keys:
{
  "category_slug": string,            // MUST be one of the approved slugs below
  "subcategory": string|null,         // MUST be one of that category's subcategories, or null
  "priority_tier": "low"|"medium"|"high",
  "urgency": "low"|"normal"|"high"|"critical",
  "required_skills": [string],        // skill codes from the catalogue, may be empty
  "risk_indicators": [string],        // e.g. "possible_medical_emergency", "electrical_hazard", "personal_safety_risk", "gas_leak", "minor_present", "medication_request"
  "professional_assistance_recommended": boolean,
  "clarification_required": boolean,
  "clarification_question": string|null,
  "explanation": string,              // one or two short sentences for the citizen
  "confidence": number                // 0.0 to 1.0
}

Rules:
- priority_tier: low = travel, handling, basic needs; medium = skill-based requests; high = medical emergencies.
- If there is ANY hint of a medical emergency (breathing trouble, chest pain, severe bleeding, unconsciousness,
  stroke, seizure, overdose, choking, self-harm), set category_slug="medical_emergency", priority_tier="high",
  urgency at least "high", professional_assistance_recommended=true, and mention calling 112.
- Choose "other" only when nothing fits; then clarification_required must be true.
- Do not invent slugs, subcategories or skills. Use only values from the catalogue text.
- Never output markdown or any text outside the JSON object."""


def build_catalogue_text(categories: list[HelpCategory], skill_codes: list[str]) -> str:
    lines: list[str] = ["APPROVED CATEGORIES:"]
    for category in categories:
        subs = ", ".join(category.subcategories or ["(none)"])
        skills = ", ".join(category.required_skills or []) or "none"
        quals = ", ".join(category.requires_qualifications or []) or "none"
        lines.append(
            f"- {category.slug}: {category.name} | priority={category.priority_tier.value} | "
            f"risk={category.risk_level.value} | emergency={str(category.is_emergency).lower()} | "
            f"subcategories=[{subs}] | required_skills=[{skills}] | qualifications=[{quals}]"
        )
    lines.append("")
    lines.append("SKILL CODES: " + ", ".join(skill_codes))
    lines.append("QUALIFICATION TYPES: first_aid, cpr, emergency_response, medical_professional, electrical_safety, childcare")
    return "\n".join(lines)


def _load_categories(db: Session) -> dict[str, HelpCategory]:
    rows = db.scalars(
        select(HelpCategory).where(HelpCategory.is_active.is_(True)).order_by(HelpCategory.sort_order)
    ).all()
    return {category.slug: category for category in rows}


def _max_priority(a: PriorityTier, b: PriorityTier) -> PriorityTier:
    return a if PRIORITY_ORDER[a] >= PRIORITY_ORDER[b] else b


def _max_urgency(a: Urgency, b: Urgency) -> Urgency:
    return a if URGENCY_ORDER[a] >= URGENCY_ORDER[b] else b


def sanitise_output(
    raw: AIClassificationOutput,
    rule_based: AIClassificationOutput,
    categories: dict[str, HelpCategory],
    input_text: str,
) -> AIClassificationOutput:
    """Validate LLM output against taxonomy + safety policy. Raises ValueError if unusable."""
    category = categories.get(raw.category_slug)
    if category is None:
        raise ValueError(f"unknown category slug '{raw.category_slug}'")

    rule_risks = list(rule_based.risk_indicators or [])
    # Recompute deterministic risk indicators and merge with model-provided ones.
    risks = list(dict.fromkeys([*raw.risk_indicators, *rule_risks, *detect_risk_indicators(input_text)]))[:8]

    override_notes: list[str] = []
    subcategory = raw.subcategory if raw.subcategory in (category.subcategories or []) else None
    priority = _max_priority(category.priority_tier, raw.priority_tier)
    urgency = raw.urgency

    if "possible_medical_emergency" in risks:
        emergency_category = categories.get("medical_emergency")
        if emergency_category is not None and category.slug != "medical_emergency":
            category = emergency_category
            subcategory = "other_medical" if "other_medical" in (emergency_category.subcategories or []) else None
            override_notes.append("Emergency keywords detected; reclassified as a medical emergency.")
        priority = PriorityTier.HIGH
        urgency = _max_urgency(urgency, Urgency.HIGH)

    if category.is_emergency:
        priority = PriorityTier.HIGH
        urgency = _max_urgency(urgency, Urgency.HIGH)
        if "possible_medical_emergency" not in risks:
            risks.append("possible_medical_emergency")
            risks = risks[:8]

    if category.slug == "specialized_services" and subcategory is None:
        # Keep unregulated/skill guidance; qualification will be enforced by matching.
        pass

    requirements = get_requirements(category, subcategory)
    professional = bool(
        raw.professional_assistance_recommended
        or category.is_emergency
        or category.risk_level == RiskLevel.HIGH
        or bool({"possible_medical_emergency", "electrical_hazard", "gas_leak"} & set(risks))
    )

    clarification_required = bool(raw.clarification_required or category.slug == "other")
    question = raw.clarification_question
    if clarification_required and not question:
        question = "Could you share a little more detail about what help you need, and where?"
    if not clarification_required:
        question = None

    confidence = max(0.0, min(1.0, float(raw.confidence)))
    if category.slug == "other":
        confidence = min(confidence, 0.3)
    if override_notes:
        confidence = min(confidence, 0.75)

    explanation = (raw.explanation or "").strip()
    if override_notes:
        explanation = (explanation + " " + " ".join(override_notes)).strip()
    if not explanation:
        explanation = f"Classified as {category.name}."
    explanation = explanation[:800]

    return AIClassificationOutput(
        category_slug=category.slug,
        subcategory=subcategory,
        priority_tier=priority,
        urgency=urgency,
        required_skills=list(requirements.required_skills),
        risk_indicators=risks,
        professional_assistance_recommended=professional,
        clarification_required=clarification_required,
        clarification_question=question,
        explanation=explanation,
        confidence=round(confidence, 3),
    )


def classify_text(db: Session, account_id: uuid.UUID, text: str) -> AIClassification:
    """Classify free-text and persist an AIClassification row (request_id is linked later)."""
    settings = get_settings()
    cleaned = " ".join(text.strip().split())
    categories = _load_categories(db)
    rule_result = fallback_classify(cleaned, categories)
    final = rule_result
    provider_name = "rules-fallback"
    model_name = "keyword-rules-v1"
    fallback_used = True
    raw_output: dict[str, Any] | None = None

    provider = get_ai_provider()
    if provider is not None and categories:
        catalogue = build_catalogue_text(list(categories.values()), [s.code for s in _all_skills(db)])
        user_prompt = f"{catalogue}\n\nCITIZEN REQUEST:\n\"\"\"{cleaned[:4000]}\"\"\"\n\nReturn the JSON object now."
        try:
            raw_json = provider.complete_json(SYSTEM_PROMPT, user_prompt)
            raw_output = raw_json
            parsed = AIClassificationOutput.model_validate(raw_json)
            final = sanitise_output(parsed, rule_result, categories, cleaned)
            provider_name = "openai_compatible"
            model_name = settings.AI_MODEL
            fallback_used = False
        except (AIProviderError, ValidationError, ValueError, TypeError) as exc:
            logger.warning("AI classification fell back to rules: %s", exc)
            final = rule_result
            fallback_used = True

    category = categories.get(final.category_slug)

    record = AIClassification(
        account_id=account_id,
        input_text=text[:4000],
        provider=provider_name,
        model=model_name,
        category_id=category.id if category else None,
        suggested_category_slug=final.category_slug,
        subcategory=final.subcategory,
        priority_tier=final.priority_tier,
        urgency=final.urgency,
        required_skills=list(final.required_skills),
        risk_indicators=list(final.risk_indicators),
        professional_assistance_recommended=final.professional_assistance_recommended,
        clarification_required=final.clarification_required,
        clarification_question=final.clarification_question,
        explanation=final.explanation,
        confidence=final.confidence,
        fallback_used=fallback_used,
        raw_output=raw_output if isinstance(raw_output, dict) else None,
    )
    db.add(record)
    db.flush()
    return record


def _all_skills(db: Session) -> list:
    from app.models.volunteer import Skill

    return list(db.scalars(select(Skill).where(Skill.is_active.is_(True))).all())

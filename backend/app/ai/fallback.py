"""Deterministic keyword classifier.

Used whenever the LLM is disabled, unavailable, times out or returns invalid output.
It is intentionally conservative: any hint of a medical emergency is escalated to
the medical_emergency category with professional-assistance guidance.
"""

from __future__ import annotations

from app.ai.schemas import AIClassificationOutput
from app.models.enums import PriorityTier, Urgency
from app.models.taxonomy import HelpCategory
from app.services.requirements import get_requirements

# category slug -> keywords (substring match on lowercase text)
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "medical_emergency": (
        "chest pain", "heart attack", "can't breathe", "cannot breathe", "not breathing",
        "breathing difficulty", "shortness of breath", "unconscious", "passed out",
        "severe bleeding", "bleeding heavily", "blood loss", "stroke", "seizure",
        "overdose", "poisoning", "choking", "broken bone", "fracture", "head injury",
        "suicide", "suicidal", "self harm", "collapsed", "unresponsive",
    ),
    "specialized_services": (
        "electric", "wiring", "switchboard", "short circuit", "electrical", "childcare",
        "babysit", "nanny", "daycare", "registered nurse", "physiotherapy", "dressing change",
        "legal", "notary",
    ),
    "safe_accompaniment": (
        "accompany", "escort", "walk with me", "walk me", "night walk", "unsafe to go alone",
        "followed", "being followed", "stalker", "dark", "afraid to go", "scared to go",
        "alone at night", "travel with me",
    ),
    "educational_support": (
        "tutor", "tutoring", "homework", "exam", "study", "studying", "maths", "mathematics",
        "science", "physics", "chemistry", "english", "tuition", "career guidance", "school project",
    ),
    "digital_literacy": (
        "smartphone", "mobile phone", "phone settings", "internet", "wifi", "online form",
        "computer", "laptop", "email", "app", "upi", "digital payment", "scam", "phishing",
        "otp", "cyber", "printer", "scan document", "video call",
    ),
    "grocery_household": (
        "grocery", "groceries", "vegetables", "milk", "ration", "supermarket", "market",
        "shopping", "bill payment", "pay the bill", "electricity bill", "water bill",
        "pick up medicine", "pickup", "errand", "errands",
    ),
    "elderly_assistance": (
        "elderly", "old age", "senior citizen", "grandma", "grandmother", "grandfather",
        "grandpa", "my parents", "wheelchair", "medication reminder", "medicine reminder",
    ),
    "accessibility_assistance": (
        "wheelchair", "blind", "visually impaired", "low vision", "deaf", "hard of hearing",
        "sign language", "disability", "disabled", "cerebral palsy", "crutches", "prosthetic",
    ),
    "navigation_travel": (
        "directions", "can't find", "cannot find", "route", "address", "how to reach",
        "bus stop", "metro station", "railway station", "travel guidance", "guide me", "commute",
    ),
    "daily_assistance": (
        "clean", "cleaning", "cook", "cooking", "meal", "food", "laundry", "pet", "dog walk",
        "household", "chores", "tidy", "dishes",
    ),
    "other": (),
}

# subcategory keyword hints: (category slug, subcategory) -> keywords
SUBCATEGORY_KEYWORDS: dict[tuple[str, str], tuple[str, ...]] = {
    ("specialized_services", "electrical_repair"): ("electric", "wiring", "switchboard", "short circuit", "electrical"),
    ("specialized_services", "childcare"): ("childcare", "babysit", "nanny", "daycare"),
    ("specialized_services", "medical_care"): ("nurse", "physiotherapy", "dressing change", "medical care"),
    ("safe_accompaniment", "night_walk"): ("night", "walk", "alone", "followed"),
    ("medical_emergency", "chest_pain"): ("chest pain", "heart attack"),
    ("medical_emergency", "breathing_difficulty"): ("breathe", "breathing", "choking"),
    ("medical_emergency", "injury"): ("bleeding", "broken bone", "fracture", "head injury", "fall", "burn"),
    ("medical_emergency", "fall"): ("fall", "fell", "collapsed"),
    ("grocery_household", "bill_payment"): ("bill", "payment"),
    ("grocery_household", "grocery_pickup"): ("grocery", "groceries", "vegetables", "milk", "ration", "supermarket", "market", "medicine", "pickup"),
    ("digital_literacy", "scam_awareness"): ("scam", "phishing", "otp", "fraud"),
    ("digital_literacy", "online_forms"): ("online form", "form", "application", "portal"),
    ("digital_literacy", "smartphone_basics"): ("smartphone", "phone", "wifi", "internet", "app", "video call", "computer", "laptop", "email"),
    ("educational_support", "tutoring"): ("tutor", "tuition", "homework", "maths", "mathematics", "science", "physics", "chemistry", "english"),
    ("educational_support", "exam_preparation"): ("exam",),
    ("accessibility_assistance", "visual_assistance"): ("blind", "visually impaired", "low vision", "read"),
    ("accessibility_assistance", "mobility_assistance"): ("wheelchair", "crutches", "mobility", "cerebral palsy"),
    ("navigation_travel", "local_guide"): ("directions", "address", "how to reach", "guide"),
    ("elderly_assistance", "companionship"): ("lonely", "companionship", "talk", "visit"),
    ("elderly_assistance", "medication_reminder"): ("medicine reminder", "medication reminder", "medicine"),
    ("elderly_assistance", "mobility_support"): ("wheelchair", "walk", "mobility"),
}

RISK_KEYWORDS: dict[str, tuple[str, ...]] = {
    "possible_medical_emergency": (
        "chest pain", "heart attack", "can't breathe", "cannot breathe", "not breathing",
        "unconscious", "passed out", "severe bleeding", "bleeding heavily", "stroke",
        "seizure", "overdose", "poisoning", "choking", "broken bone", "head injury",
        "suicide", "suicidal", "self harm", "unresponsive", "collapsed",
    ),
    "electrical_hazard": ("electric shock", "live wire", "sparking", "short circuit", "switchboard", "electric", "wiring"),
    "gas_leak": ("gas leak", "gas smell", "smell of gas", "lpg leak"),
    "personal_safety_risk": ("followed", "stalking", "stalker", "threatened", "unsafe", "scared", "afraid", "harass"),
    "minor_present": ("child", "children", "kid", "kids", "baby", "infant", "toddler", "minor"),
    "medication_request": ("medicine", "medication", "tablet", "prescription", "dose", "injection"),
}

CRITICAL_KEYWORDS: tuple[str, ...] = (
    "unconscious", "not breathing", "can't breathe", "cannot breathe", "severe bleeding",
    "bleeding heavily", "chest pain", "stroke", "seizure", "overdose", "choking",
    "unresponsive", "suicide", "suicidal",
)

URGENCY_ORDER: dict[Urgency, int] = {
    Urgency.LOW: 0, Urgency.NORMAL: 1, Urgency.HIGH: 2, Urgency.CRITICAL: 3,
}


def _hits(text: str, keywords: tuple[str, ...]) -> int:
    return sum(1 for keyword in keywords if keyword in text)


def detect_risk_indicators(text: str) -> list[str]:
    lowered = text.lower()
    return [name for name, keywords in RISK_KEYWORDS.items() if _hits(lowered, keywords) > 0]


def pick_subcategory(text: str, category: HelpCategory) -> str | None:
    lowered = text.lower()
    best: tuple[int, str] | None = None
    for subcategory in category.subcategories or []:
        keywords = SUBCATEGORY_KEYWORDS.get((category.slug, subcategory), ())
        score = _hits(lowered, keywords)
        if score > 0 and (best is None or score > best[0]):
            best = (score, subcategory)
    if best is not None:
        return best[1]
    if category.slug == "medical_emergency" and "other_medical" in (category.subcategories or []):
        return "other_medical"
    return None


def fallback_classify(text: str, categories: dict[str, HelpCategory]) -> AIClassificationOutput:
    lowered = text.lower().strip()
    risks = detect_risk_indicators(lowered)

    scores: dict[str, int] = {}
    for slug, keywords in CATEGORY_KEYWORDS.items():
        if slug not in categories or not keywords:
            continue
        score = _hits(lowered, keywords)
        if score > 0:
            scores[slug] = score

    chosen_slug = "other" if "other" in categories else next(iter(categories), "other")
    best_score = 0
    for slug, score in scores.items():
        # medical_emergency wins ties: never under-classify a possible emergency.
        if score > best_score or (score == best_score and slug == "medical_emergency"):
            best_score = score
            chosen_slug = slug

    if "possible_medical_emergency" in risks and "medical_emergency" in categories:
        chosen_slug = "medical_emergency"
        best_score = max(best_score, 1)

    category = categories.get(chosen_slug)
    if category is None:
        # Taxonomy not seeded — still return a valid, safe low-confidence answer.
        return AIClassificationOutput(
            category_slug="other",
            subcategory=None,
            priority_tier=PriorityTier.HIGH if "possible_medical_emergency" in risks else PriorityTier.LOW,
            urgency=Urgency.HIGH if "possible_medical_emergency" in risks else Urgency.NORMAL,
            required_skills=[],
            risk_indicators=risks,
            professional_assistance_recommended="possible_medical_emergency" in risks,
            clarification_required=True,
            clarification_question="Could you describe the help you need?",
            explanation="Fallback classification used because the category catalogue is unavailable.",
            confidence=0.1,
        )

    subcategory = pick_subcategory(lowered, category)
    requirements = get_requirements(category, subcategory)
    priority = category.priority_tier
    if "possible_medical_emergency" in risks:
        priority = PriorityTier.HIGH

    if any(keyword in lowered for keyword in CRITICAL_KEYWORDS):
        urgency = Urgency.CRITICAL
    elif category.is_emergency or priority == PriorityTier.HIGH:
        urgency = Urgency.HIGH
    elif category.priority_tier == PriorityTier.MEDIUM:
        urgency = Urgency.NORMAL
    else:
        urgency = Urgency.NORMAL

    professional = bool(
        category.is_emergency
        or category.risk_level.value == "high"
        or {"possible_medical_emergency", "electrical_hazard", "gas_leak"} & set(risks)
    )
    confidence = 0.55 if "possible_medical_emergency" in risks else (0.35 if best_score > 0 else 0.15)
    if category.slug == "other":
        confidence = min(confidence, 0.2)
    clarification = category.slug == "other" or len(lowered) < 20

    explanation = (
        f"Keyword rules matched {category.name.lower()} ({best_score} signal(s))."
        if best_score > 0
        else "The description did not clearly match a category; manual confirmation is recommended."
    )
    if "possible_medical_emergency" in risks:
        explanation = "Emergency-related wording detected. This may be a medical emergency — call 112 immediately."

    return AIClassificationOutput(
        category_slug=category.slug,
        subcategory=subcategory,
        priority_tier=priority,
        urgency=urgency,
        required_skills=list(requirements.required_skills),
        risk_indicators=risks,
        professional_assistance_recommended=professional,
        clarification_required=clarification,
        clarification_question=(
            "Could you share a little more detail about what kind of help is needed, and where?"
            if clarification else None
        ),
        explanation=explanation,
        confidence=confidence,
    )

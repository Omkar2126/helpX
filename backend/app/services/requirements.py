"""Eligibility requirements derived from a category + subcategory (single source of truth)."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.taxonomy import HelpCategory

# Subcategory-specific requirements for regulated/specialised work.
SUBCATEGORY_REQUIREMENTS: dict[tuple[str, str], dict[str, tuple[str, ...]]] = {
    ("specialized_services", "electrical_repair"): {"qualifications": ("electrical_safety",), "skills": ("electrical_safety",)},
    ("specialized_services", "childcare"): {"qualifications": ("childcare",), "skills": ("childcare",)},
    ("specialized_services", "medical_care"): {"qualifications": ("medical_professional",), "skills": ("medical_care",)},
}
SPECIALIZED_ANY_QUALIFICATIONS: tuple[str, ...] = ("electrical_safety", "childcare", "medical_professional")
EMERGENCY_ANY_QUALIFICATIONS: tuple[str, ...] = (
    "medical_professional",
    "first_aid",
    "emergency_response",
    "cpr",
)


@dataclass(frozen=True)
class EligibilityRequirements:
    required_skills: tuple[str, ...] = ()
    # ALL of these qualification types must be verified & unexpired.
    required_qualifications: tuple[str, ...] = ()
    # AT LEAST ONE of these must be verified & unexpired (empty = no any-of constraint).
    any_qualifications: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, list[str]]:
        return {
            "required_skills": list(self.required_skills),
            "required_qualifications": list(self.required_qualifications),
            "any_qualifications": list(self.any_qualifications),
        }


def get_requirements(category: HelpCategory | None, subcategory: str | None) -> EligibilityRequirements:
    if category is None:
        return EligibilityRequirements()

    skills: list[str] = list(category.required_skills or [])
    quals_all: list[str] = list(category.requires_qualifications or [])
    any_quals: tuple[str, ...] = ()

    sub_rules = SUBCATEGORY_REQUIREMENTS.get((category.slug, subcategory or ""))
    if sub_rules:
        quals_all.extend(sub_rules.get("qualifications", ()))
        skills.extend(sub_rules.get("skills", ()))

    if category.is_emergency:
        any_quals = EMERGENCY_ANY_QUALIFICATIONS
    elif category.slug == "specialized_services":
        if not quals_all:
            any_quals = SPECIALIZED_ANY_QUALIFICATIONS

    # De-duplicate, preserve order.
    skills = list(dict.fromkeys(skills))
    quals_all = list(dict.fromkeys(quals_all))
    return EligibilityRequirements(
        required_skills=tuple(skills),
        required_qualifications=tuple(quals_all),
        any_qualifications=any_quals,
    )


def subcategory_is_valid(category: HelpCategory | None, subcategory: str | None) -> bool:
    if category is None or not subcategory:
        return False
    return subcategory in (category.subcategories or [])

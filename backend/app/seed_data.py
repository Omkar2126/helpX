"""Seed data: categories (3-tier priority), skills, qualification types, badges, rewards."""

from __future__ import annotations

from typing import Any

# ── Qualification catalog ─────────────────────────────────────
QUALIFICATION_TYPES: dict[str, str] = {
    "first_aid": "First Aid Certification",
    "cpr": "CPR Certification",
    "emergency_response": "Emergency Response Training",
    "medical_professional": "Registered Medical Professional",
    "electrical_safety": "Electrical Safety Certification",
    "childcare": "Childcare Certification",
}

# Qualifications that make a volunteer "experienced" enough for SOS alerts.
SOS_QUALIFICATION_TYPES: tuple[str, ...] = (
    "first_aid",
    "cpr",
    "emergency_response",
    "medical_professional",
)

# ── Skills catalog ────────────────────────────────────────────
SKILLS: list[dict[str, Any]] = [
    {"code": "grocery_shopping", "name": "Grocery & errand shopping", "description": "Picking up groceries, essentials and medicines.", "requires_qualification": False, "qualification_type": None},
    {"code": "household_chores", "name": "Basic household tasks", "description": "Light household chores and meal preparation.", "requires_qualification": False, "qualification_type": None},
    {"code": "digital_literacy", "name": "Digital literacy", "description": "Helping with smartphones, online forms and scam awareness.", "requires_qualification": False, "qualification_type": None},
    {"code": "tutoring", "name": "Educational tutoring", "description": "Tutoring and exam preparation support.", "requires_qualification": False, "qualification_type": None},
    {"code": "navigation_support", "name": "Navigation & travel guidance", "description": "Guiding someone to a destination or through transit.", "requires_qualification": False, "qualification_type": None},
    {"code": "elderly_support", "name": "Elderly assistance", "description": "Companionship and everyday support for senior citizens.", "requires_qualification": False, "qualification_type": None},
    {"code": "accessibility_support", "name": "Accessibility assistance", "description": "Support for people with disabilities.", "requires_qualification": False, "qualification_type": None},
    {"code": "companionship", "name": "Companionship & safe accompaniment", "description": "Accompanying citizens in public or scheduled settings (adults only).", "requires_qualification": False, "qualification_type": None},
    {"code": "language_support", "name": "Language assistance", "description": "Translation and language support.", "requires_qualification": False, "qualification_type": None},
    {"code": "first_aid", "name": "First aid", "description": "Certified first-aid response.", "requires_qualification": True, "qualification_type": "first_aid"},
    {"code": "cpr", "name": "CPR", "description": "Certified cardiopulmonary resuscitation.", "requires_qualification": True, "qualification_type": "cpr"},
    {"code": "medical_care", "name": "Medical care", "description": "Professional medical assistance by registered practitioners.", "requires_qualification": True, "qualification_type": "medical_professional"},
    {"code": "electrical_safety", "name": "Electrical safety work", "description": "Electrical repairs by certified professionals.", "requires_qualification": True, "qualification_type": "electrical_safety"},
    {"code": "childcare", "name": "Childcare", "description": "Childcare by certified practitioners.", "requires_qualification": True, "qualification_type": "childcare"},
]

# ── Categories ────────────────────────────────────────────────
# priority_tier:  low    = travel / handling / basic needs
#                 medium = skill-based requests
#                 high   = medical emergencies
CATEGORIES: list[dict[str, Any]] = [
    {
        "slug": "daily_assistance", "name": "Daily assistance", "icon": "home",
        "description": "Everyday help with household chores, meal preparation and small tasks.",
        "priority_tier": "low", "risk_level": "low", "is_emergency": False,
        "subcategories": ["household_chores", "meal_preparation", "pet_care"],
        "required_skills": ["household_chores"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": True, "points_difficulty": 1, "sort_order": 1,
    },
    {
        "slug": "elderly_assistance", "name": "Elderly assistance", "icon": "heart",
        "description": "Friendly support for senior citizens: companionship, mobility and reminders.",
        "priority_tier": "low", "risk_level": "low", "is_emergency": False,
        "subcategories": ["companionship", "medication_reminder", "mobility_support"],
        "required_skills": ["elderly_support"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": True, "points_difficulty": 1, "sort_order": 2,
    },
    {
        "slug": "educational_support", "name": "Educational support", "icon": "book",
        "description": "Tutoring, exam preparation and career guidance for students.",
        "priority_tier": "medium", "risk_level": "low", "is_emergency": False,
        "subcategories": ["tutoring", "exam_preparation", "career_guidance"],
        "required_skills": ["tutoring"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": False, "points_difficulty": 2, "sort_order": 3,
    },
    {
        "slug": "digital_literacy", "name": "Digital literacy", "icon": "smartphone",
        "description": "Help using smartphones, online forms and staying safe from scams.",
        "priority_tier": "medium", "risk_level": "low", "is_emergency": False,
        "subcategories": ["smartphone_basics", "online_forms", "scam_awareness"],
        "required_skills": ["digital_literacy"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": False, "points_difficulty": 2, "sort_order": 4,
    },
    {
        "slug": "grocery_household", "name": "Grocery & household errands", "icon": "shopping-bag",
        "description": "Groceries, bill payments and essential errands.",
        "priority_tier": "low", "risk_level": "low", "is_emergency": False,
        "subcategories": ["grocery_pickup", "bill_payment", "utility_help"],
        "required_skills": ["grocery_shopping"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": True, "points_difficulty": 1, "sort_order": 5,
    },
    {
        "slug": "accessibility_assistance", "name": "Accessibility assistance", "icon": "accessibility",
        "description": "Support for people with visual, hearing or mobility disabilities.",
        "priority_tier": "low", "risk_level": "low", "is_emergency": False,
        "subcategories": ["reading_assistance", "mobility_assistance", "visual_assistance"],
        "required_skills": ["accessibility_support"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": True, "points_difficulty": 1, "sort_order": 6,
    },
    {
        "slug": "navigation_travel", "name": "Navigation & travel guidance", "icon": "map",
        "description": "Directions and guidance for commuting or reaching a destination.",
        "priority_tier": "low", "risk_level": "low", "is_emergency": False,
        "subcategories": ["local_guide", "commute_support"],
        "required_skills": ["navigation_support"], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": True, "points_difficulty": 1, "sort_order": 7,
    },
    {
        "slug": "safe_accompaniment", "name": "Safe accompaniment", "icon": "shield",
        "description": "Accompanying citizens during walks, commutes or appointments. Adults only.",
        "priority_tier": "medium", "risk_level": "medium", "is_emergency": False,
        "subcategories": ["night_walk", "transport_accompaniment", "appointment_accompaniment"],
        "required_skills": ["companionship"], "requires_qualifications": [],
        "min_volunteer_age": 18, "allow_minor": False, "points_difficulty": 2, "sort_order": 8,
    },
    {
        "slug": "specialized_services", "name": "Specialized services", "icon": "tool",
        "description": "Regulated tasks that require verified qualifications (electrical, childcare, medical care).",
        "priority_tier": "medium", "risk_level": "high", "is_emergency": False,
        "subcategories": ["electrical_repair", "childcare", "medical_care"],
        "required_skills": [], "requires_qualifications": [],
        "min_volunteer_age": 18, "allow_minor": False, "points_difficulty": 3, "sort_order": 9,
    },
    {
        "slug": "medical_emergency", "name": "Medical emergency", "icon": "alert-triangle",
        "description": "Urgent medical situations. Always call 112 first; only qualified responders are matched.",
        "priority_tier": "high", "risk_level": "high", "is_emergency": True,
        "subcategories": ["injury", "breathing_difficulty", "chest_pain", "fall", "other_medical"],
        "required_skills": [], "requires_qualifications": [],
        "min_volunteer_age": 18, "allow_minor": False, "points_difficulty": 3, "sort_order": 10,
    },
    {
        "slug": "other", "name": "Other", "icon": "help-circle",
        "description": "Something that does not fit another category — our team will classify it.",
        "priority_tier": "low", "risk_level": "low", "is_emergency": False,
        "subcategories": ["other"],
        "required_skills": [], "requires_qualifications": [],
        "min_volunteer_age": 16, "allow_minor": True, "points_difficulty": 1, "sort_order": 11,
    },
]

# ── Achievement badges (thresholds on citizen-confirmed completions) ──
BADGES: list[dict[str, Any]] = [
    {"code": "first_help", "name": "First Helping Hand", "description": "Completed your first verified assistance task.", "icon": "hand-heart", "criteria": {"completed_tasks": 1}},
    {"code": "reliable_five", "name": "Reliable Five", "description": "Completed 5 verified assistance tasks.", "icon": "star", "criteria": {"completed_tasks": 5}},
    {"code": "community_builder", "name": "Community Builder", "description": "Completed 10 verified assistance tasks.", "icon": "users", "criteria": {"completed_tasks": 10}},
    {"code": "neighbourhood_hero", "name": "Neighbourhood Hero", "description": "Completed 25 verified assistance tasks.", "icon": "award", "criteria": {"completed_tasks": 25}},
    {"code": "city_champion", "name": "City Champion", "description": "Completed 50 verified assistance tasks.", "icon": "trophy", "criteria": {"completed_tasks": 50}},
]

# ── Redeemable certificates (points → certificates) ───────────
REWARD_ITEMS: list[dict[str, Any]] = [
    {"code": "community_helper_certificate", "title": "Community Helper Certificate", "description": "Recognises 50+ points of verified community assistance.", "points_cost": 50, "requires_min_tasks": 1, "sort_order": 1},
    {"code": "trusted_volunteer_certificate", "title": "Trusted Volunteer Certificate", "description": "Recognises 150+ points and at least 5 completed tasks.", "points_cost": 150, "requires_min_tasks": 5, "sort_order": 2},
    {"code": "district_champion_certificate", "title": "District Champion Certificate", "description": "Recognises 300+ points and at least 15 completed tasks.", "points_cost": 300, "requires_min_tasks": 15, "sort_order": 3},
]

# ── Fictional pilot institutions (replace with real partners before launch) ──
INSTITUTIONS: list[dict[str, Any]] = [
    {"name": "HelpX Verification Centre — Central", "institution_type": "verification_center", "city": "New Delhi", "state": "Delhi"},
    {"name": "Helpx Pilot College of Technology", "institution_type": "college", "city": "New Delhi", "state": "Delhi"},
    {"name": "Helpx Pilot Women's College", "institution_type": "college", "city": "New Delhi", "state": "Delhi"},
    {"name": "Helpx Pilot Community NGO", "institution_type": "ngo", "city": "New Delhi", "state": "Delhi"},
]

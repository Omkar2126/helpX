"""Idempotent seeding of reference catalog data (institutions, categories, skills, badges, rewards)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import Institution
from app.models.rewards import AchievementBadge, RewardItem
from app.models.taxonomy import HelpCategory
from app.models.volunteer import Skill
from app.seed_data import BADGES, CATEGORIES, INSTITUTIONS, REWARD_ITEMS, SKILLS


def _category_fields(item: dict) -> dict:
    return {
        "name": item["name"],
        "description": item["description"],
        "icon": item.get("icon"),
        "priority_tier": item["priority_tier"],
        "risk_level": item["risk_level"],
        "is_emergency": item["is_emergency"],
        "subcategories": list(item["subcategories"]),
        "required_skills": list(item["required_skills"]),
        "requires_qualifications": list(item["requires_qualifications"]),
        "min_volunteer_age": item["min_volunteer_age"],
        "allow_minor": item["allow_minor"],
        "points_difficulty": item["points_difficulty"],
        "sort_order": item["sort_order"],
    }


def seed_reference_data(db: Session) -> dict[str, int]:
    """Insert missing catalog rows and refresh mutable catalog fields. Returns counts."""
    counts: dict[str, int] = {}
    created = 0
    existing = {row.name for row in db.scalars(select(Institution)).all()}
    for item in INSTITUTIONS:
        if item["name"] in existing:
            continue
        db.add(
            Institution(
                name=item["name"],
                institution_type=item["institution_type"],
                city=item["city"],
                state=item["state"],
                is_active=True,
            )
        )
        created += 1
    counts["institutions_created"] = created

    created = updated = 0
    by_slug = {row.slug: row for row in db.scalars(select(HelpCategory)).all()}
    for item in CATEGORIES:
        fields = _category_fields(item)
        row = by_slug.get(item["slug"])
        if row is None:
            db.add(HelpCategory(slug=item["slug"], is_active=True, **fields))
            created += 1
        else:
            for key, value in fields.items():
                setattr(row, key, value)
            updated += 1
    counts["categories_created"] = created
    counts["categories_updated"] = updated

    created = updated = 0
    by_code = {row.code: row for row in db.scalars(select(Skill)).all()}
    for item in SKILLS:
        row = by_code.get(item["code"])
        if row is None:
            db.add(
                Skill(
                    code=item["code"],
                    name=item["name"],
                    description=item.get("description"),
                    requires_qualification=item["requires_qualification"],
                    qualification_type=item.get("qualification_type"),
                    is_active=True,
                )
            )
            created += 1
        else:
            row.name = item["name"]
            row.description = item.get("description")
            row.requires_qualification = item["requires_qualification"]
            row.qualification_type = item.get("qualification_type")
            updated += 1
    counts["skills_created"] = created
    counts["skills_updated"] = updated

    created = 0
    existing = {row.code for row in db.scalars(select(AchievementBadge)).all()}
    for item in BADGES:
        if item["code"] in existing:
            continue
        db.add(
            AchievementBadge(
                code=item["code"],
                name=item["name"],
                description=item["description"],
                icon=item.get("icon"),
                criteria=dict(item["criteria"]),
                is_active=True,
            )
        )
        created += 1
    counts["badges_created"] = created

    created = updated = 0
    existing = {row.code: row for row in db.scalars(select(RewardItem)).all()}
    for item in REWARD_ITEMS:
        row = existing.get(item["code"])
        if row is None:
            db.add(
                RewardItem(
                    code=item["code"],
                    title=item["title"],
                    description=item["description"],
                    points_cost=item["points_cost"],
                    requires_min_tasks=item["requires_min_tasks"],
                    sort_order=item["sort_order"],
                    is_active=True,
                )
            )
            created += 1
        else:
            row.title = item["title"]
            row.description = item["description"]
            row.points_cost = item["points_cost"]
            row.requires_min_tasks = item["requires_min_tasks"]
            row.sort_order = item["sort_order"]
            updated += 1
    counts["reward_items_created"] = created
    counts["reward_items_updated"] = updated

    db.flush()
    return counts

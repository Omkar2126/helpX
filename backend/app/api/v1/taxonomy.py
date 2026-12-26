"""Public taxonomy and pilot-institution catalog endpoints."""


from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import DbSession, rate_limit
from app.core.errors import NotFoundError
from app.models.account import Institution
from app.models.taxonomy import HelpCategory
from app.schemas.taxonomy import CategoryRead, SkillRead
from app.schemas.verification import InstitutionRead
from app.services.assignments import list_skill_catalog

router = APIRouter(tags=["taxonomy"])


@router.get(
    "/institutions",
    response_model=list[InstitutionRead],
    dependencies=[Depends(rate_limit(120, 60, "taxonomy.institutions"))],
)
def list_institutions(db: DbSession) -> list[Institution]:
    return list(
        db.scalars(
            select(Institution).where(Institution.is_active.is_(True)).order_by(Institution.name.asc())
        ).all()
    )


@router.get(
    "/categories",
    response_model=list[CategoryRead],
    dependencies=[Depends(rate_limit(120, 60, "taxonomy.categories"))],
)
def list_categories(db: DbSession) -> list[HelpCategory]:
    return list(
        db.scalars(
            select(HelpCategory)
            .where(HelpCategory.is_active.is_(True))
            .order_by(HelpCategory.sort_order.asc(), HelpCategory.name.asc())
        ).all()
    )


@router.get(
    "/categories/skills",
    response_model=list[SkillRead],
    dependencies=[Depends(rate_limit(120, 60, "taxonomy.skills"))],
)
def list_skills(db: DbSession):
    return list_skill_catalog(db)


@router.get(
    "/categories/{slug}",
    response_model=CategoryRead,
    dependencies=[Depends(rate_limit(120, 60, "taxonomy.category"))],
)
def get_category(slug: str, db: DbSession) -> HelpCategory:
    category = db.scalar(
        select(HelpCategory).where(HelpCategory.slug == slug.strip().lower(), HelpCategory.is_active.is_(True))
    )
    if category is None:
        raise NotFoundError("Category not found.", code="CATEGORY_NOT_FOUND")
    return category

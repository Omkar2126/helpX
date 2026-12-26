"""AI-assisted request classification (advisory only; never lowers an emergency)."""


from fastapi import APIRouter, Depends

from app.ai.classifier import classify_text
from app.api.deps import ActiveAccount, DbSession, rate_limit
from app.schemas.ai import ClassificationRead, ClassifyRequest

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post(
    "/classify",
    response_model=ClassificationRead,
    dependencies=[Depends(rate_limit(30, 60, "ai.classify"))],
    summary="Suggest a category, priority and requirements from free-text",
)
def classify(payload: ClassifyRequest, account: ActiveAccount, db: DbSession) -> ClassificationRead:
    row = classify_text(db, account.id, payload.text)
    return ClassificationRead.model_validate(row)

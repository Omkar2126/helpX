"""Reward catalog, redemption to verifiable certificates and public verification."""


from fastapi import APIRouter, Depends, status

from app.api.deps import ActiveAccount, DbSession, PaginationDep, RequireVolunteer, rate_limit
from app.schemas.common import Page
from app.schemas.rewards import (
    CertificateRead,
    CertificateVerifyRead,
    RedeemRequest,
    RewardItemRead,
)
from app.services import rewards as reward_service

router = APIRouter(tags=["rewards"])


@router.get("/volunteer/rewards", response_model=list[RewardItemRead])
def list_rewards(db: DbSession) -> list[RewardItemRead]:
    return [RewardItemRead.model_validate(item) for item in reward_service.list_reward_items(db)]


@router.post(
    "/volunteer/rewards/{code}/redeem",
    response_model=CertificateRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(20, 60, "rewards.redeem"))],
)
def redeem_reward(code: str, account: RequireVolunteer, db: DbSession) -> CertificateRead:
    certificate = reward_service.redeem_reward(db, account, code)
    db.flush()
    db.refresh(certificate)
    return CertificateRead.model_validate(certificate)


@router.get("/volunteer/certificates", response_model=Page[CertificateRead])
def list_certificates(account: RequireVolunteer, db: DbSession, pagination: PaginationDep) -> Page[CertificateRead]:
    items, total = reward_service.list_certificates(
        db, account, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[CertificateRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get(
    "/certificates/verify/{certificate_no}",
    response_model=CertificateVerifyRead,
    dependencies=[Depends(rate_limit(60, 60, "certificates.verify"))],
    summary="Public certificate verification (no authentication required)",
)
def verify_certificate(certificate_no: str, db: DbSession) -> CertificateVerifyRead:
    return reward_service.verify_certificate(db, certificate_no)

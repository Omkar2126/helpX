"""Rewards: view catalog, redeem points for verifiable certificates, public verification."""

from __future__ import annotations

import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.time import utcnow
from app.models.account import Account
from app.models.enums import AccountRole, AccountStatus, CertificateStatus, PointTxnType, VolunteerType
from app.models.rewards import PointTransaction, RewardItem, VolunteerCertificate
from app.models.volunteer import VolunteerProfile
from app.schemas.rewards import CertificateVerifyRead
from app.services.audit import record_audit
from app.services.notifications import create_notification
from app.services.points import display_name_for, get_balance


def list_reward_items(db: Session) -> list[RewardItem]:
    return list(
        db.scalars(
            select(RewardItem)
            .where(RewardItem.is_active.is_(True))
            .order_by(RewardItem.sort_order.asc(), RewardItem.points_cost.asc())
        ).all()
    )


def _generate_certificate_no(db: Session) -> str:
    year = utcnow().year
    for _ in range(12):
        candidate = f"HX-CERT-{year}-{secrets.token_hex(4).upper()}"
        exists = db.scalar(
            select(VolunteerCertificate.id).where(VolunteerCertificate.certificate_no == candidate)
        )
        if exists is None:
            return candidate
    return f"HX-CERT-{year}-{secrets.token_hex(8).upper()}"


def redeem_reward(db: Session, account: Account, reward_code: str) -> VolunteerCertificate:
    if account.role != AccountRole.VOLUNTEER:
        raise ForbiddenError("Only volunteer accounts can redeem rewards.", code="ROLE_FORBIDDEN")
    # Lock the volunteer profile so concurrent redemptions cannot overdraw the balance.
    profile = db.scalar(
        select(VolunteerProfile)
        .where(VolunteerProfile.account_id == account.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if profile is None:
        raise NotFoundError("Volunteer profile not found.", code="PROFILE_NOT_FOUND")
    code = reward_code.strip().lower()
    item = db.scalar(
        select(RewardItem).where(RewardItem.code == code, RewardItem.is_active.is_(True))
    )
    if item is None:
        raise NotFoundError("Reward item not found.", code="REWARD_NOT_FOUND")
    if profile.completed_tasks_count < int(item.requires_min_tasks or 0):
        raise ConflictError(
            f"This reward requires at least {item.requires_min_tasks} completed tasks "
            f"(you have {profile.completed_tasks_count}).",
            code="REWARD_TASK_REQUIREMENT",
        )
    balance = get_balance(db, account.id)
    if balance < item.points_cost:
        raise ConflictError(
            f"You need {item.points_cost} points to redeem this reward (you have {balance}).",
            code="INSUFFICIENT_POINTS",
            details={"required": item.points_cost, "balance": balance},
        )

    now = utcnow()
    txn = PointTransaction(
        volunteer_id=account.id,
        txn_type=PointTxnType.REDEMPTION,
        points=-int(item.points_cost),
        reason=f"Redeemed {item.title}"[:300],
        reference=f"redeem:{now.timestamp()}:{secrets.token_hex(5)}",
    )
    db.add(txn)
    db.flush()
    certificate = VolunteerCertificate(
        volunteer_id=account.id,
        reward_item_id=item.id,
        certificate_no=_generate_certificate_no(db),
        title=item.title,
        points_spent=int(item.points_cost),
        status=CertificateStatus.ISSUED,
        issued_at=now,
    )
    db.add(certificate)
    db.flush()

    create_notification(
        db,
        account.id,
        "certificate.issued",
        "Certificate issued",
        f"You redeemed \"{item.title}\" for {item.points_cost} points. "
        f"Certificate number: {certificate.certificate_no}.",
        data={
            "certificate_no": certificate.certificate_no,
            "certificate_id": str(certificate.id),
            "points_spent": item.points_cost,
        },
    )
    record_audit(
        db,
        "reward.redeemed",
        actor=account,
        entity_type="volunteer_certificate",
        entity_id=certificate.id,
        details={
            "reward_code": item.code,
            "points_spent": item.points_cost,
            "certificate_no": certificate.certificate_no,
        },
    )
    return certificate


def list_certificates(db: Session, account: Account, *, page: int = 1, page_size: int = 20):
    base = select(VolunteerCertificate).where(VolunteerCertificate.volunteer_id == account.id)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(VolunteerCertificate.issued_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()
    return list(items), total


def verify_certificate(db: Session, certificate_no: str) -> CertificateVerifyRead:
    cleaned = certificate_no.strip().upper()
    certificate = db.scalar(
        select(VolunteerCertificate).where(VolunteerCertificate.certificate_no == cleaned)
    )
    if certificate is None:
        return CertificateVerifyRead(
            certificate_no=cleaned,
            valid=False,
            message="No certificate with this number exists.",
        )
    if certificate.status != CertificateStatus.ISSUED:
        return CertificateVerifyRead(
            certificate_no=certificate.certificate_no,
            valid=False,
            title=certificate.title,
            issued_at=certificate.issued_at,
            status=certificate.status,
            message="This certificate has been revoked.",
        )
    volunteer = certificate.volunteer or db.get(Account, certificate.volunteer_id)
    profile = db.get(VolunteerProfile, certificate.volunteer_id)
    if volunteer is None or volunteer.status in (AccountStatus.DELETED, AccountStatus.SUSPENDED):
        return CertificateVerifyRead(
            certificate_no=certificate.certificate_no,
            valid=False,
            title=certificate.title,
            issued_at=certificate.issued_at,
            status=certificate.status,
            message="This certificate is not valid because the holder's account is not in good standing.",
        )
    if profile is not None and profile.volunteer_type == VolunteerType.STUDENT:
        # Minors should not have their names exposed through a public lookup.
        name = "Verified student volunteer"
    else:
        name = display_name_for(volunteer.full_name)
    return CertificateVerifyRead(
        certificate_no=certificate.certificate_no,
        valid=True,
        title=certificate.title,
        recipient_display_name=name,
        issued_at=certificate.issued_at,
        status=certificate.status,
        message="This certificate was issued by HelpX for verified community volunteering.",
    )

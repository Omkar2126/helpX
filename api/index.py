"""Vercel Python serverless entrypoint for the HelpX FastAPI backend."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_USING_TMP_SQLITE = False
if "DATABASE_URL" not in os.environ or not os.environ["DATABASE_URL"].strip():
    _USING_TMP_SQLITE = True
    os.environ["DATABASE_URL"] = "sqlite:////tmp/helpx.db"
    os.environ.setdefault("STORAGE_BACKEND", "local")
    os.environ.setdefault("LOCAL_STORAGE_DIR", "/tmp/helpx-storage")
    os.environ.setdefault("PUBLIC_BASE_URL", "")
    os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
    os.environ.setdefault("MALWARE_SCANNER", "none")
    os.environ.setdefault("PUSH_PROVIDER", "log")
    os.environ.setdefault("AI_PROVIDER", "disabled")

if os.environ.get("STORAGE_BACKEND", "local") == "local":
    storage_dir = os.environ.get("LOCAL_STORAGE_DIR", "/tmp/helpx-storage")
    Path(storage_dir).mkdir(parents=True, exist_ok=True)

from urllib.parse import parse_qsl, urlencode  # noqa: E402

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402, F401 - register all SQLAlchemy models
from app.core.security import hash_password  # noqa: E402
from app.core.time import utcnow  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_session_factory  # noqa: E402
from app.main import app as _fastapi_app  # noqa: E402
from app.models.account import Account, CitizenProfile  # noqa: E402
from app.models.enums import AccountRole, AccountStatus, VerificationStatus, VolunteerType  # noqa: E402
from app.models.verification import IdentityVerification  # noqa: E402
from app.models.volunteer import VolunteerProfile  # noqa: E402
from app.services.seed import seed_reference_data  # noqa: E402


def _bootstrap_ephemeral_sqlite() -> None:
    """Ensure /tmp SQLite has schema, reference catalog, and demo accounts on cold start."""
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    db = get_session_factory()()
    try:
        seed_reference_data(db)
        if db.scalar(select(Account.id).limit(1)) is None:
            now = utcnow()
            demo_pw = hash_password("helpx-demo-123")

            admin_id = uuid.uuid4()
            db.add(
                Account(
                    id=admin_id,
                    role=AccountRole.ADMIN,
                    auth_subject=str(admin_id),
                    password_hash=demo_pw,
                    full_name="HelpX Admin",
                    email="admin@helpx.org",
                    status=AccountStatus.ACTIVE,
                    notification_preferences={},
                )
            )

            citizen_id = uuid.uuid4()
            db.add(
                Account(
                    id=citizen_id,
                    role=AccountRole.CITIZEN,
                    auth_subject=str(citizen_id),
                    password_hash=demo_pw,
                    full_name="Ananya Sharma",
                    email="citizen01@helpx.dev",
                    phone="+919810000001",
                    status=AccountStatus.ACTIVE,
                    notification_preferences={},
                )
            )
            db.add(
                CitizenProfile(
                    account_id=citizen_id,
                    date_of_birth=date(1992, 5, 14),
                    locality="Lodhi Colony",
                    city="New Delhi",
                    state="Delhi",
                )
            )
            db.add(
                IdentityVerification(
                    account_id=citizen_id,
                    role=AccountRole.CITIZEN,
                    document_type="national_id",
                    status=VerificationStatus.APPROVED,
                    submitted_at=now,
                    reviewed_at=now,
                    reviewed_by_id=admin_id,
                    expires_at=now + timedelta(days=365),
                )
            )

            volunteer_id = uuid.uuid4()
            db.add(
                Account(
                    id=volunteer_id,
                    role=AccountRole.VOLUNTEER,
                    auth_subject=str(volunteer_id),
                    password_hash=demo_pw,
                    full_name="Arjun Mehta",
                    email="volunteer01@helpx.dev",
                    phone="+919810000101",
                    status=AccountStatus.ACTIVE,
                    notification_preferences={},
                )
            )
            db.add(
                VolunteerProfile(
                    account_id=volunteer_id,
                    volunteer_type=VolunteerType.ADULT,
                    date_of_birth=date(1995, 8, 22),
                    volunteer_code="HX-VOL-0001",
                    is_available=True,
                    service_radius_km=10.0,
                    current_lat=28.5893,
                    current_lng=77.2198,
                    location_updated_at=now,
                    city="New Delhi",
                    languages=["en", "hi"],
                    sos_opt_in=True,
                    leaderboard_opt_in=True,
                )
            )
            db.add(
                IdentityVerification(
                    account_id=volunteer_id,
                    role=AccountRole.VOLUNTEER,
                    volunteer_type=VolunteerType.ADULT,
                    document_type="national_id",
                    status=VerificationStatus.APPROVED,
                    submitted_at=now,
                    reviewed_at=now,
                    reviewed_by_id=admin_id,
                    expires_at=now + timedelta(days=365),
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if _USING_TMP_SQLITE:
    _bootstrap_ephemeral_sqlite()


class _VercelRewritePathMiddleware:
    """Restore original request path when Vercel rewrites /api/* or /health to /api/index?__path=..."""

    def __init__(self, inner_app):
        self.inner_app = inner_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") in ("http", "websocket"):
            raw_qs = scope.get("query_string", b"").decode("latin-1")
            if "__path=" in raw_qs:
                pairs = parse_qsl(raw_qs, keep_blank_values=True)
                restored_path = None
                remaining = []
                for key, value in pairs:
                    if key == "__path" and restored_path is None:
                        restored_path = value
                    else:
                        remaining.append((key, value))
                if restored_path:
                    scope = dict(scope)
                    scope["path"] = restored_path
                    scope["raw_path"] = restored_path.encode("utf-8")
                    scope["query_string"] = urlencode(remaining).encode("latin-1")
        return await self.inner_app(scope, receive, send)


app = _VercelRewritePathMiddleware(_fastapi_app)

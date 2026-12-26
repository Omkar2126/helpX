"""Vercel Python serverless entrypoint for the HelpX FastAPI backend."""

from __future__ import annotations

import os
import sys
import threading
import uuid
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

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

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402, F401 - register all SQLAlchemy models
from app.core.time import utcnow  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_session_factory  # noqa: E402
from app.main import app as _fastapi_app  # noqa: E402
from app.models.account import Account, CitizenProfile, Institution  # noqa: E402
from app.models.enums import (  # noqa: E402
    AccountRole,
    AccountStatus,
    PriorityTier,
    RequestStatus,
    Urgency,
    VerificationStatus,
    VolunteerType,
    WhenNeeded,
)
from app.models.requests import HelpRequest, RequestLocation  # noqa: E402
from app.models.rewards import AchievementBadge, RewardItem  # noqa: E402
from app.models.taxonomy import HelpCategory  # noqa: E402
from app.models.verification import IdentityVerification  # noqa: E402
from app.models.volunteer import Skill, VolunteerProfile, VolunteerSkill  # noqa: E402
from app.seed_data import BADGES, CATEGORIES, INSTITUTIONS, REWARD_ITEMS, SKILLS  # noqa: E402
from app.services.seed import _category_fields, seed_reference_data  # noqa: E402

# Precomputed bcrypt hash (12 rounds) for "helpx-demo-123" so cold-start seeding is <50ms.
_DEMO_PASSWORD_HASH = "$2b$12$bu28arKa0iQlxlZOxdTi1ODAcug4le.QJHKJAyghISksVpvGOfmh."
_SEED_NS = uuid.UUID("a4f3b2c1-7d8e-4f90-a1b2-c3d4e5f60718")
_BOOTSTRAP_LOCK = threading.Lock()

_AREAS = [
    ("Lodhi Colony", 28.5893, 77.2198, "C-14, Ground Floor, Lodhi Colony", "Near Lodhi Garden Gate 3"),
    ("Jor Bagh", 28.5862, 77.2115, "B-22, First Floor, Jor Bagh", "Opposite Jor Bagh Market"),
    ("Khan Market", 28.6004, 77.2270, "Shop 7, Middle Lane, Khan Market", "Behind Khan Market metro gate 1"),
    ("Sundar Nagar", 28.5952, 77.2352, "D-9, Sundar Nagar", "Near Sundar Nagar Park"),
    ("Golf Links", 28.5919, 77.2337, "18, Golf Links", "Near Golf Links Club"),
    ("Nizamuddin West", 28.5880, 77.2440, "A-41, Nizamuddin West", "Near Nizamuddin Basti bus stop"),
    ("Defence Colony", 28.5729, 77.2310, "B-88, Second Floor, Defence Colony", "Near Defence Colony Market"),
    ("Lajpat Nagar", 28.5677, 77.2433, "F-112, Lajpat Nagar II", "Near Central Market Gurudwara"),
]

_CITIZENS = [
    ("Ananya Sharma", 0),
    ("Rajesh Iyer", 1),
    ("Sunita Devi", 2),
    ("Mohammed Farooq", 3),
    ("Lakshmi Nair", 4),
    ("Balbir Singh", 5),
    ("Deepa Krishnan", 6),
    ("Ashok Yadav", 7),
    ("Fatima Begum", 0),
    ("Suresh Pillai", 5),
    ("Kamla Devi", 0),
    ("Rakesh Chauhan", 4),
    ("Meenakshi Sundaram", 2),
    ("Arif Sheikh", 7),
    ("Geeta Kapoor", 3),
]

_VOLUNTEERS = [
    ("Arjun Mehta", VolunteerType.ADULT),
    ("Meera Kapoor", VolunteerType.ADULT),
    ("Kabir Sethi", VolunteerType.ADULT),
    ("Rohan Bhatia", VolunteerType.ADULT),
    ("Sana Qureshi", VolunteerType.ADULT),
    ("Dev Malhotra", VolunteerType.ADULT),
    ("Priya Nair", VolunteerType.ADULT),
    ("Imran Khan", VolunteerType.ADULT),
    ("Neha Kulkarni", VolunteerType.ADULT),
    ("Vikram Singh", VolunteerType.ADULT),
    ("Anjali Desai", VolunteerType.ADULT),
    ("Sameer Joshi", VolunteerType.ADULT),
    ("Pooja Reddy", VolunteerType.ADULT),
    ("Karan Malhotra", VolunteerType.ADULT),
    ("Sneha Iyer", VolunteerType.ADULT),
    ("Rahul Verma", VolunteerType.ADULT),
    ("Divya Menon", VolunteerType.ADULT),
    ("Aditya Rao", VolunteerType.ADULT),
    ("Nisha Pillai", VolunteerType.ADULT),
    ("Manish Gupta", VolunteerType.ADULT),
    ("Kavya Krishnan", VolunteerType.ADULT),
    ("Tarun Bansal", VolunteerType.ADULT),
    ("Ritu Chawla", VolunteerType.ADULT),
    ("Harsh Vardhan", VolunteerType.ADULT),
    ("Shreya Ghosh", VolunteerType.ADULT),
    ("Ishaan Verma", VolunteerType.STUDENT),
    ("Tanvi Arora", VolunteerType.STUDENT),
    ("Yash Thakur", VolunteerType.STUDENT),
    ("Riya Sen", VolunteerType.STUDENT),
    ("Amanpreet Singh", VolunteerType.STUDENT),
    ("Simran Kaur", VolunteerType.STUDENT),
]


def _det_id(key: str) -> uuid.UUID:
    return uuid.uuid5(_SEED_NS, key)


def _bootstrap_ephemeral_sqlite() -> None:
    """Ensure /tmp SQLite has schema, reference catalog, and deterministic demo accounts."""
    with _BOOTSTRAP_LOCK:
        engine = get_engine()
        Base.metadata.create_all(bind=engine)
        db = get_session_factory()()
        try:
            if db.scalar(select(Account.id).limit(1)) is None:
                for item in INSTITUTIONS:
                    db.add(
                        Institution(
                            id=_det_id(f"inst:{item['name']}"),
                            name=item["name"],
                            institution_type=item["institution_type"],
                            city=item["city"],
                            state=item["state"],
                            is_active=True,
                        )
                    )
                for item in CATEGORIES:
                    db.add(
                        HelpCategory(
                            id=_det_id(f"cat:{item['slug']}"),
                            slug=item["slug"],
                            is_active=True,
                            **_category_fields(item),
                        )
                    )
                for item in SKILLS:
                    db.add(
                        Skill(
                            id=_det_id(f"skill:{item['code']}"),
                            code=item["code"],
                            name=item["name"],
                            description=item.get("description"),
                            requires_qualification=item["requires_qualification"],
                            qualification_type=item.get("qualification_type"),
                            is_active=True,
                        )
                    )
                for item in BADGES:
                    db.add(
                        AchievementBadge(
                            id=_det_id(f"badge:{item['code']}"),
                            code=item["code"],
                            name=item["name"],
                            description=item["description"],
                            icon=item.get("icon"),
                            criteria=dict(item["criteria"]),
                            is_active=True,
                        )
                    )
                for item in REWARD_ITEMS:
                    db.add(
                        RewardItem(
                            id=_det_id(f"reward:{item['code']}"),
                            code=item["code"],
                            title=item["title"],
                            description=item["description"],
                            points_cost=item["points_cost"],
                            requires_min_tasks=item["requires_min_tasks"],
                            sort_order=item["sort_order"],
                            is_active=True,
                        )
                    )
                db.flush()
            seed_reference_data(db)
            if db.scalar(select(Account.id).limit(1)) is None:
                now = utcnow()
                admins = [
                    ("admin@helpx.org", "HelpX Admin"),
                    ("ops@helpx.org", "Operations Lead"),
                    ("safety@helpx.org", "Safety Officer"),
                ]
                primary_admin_id = _det_id("account:admin@helpx.org")
                for email, full_name in admins:
                    aid = _det_id(f"account:{email}")
                    db.add(
                        Account(
                            id=aid,
                            role=AccountRole.ADMIN,
                            auth_subject=str(aid),
                            password_hash=_DEMO_PASSWORD_HASH,
                            full_name=full_name,
                            email=email,
                            status=AccountStatus.ACTIVE,
                            notification_preferences={},
                        )
                    )

                college = db.scalar(
                    select(Institution).where(Institution.institution_type == "college").limit(1)
                )
                skills = list(
                    db.scalars(select(Skill).where(Skill.requires_qualification.is_(False))).all()
                )

                citizen_ids: list[uuid.UUID] = []
                for idx, (full_name, area_idx) in enumerate(_CITIZENS, start=1):
                    email = f"citizen{idx:02d}@helpx.dev"
                    cid = _det_id(f"account:{email}")
                    citizen_ids.append(cid)
                    area_name, _, _, _, _ = _AREAS[area_idx]
                    db.add(
                        Account(
                            id=cid,
                            role=AccountRole.CITIZEN,
                            auth_subject=str(cid),
                            password_hash=_DEMO_PASSWORD_HASH,
                            full_name=full_name,
                            email=email,
                            phone=f"+919810000{idx:03d}",
                            status=AccountStatus.ACTIVE,
                            notification_preferences={},
                        )
                    )
                    db.add(
                        CitizenProfile(
                            account_id=cid,
                            date_of_birth=date(1975 + (idx % 20), (idx % 12) + 1, (idx % 25) + 1),
                            locality=area_name,
                            city="New Delhi",
                            state="Delhi",
                        )
                    )
                    db.add(
                        IdentityVerification(
                            id=_det_id(f"verif:{email}"),
                            account_id=cid,
                            role=AccountRole.CITIZEN,
                            document_type="national_id",
                            status=VerificationStatus.APPROVED,
                            submitted_at=now - timedelta(days=30),
                            reviewed_at=now - timedelta(days=29),
                            reviewed_by_id=primary_admin_id,
                            expires_at=now + timedelta(days=365),
                        )
                    )

                for idx, (full_name, vtype) in enumerate(_VOLUNTEERS, start=1):
                    email = f"volunteer{idx:02d}@helpx.dev"
                    vid = _det_id(f"account:{email}")
                    _, lat, lng, _, _ = _AREAS[idx % len(_AREAS)]
                    is_pending = idx in (30, 31)
                    is_student = vtype == VolunteerType.STUDENT
                    db.add(
                        Account(
                            id=vid,
                            role=AccountRole.VOLUNTEER,
                            auth_subject=str(vid),
                            password_hash=_DEMO_PASSWORD_HASH,
                            full_name=full_name,
                            email=email,
                            phone=f"+919820000{idx:03d}",
                            status=AccountStatus.ACTIVE,
                            notification_preferences={},
                        )
                    )
                    db.add(
                        VolunteerProfile(
                            account_id=vid,
                            volunteer_type=vtype,
                            date_of_birth=date(2007 if is_student else 1990 + (idx % 10), (idx % 12) + 1, 12),
                            institution_id=college.id if is_student and college else None,
                            guardian_consent=is_student,
                            guardian_contact=f"+919830000{idx:03d}" if is_student else None,
                            volunteer_code=None if is_pending else f"HX-VOL-{idx:04d}",
                            is_available=not is_pending,
                            service_radius_km=10.0,
                            current_lat=lat,
                            current_lng=lng,
                            location_updated_at=now,
                            city="New Delhi",
                            languages=["en", "hi"],
                            sos_opt_in=(not is_student and not is_pending),
                            leaderboard_opt_in=(not is_student),
                        )
                    )
                    db.add(
                        IdentityVerification(
                            id=_det_id(f"verif:{email}"),
                            account_id=vid,
                            role=AccountRole.VOLUNTEER,
                            volunteer_type=vtype,
                            document_type="student_id" if is_student else "national_id",
                            institution_id=college.id if is_student and college else None,
                            guardian_consent=is_student,
                            guardian_contact=f"+919830000{idx:03d}" if is_student else None,
                            status=VerificationStatus.PENDING if is_pending else VerificationStatus.APPROVED,
                            submitted_at=now - timedelta(days=2 if is_pending else 25),
                            reviewed_at=None if is_pending else (now - timedelta(days=24)),
                            reviewed_by_id=None if is_pending else primary_admin_id,
                            expires_at=None if is_pending else (now + timedelta(days=365)),
                        )
                    )
                    for skill in skills[:4]:
                        db.add(
                            VolunteerSkill(
                                id=_det_id(f"vskill:{email}:{skill.code}"),
                                volunteer_id=vid,
                                skill_id=skill.id,
                            )
                        )

                # Seed sample open help requests so citizen/volunteer/admin feeds are populated
                categories_by_slug = {c.slug: c for c in db.scalars(select(HelpCategory)).all()}
                sample_requests = [
                    ("grocery_household", 0, "Weekly grocery pickup from Mother Dairy", "Need help picking up milk, vegetables, and rice for an elderly parent.", PriorityTier.LOW, Urgency.NORMAL),
                    ("digital_literacy", 1, "Help setting up UPI and pension passbook app", "Senior citizen needs patient guidance installing and verifying bank passbook app.", PriorityTier.MEDIUM, Urgency.NORMAL),
                    ("elderly_assistance", 2, "Evening walk companionship near Khan Market", "Looking for a friendly volunteer to accompany my father for a 30-minute walk.", PriorityTier.LOW, Urgency.NORMAL),
                ]
                for idx, (slug, area_idx, title, desc, priority, urgency) in enumerate(sample_requests, start=1):
                    cat = categories_by_slug.get(slug)
                    if not cat:
                        continue
                    rid = _det_id(f"req:sample:{idx}")
                    area_name, lat, lng, addr, landmark = _AREAS[area_idx]
                    db.add(
                        HelpRequest(
                            id=rid,
                            citizen_id=citizen_ids[idx - 1],
                            category_id=cat.id,
                            title=title,
                            description=desc,
                            priority_tier=priority,
                            urgency=urgency,
                            status=RequestStatus.OPEN,
                            when_needed=WhenNeeded.IMMEDIATE,
                            public_area_label=area_name,
                            submitted_at=now - timedelta(hours=idx),
                            expires_at=now + timedelta(days=3),
                        )
                    )
                    db.add(
                        RequestLocation(
                            request_id=rid,
                            latitude=lat,
                            longitude=lng,
                            public_latitude=round(lat, 3),
                            public_longitude=round(lng, 3),
                            address_line=addr,
                            landmark=landmark,
                            area_label=area_name,
                            city="New Delhi",
                            state="Delhi",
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

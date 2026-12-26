"""Shared pytest fixtures for the HelpX backend test-suite.

The suite runs against in-memory SQLite with local auth, local signed storage,
no malware scanner and the deterministic AI fallback. Environment variables are
set *before* any ``app.*`` import because Settings is cached.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_STORAGE_DIR = tempfile.mkdtemp(prefix="helpx-tests-storage-")

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "AUTH_PROVIDER": "local",
        "DATABASE_URL": "sqlite://",
        "LOCAL_JWT_SECRET": "test-secret-that-is-long-enough-0123456789",
        "STORAGE_BACKEND": "local",
        "LOCAL_STORAGE_DIR": _STORAGE_DIR,
        "MALWARE_SCANNER": "none",
        "AI_PROVIDER": "disabled",
        "PUSH_PROVIDER": "log",
        "RATE_LIMIT_ENABLED": "false",
        "PUBLIC_BASE_URL": "http://testserver",
        "AI_API_KEY": "",
        "LOG_LEVEL": "WARNING",
        "LOG_JSON": "false",
        "ENABLE_DOCS": "true",
        "METRICS_ENABLED": "true",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.metrics import reset_metrics  # noqa: E402
from app.core.rate_limit import reset_rate_limits  # noqa: E402
from app.core.security import issue_dev_token, reset_token_verifier_cache  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import (  # noqa: E402
    dispose_engine,
    get_engine,
    get_session_factory,
)
from app.main import app  # noqa: E402
from app.models.account import Account  # noqa: E402
from app.models.enums import AccountRole, AccountStatus  # noqa: E402
from app.services.seed import seed_reference_data  # noqa: E402
from app.services.storage import clear_storage_cache  # noqa: E402

API = "/api/v1"

# 1x1 transparent PNG (valid image signature for scan=none flow)
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
    b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"

DEFAULT_LAT = 28.6139
DEFAULT_LNG = 77.2090


@dataclass
class Actor:
    uid: str
    id: str
    phone: str
    headers: dict[str, str]
    role: str = "citizen"
    extra: dict[str, Any] = field(default_factory=dict)


def _clean_storage() -> None:
    root = Path(_STORAGE_DIR)
    if root.exists():
        for child in root.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def database():
    """Fresh schema + seeded catalog for every test."""
    dispose_engine()
    clear_storage_cache()
    reset_token_verifier_cache()
    reset_rate_limits()
    reset_metrics()
    _clean_storage()
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    session = get_session_factory()()
    try:
        seed_reference_data(session)
        session.commit()
    finally:
        session.close()
    yield
    dispose_engine()


@pytest.fixture
def db():
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(database):
    with TestClient(app) as test_client:
        yield test_client


class HelpXApi:
    """Thin test client wrapper with registration/verification helpers."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self._phone_counter = 100_000_000

    # ── low-level ──────────────────────────────────────────────
    def next_phone(self) -> str:
        self._phone_counter += 1
        return f"+9199{self._phone_counter:08d}"

    def headers(self, uid: str, phone: str | None = None, email: str | None = None) -> dict[str, str]:
        token, _ttl = issue_dev_token(uid=uid, phone_number=phone, email=email)
        return {"Authorization": f"Bearer {token}"}

    def post(self, path: str, actor: Actor | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        if actor is not None:
            headers.update(actor.headers)
        return self.client.post(f"{API}{path}", headers=headers, **kwargs)

    def get(self, path: str, actor: Actor | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        if actor is not None:
            headers.update(actor.headers)
        return self.client.get(f"{API}{path}", headers=headers, **kwargs)

    def patch(self, path: str, actor: Actor | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        if actor is not None:
            headers.update(actor.headers)
        return self.client.patch(f"{API}{path}", headers=headers, **kwargs)

    def put(self, path: str, actor: Actor | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        if actor is not None:
            headers.update(actor.headers)
        return self.client.put(f"{API}{path}", headers=headers, **kwargs)

    def delete(self, path: str, actor: Actor | None = None, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        if actor is not None:
            headers.update(actor.headers)
        return self.client.delete(f"{API}{path}", headers=headers, **kwargs)

    # ── accounts ───────────────────────────────────────────────
    def register_citizen(
        self,
        uid: str = "cit-1",
        *,
        name: str = "Asha Citizen",
        dob: str | None = "1990-05-10",
        phone: str | None = None,
        email: str | None = None,
        city: str = "New Delhi",
        state: str = "Delhi",
    ) -> Actor:
        phone = phone or self.next_phone()
        headers = self.headers(uid, phone, email)
        body: dict[str, Any] = {
            "role": "citizen",
            "full_name": name,
            "city": city,
            "state": state,
            "locality": "Central Delhi",
        }
        if dob is not None:
            body["date_of_birth"] = dob
        response = self.client.post(f"{API}/auth/register", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return Actor(uid=uid, id=response.json()["account"]["id"], phone=phone, headers=headers, role="citizen")

    def register_volunteer(
        self,
        uid: str = "vol-1",
        *,
        name: str = "Vikram Volunteer",
        dob: str = "1992-03-04",
        volunteer_type: str = "adult",
        phone: str | None = None,
        email: str | None = None,
        institution_id: str | None = None,
        guardian_consent: bool = False,
        guardian_contact: str | None = None,
        city: str = "New Delhi",
    ) -> Actor:
        phone = phone or self.next_phone()
        headers = self.headers(uid, phone, email)
        body: dict[str, Any] = {
            "role": "volunteer",
            "full_name": name,
            "volunteer_type": volunteer_type,
            "date_of_birth": dob,
            "city": city,
            "languages": ["en", "hi"],
            "guardian_consent": guardian_consent,
            "guardian_contact": guardian_contact,
        }
        if institution_id is not None:
            body["institution_id"] = institution_id
        response = self.client.post(f"{API}/auth/register", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return Actor(uid=uid, id=response.json()["account"]["id"], phone=phone, headers=headers, role="volunteer")

    def make_admin(
        self,
        uid: str = "admin-1",
        *,
        role: str = "admin",
        institution_id: str | None = None,
        name: str = "Priya Admin",
    ) -> Actor:
        phone = self.next_phone()
        session = get_session_factory()()
        try:
            account = Account(
                role=AccountRole(role),
                auth_subject=uid,
                full_name=name,
                phone=phone,
                status=AccountStatus.ACTIVE,
                institution_id=uuid.UUID(institution_id) if institution_id else None,
                notification_preferences={},
            )
            session.add(account)
            session.commit()
            actor_id = str(account.id)
        finally:
            session.close()
        return Actor(
            uid=uid,
            id=actor_id,
            phone=phone,
            headers=self.headers(uid, phone),
            role=role,
        )

    # ── verification ───────────────────────────────────────────
    def upload_document(
        self,
        actor: Actor,
        verification_id: str,
        *,
        content: bytes = PNG_BYTES,
        content_type: str = "image/png",
        filename: str = "id.png",
        document_type: str = "id_card",
        complete: bool = True,
    ) -> dict[str, Any]:
        response = self.post(
            f"/verifications/{verification_id}/documents/upload-url",
            actor,
            json={
                "document_type": document_type,
                "filename": filename,
                "content_type": content_type,
                "size_bytes": len(content),
            },
        )
        assert response.status_code == 201, response.text
        ticket = response.json()
        if not complete:
            return ticket
        put = self.client.put(
            ticket["upload_url"],
            content=content,
            headers={**ticket["headers"], "Content-Type": content_type},
        )
        assert put.status_code == 200, put.text
        done = self.post(f"/verifications/documents/{ticket['document_id']}/complete", actor)
        assert done.status_code == 200, done.text
        return done.json()

    def submit_verification(
        self, actor: Actor, admin: Actor, *, approve: bool = True, document_type: str = "id_card"
    ) -> dict[str, Any]:
        created = self.post("/verifications/me", actor, json={"document_type": document_type})
        assert created.status_code == 201, created.text
        verification = created.json()
        self.upload_document(actor, verification["id"])
        submitted = self.post(f"/verifications/{verification['id']}/submit", actor)
        assert submitted.status_code == 200, submitted.text
        if admin is not None:
            decided = self.post(
                f"/admin/verifications/{verification['id']}/decision",
                admin,
                json={"decision": "approve" if approve else "reject", "reason": None if approve else "Blurry document"},
            )
            assert decided.status_code == 200, decided.text
            return decided.json()
        return submitted.json()

    def verify_citizen(self, actor: Actor, admin: Actor) -> dict[str, Any]:
        return self.submit_verification(actor, admin)

    def verify_volunteer(self, actor: Actor, admin: Actor) -> dict[str, Any]:
        return self.submit_verification(actor, admin)

    def ready_citizen(self, admin: Actor, uid: str = "cit-1", **kwargs) -> Actor:
        actor = self.register_citizen(uid, **kwargs)
        self.verify_citizen(actor, admin)
        return actor

    def ready_volunteer(
        self,
        admin: Actor,
        uid: str = "vol-1",
        *,
        skills: list[str] | None = None,
        lat: float = DEFAULT_LAT,
        lng: float = DEFAULT_LNG,
        service_radius_km: float = 10.0,
        sos_opt_in: bool = True,
        leaderboard_opt_in: bool = True,
        available: bool = True,
        **register_kwargs: Any,
    ) -> Actor:
        actor = self.register_volunteer(uid, **register_kwargs)
        self.verify_volunteer(actor, admin)
        if skills:
            response = self.put("/volunteer/skills", actor, json={"skill_codes": skills})
            assert response.status_code == 200, response.text
        response = self.patch(
            "/volunteer/profile",
            actor,
            json={
                "is_available": available,
                "service_radius_km": service_radius_km,
                "sos_opt_in": sos_opt_in,
                "leaderboard_opt_in": leaderboard_opt_in,
            },
        )
        assert response.status_code == 200, response.text
        response = self.put("/volunteer/location", actor, json={"latitude": lat, "longitude": lng})
        assert response.status_code == 200, response.text
        return actor

    # ── requests / tasks flow ──────────────────────────────────
    def create_request(
        self,
        actor: Actor,
        *,
        category_slug: str = "daily_assistance",
        subcategory: str | None = "household_chores",
        title: str = "Need help with household chores",
        description: str = "I need assistance with cleaning and organising my kitchen today.",
        lat: float = DEFAULT_LAT,
        lng: float = DEFAULT_LNG,
        submit: bool = True,
        **extra: Any,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "title": title,
            "description": description,
            "category_slug": category_slug,
            "subcategory": subcategory,
            "location": {"latitude": lat, "longitude": lng, "city": "New Delhi", "state": "Delhi", "area_label": "Connaught Place"},
            "submit": submit,
            **extra,
        }
        response = self.post("/requests", actor, json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def make_offer(self, volunteer: Actor, request_id: str, message: str = "I can help today.") -> dict[str, Any]:
        response = self.post(
            f"/volunteer/requests/{request_id}/offers", volunteer, json={"message": message}
        )
        assert response.status_code == 201, response.text
        return response.json()

    def assign(
        self, citizen: Actor, volunteer: Actor, request_id: str, message: str = "I can help today."
    ) -> dict[str, Any]:
        offer = self.make_offer(volunteer, request_id, message)
        response = self.post(
            f"/requests/{request_id}/select-volunteer", citizen, json={"offer_id": offer["id"]}
        )
        assert response.status_code == 201, response.text
        return response.json()["assignment"]

    def start_task(self, volunteer: Actor, assignment_id: str) -> dict[str, Any]:
        response = self.post(f"/volunteer/tasks/{assignment_id}/start", volunteer)
        assert response.status_code == 200, response.text
        return response.json()

    def add_proof(
        self,
        volunteer: Actor,
        assignment_id: str,
        *,
        content: bytes = PNG_BYTES,
        content_type: str = "image/png",
        filename: str = "proof.png",
        caption: str = "Completed work",
    ) -> dict[str, Any]:
        response = self.post(
            f"/volunteer/tasks/{assignment_id}/proofs/upload-url",
            volunteer,
            json={
                "content_type": content_type,
                "filename": filename,
                "size_bytes": len(content),
                "caption": caption,
            },
        )
        assert response.status_code == 201, response.text
        ticket = response.json()
        put = self.client.put(
            ticket["upload_url"],
            content=content,
            headers={**ticket["headers"], "Content-Type": content_type},
        )
        assert put.status_code == 200, put.text
        done = self.post(
            f"/volunteer/tasks/{assignment_id}/proofs/{ticket['proof_id']}/complete", volunteer
        )
        assert done.status_code == 200, done.text
        return done.json()

    def finish_task(self, volunteer: Actor, assignment_id: str, note: str = "All done.") -> dict[str, Any]:
        response = self.post(f"/volunteer/tasks/{assignment_id}/finish", volunteer, json={"note": note})
        assert response.status_code == 200, response.text
        return response.json()

    def complete_full_task(
        self,
        citizen: Actor,
        volunteer: Actor,
        *,
        category_slug: str = "daily_assistance",
        subcategory: str | None = "household_chores",
        request_id: str | None = None,
        confirm: bool = True,
    ) -> dict[str, Any]:
        if request_id is None:
            request = self.create_request(citizen, category_slug=category_slug, subcategory=subcategory)
            request_id = request["id"]
        if not any_offer_exists(self, volunteer, request_id):
            assignment = self.assign(citizen, volunteer, request_id)
        else:
            offers = self.get(f"/requests/{request_id}/offers", citizen).json()
            mine = next(o for o in offers if o["volunteer_id"] == volunteer.id)
            selected = self.post(
                f"/requests/{request_id}/select-volunteer", citizen, json={"offer_id": mine["id"]}
            )
            assert selected.status_code == 201, selected.text
            assignment = selected.json()["assignment"]
        self.start_task(volunteer, assignment["id"])
        self.add_proof(volunteer, assignment["id"])
        self.finish_task(volunteer, assignment["id"])
        confirm_response = None
        if confirm:
            confirm_response = self.post(f"/requests/{request_id}/confirm-completion", citizen)
            assert confirm_response.status_code == 200, confirm_response.text
        return {
            "request_id": request_id,
            "assignment_id": assignment["id"],
            "confirm_response": confirm_response.json() if confirm_response else None,
        }


def any_offer_exists(api: HelpXApi, volunteer: Actor, request_id: str) -> bool:
    response = api.get(f"/volunteer/requests/{request_id}", volunteer)
    if response.status_code != 200:
        return False
    return response.json().get("my_offer") is not None


@pytest.fixture
def api(client):
    return HelpXApi(client)


@pytest.fixture
def admin(api: HelpXApi) -> Actor:
    return api.make_admin("admin-1")


@pytest.fixture
def citizen(api: HelpXApi, admin: Actor) -> Actor:
    return api.ready_citizen(admin, "cit-1")


@pytest.fixture
def volunteer(api: HelpXApi, admin: Actor) -> Actor:
    return api.ready_volunteer(admin, "vol-1", skills=["household_chores"])

"""Seed a populated local development dataset through the public HTTP API.

Usage (with the API running and reference data seeded, admins created via CLI):

    python scripts/seed_dev_dataset.py
    python scripts/seed_dev_dataset.py --base-url http://127.0.0.1:8001/api/v1

What it creates (idempotent - safe to run again):
  * 15 verified citizens  (citizen01@helpx.dev  .. citizen15@helpx.dev)
  * 31 volunteers         (volunteer01@helpx.dev .. volunteer31@helpx.dev)
       - 25 adults + 4 verified students + 2 students left pending verification
  * qualifications, skills, availability slots, locations, trusted contacts
  * a spread of requests: open, offers received, assigned, in progress,
    awaiting confirmation, completed (with feedback, points, badges) and cancelled
  * two SOS events (one acknowledged + escalated + resolved, one cancelled)
  * safety reports (one open, one resolved) and one open dispute
  * one pending qualification application

All accounts use the password: helpx-demo-123
Admins (created separately with `python -m app.cli create-admin`):
  admin@helpx.org, ops@helpx.org, safety@helpx.org
"""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

PASSWORD = "helpx-demo-123"
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc`\xf8\xcf\xc0\x00\x00"
    b"\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)
# A larger, still tiny, PNG so uploads are not zero-ish bytes.
PNG_BYTES = PNG_BYTES * 40

AREAS: list[dict[str, Any]] = [
    {"name": "Lodhi Colony", "lat": 28.5893, "lng": 77.2198, "address": "C-14, Ground Floor, Lodhi Colony", "landmark": "Near Lodhi Garden Gate 3"},
    {"name": "Jor Bagh", "lat": 28.5862, "lng": 77.2115, "address": "B-22, First Floor, Jor Bagh", "landmark": "Opposite Jor Bagh Market"},
    {"name": "Khan Market", "lat": 28.6004, "lng": 77.2270, "address": "Shop 7, Middle Lane, Khan Market", "landmark": "Behind Khan Market metro gate 1"},
    {"name": "Sundar Nagar", "lat": 28.5952, "lng": 77.2352, "address": "D-9, Sundar Nagar", "landmark": "Near Sundar Nagar Park"},
    {"name": "Golf Links", "lat": 28.5919, "lng": 77.2337, "address": "18, Golf Links", "landmark": "Near Golf Links Club"},
    {"name": "Nizamuddin West", "lat": 28.5880, "lng": 77.2440, "address": "A-41, Nizamuddin West", "landmark": "Near Nizamuddin Basti bus stop"},
    {"name": "Defence Colony", "lat": 28.5729, "lng": 77.2310, "address": "B-88, Second Floor, Defence Colony", "landmark": "Near Defence Colony Market"},
    {"name": "Lajpat Nagar", "lat": 28.5677, "lng": 77.2433, "address": "F-112, Lajpat Nagar II", "landmark": "Near Central Market Gurudwara"},
]

CITIZENS: list[tuple[str, str]] = [
    ("Ananya Sharma", "Lodhi Colony"),
    ("Rajesh Iyer", "Jor Bagh"),
    ("Sunita Devi", "Khan Market"),
    ("Mohammed Farooq", "Sundar Nagar"),
    ("Lakshmi Nair", "Golf Links"),
    ("Balbir Singh", "Nizamuddin West"),
    ("Deepa Krishnan", "Defence Colony"),
    ("Ashok Yadav", "Lajpat Nagar"),
    ("Fatima Begum", "Lodhi Colony"),
    ("Suresh Pillai", "Nizamuddin West"),
    ("Kamla Devi", "Lodhi Colony"),
    ("Rakesh Chauhan", "Golf Links"),
    ("Meenakshi Sundaram", "Khan Market"),
    ("Arif Sheikh", "Lajpat Nagar"),
    ("Geeta Kapoor", "Sundar Nagar"),
]

# (full name, volunteer_type)
VOLUNTEERS: list[tuple[str, str]] = [
    ("Arjun Mehta", "adult"),
    ("Meera Kapoor", "adult"),
    ("Kabir Sethi", "adult"),
    ("Rohan Bhatia", "adult"),
    ("Sana Qureshi", "adult"),
    ("Dev Malhotra", "adult"),
    ("Priya Nair", "adult"),
    ("Imran Khan", "adult"),
    ("Neha Kulkarni", "adult"),
    ("Vikram Singh", "adult"),
    ("Anjali Desai", "adult"),
    ("Sameer Joshi", "adult"),
    ("Pooja Reddy", "adult"),
    ("Karan Malhotra", "adult"),
    ("Sneha Iyer", "adult"),
    ("Rahul Verma", "adult"),
    ("Divya Menon", "adult"),
    ("Aditya Rao", "adult"),
    ("Nisha Pillai", "adult"),
    ("Manish Gupta", "adult"),
    ("Kavya Krishnan", "adult"),
    ("Tarun Bansal", "adult"),
    ("Ritu Chawla", "adult"),
    ("Harsh Vardhan", "adult"),
    ("Shreya Ghosh", "adult"),
    ("Ishaan Verma", "student"),
    ("Tanvi Arora", "student"),
    ("Yash Thakur", "student"),
    ("Riya Sen", "student"),
    ("Amanpreet Singh", "student"),
    ("Simran Kaur", "student"),
]

NON_QUAL_SKILLS = [
    "accessibility_support",
    "household_chores",
    "companionship",
    "digital_literacy",
    "tutoring",
    "elderly_support",
    "grocery_shopping",
    "language_support",
    "navigation_support",
]
SKILL_WEIGHTS = {
    "accessibility_support": 0.55,
    "household_chores": 0.8,
    "companionship": 0.75,
    "digital_literacy": 0.6,
    "tutoring": 0.55,
    "elderly_support": 0.75,
    "grocery_shopping": 0.8,
    "language_support": 0.45,
    "navigation_support": 0.6,
}

# volunteer index (1-based) -> approved qualification types
QUALIFICATIONS: dict[int, list[tuple[str, str, str]]] = {
    2: [("first_aid", "First Aid (Red Cross)", "Indian Red Cross Society"), ("cpr", "CPR Certification", "Indian Red Cross Society")],
    5: [("childcare", "Childcare Level 2", "NGO Partner Network")],
    9: [("medical_professional", "Registered Nurse (GNM)", "Delhi Nursing Council")],
    12: [("first_aid", "First Aid (Red Cross)", "Indian Red Cross Society")],
    15: [("first_aid", "First Aid (Red Cross)", "Indian Red Cross Society"), ("cpr", "CPR Certification", "Indian Red Cross Society")],
    18: [("childcare", "Early Childhood Care", "NGO Partner Network")],
    21: [("electrical_safety", "Electrical Safety Certificate", "ITI Pusa")],
}
PENDING_QUALIFICATIONS: dict[int, tuple[str, str, str]] = {
    21: ("electrical_safety", "Electrical Safety Certificate", "ITI Pusa"),
}
QUALIFICATION_SKILL_MAP = {
    "first_aid": "first_aid",
    "cpr": "cpr",
    "childcare": "childcare",
    "electrical_safety": "electrical_safety",
    "medical_professional": "medical_care",
}

PENDING_VERIFICATION_VOLUNTEERS = {30, 31}
PENDING_QUALIFICATION_VOLUNTEERS = {21}

COLLEGE_NAMES_HINT = ("college",)


class ApiError(RuntimeError):
    def __init__(self, method: str, path: str, status: int, payload: Any):
        self.method = method
        self.path = path
        self.status = status
        self.payload = payload
        super().__init__(f"{method} {path} -> {status}: {payload}")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass
class Account:
    key: str
    full_name: str
    email: str
    phone: str
    user_id: str = ""
    access: str = ""
    area: dict[str, Any] = field(default_factory=dict)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access}"}


class Seeder:
    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/")
        self.http = requests.Session()
        self.admin: Account | None = None
        self.citizens: dict[int, Account] = {}
        self.volunteers: dict[int, Account] = {}
        self.institutions: list[dict[str, Any]] = []
        self.categories: dict[str, dict[str, Any]] = {}
        self.skills: dict[str, dict[str, Any]] = {}
        self.created: dict[str, int] = {}
        self.skipped: dict[str, int] = {}

    # ── low level ─────────────────────────────────────────────────────
    def call(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        headers: dict[str, str] | None = None,
        expect: tuple[int, ...] = (200, 201),
        **kwargs: Any,
    ) -> Any:
        hdrs = dict(headers or {})
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        url = path if path.startswith("http") else f"{self.base}{path}"
        resp = self.http.request(method, url, headers=hdrs, timeout=30, **kwargs)
        if resp.status_code not in expect:
            try:
                payload = resp.json()
            except Exception:  # noqa: BLE001
                payload = resp.text[:500]
            raise ApiError(method, path, resp.status_code, payload)
        if not resp.content:
            return None
        try:
            return resp.json()
        except ValueError:
            return resp.text

    def call_or_none(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            return self.call(method, path, **kwargs)
        except ApiError as exc:
            print(f"  ! {exc.method} {exc.path} failed ({exc.status}): {str(exc.payload)[:220]}")
            return None

    def bump(self, bucket: dict[str, int], key: str, by: int = 1) -> None:
        bucket[key] = bucket.get(key, 0) + by

    # ── auth ──────────────────────────────────────────────────────────
    def login(self, email: str) -> dict[str, Any] | None:
        try:
            data = self.call("POST", "/auth/login", json={"email": email, "password": PASSWORD}, expect=(200,))
            return data
        except ApiError as exc:
            if exc.status in (401, 403, 404):
                return None
            raise

    def register(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.call("POST", "/auth/register", json=payload)

    def _tokens_and_account(self, response: dict[str, Any]) -> tuple[str, str]:
        """Login returns a TokenPair; register returns MeResponse + tokens."""
        tokens = response.get("tokens") if isinstance(response.get("tokens"), dict) else response
        access = tokens["access_token"]
        account = response.get("account")
        if account is None:
            me = self.call("GET", "/auth/me", token=access)
            account = me["account"]
        return access, account["id"]

    def ensure_login(self, account: Account, register_payload: dict[str, Any]) -> dict[str, Any]:
        session = self.login(account.email)
        if session is None:
            session = self.register(register_payload)
            self.bump(self.created, "accounts")
        else:
            self.bump(self.skipped, "accounts")
        account.access, account.user_id = self._tokens_and_account(session)
        return session

    # ── verification flow ─────────────────────────────────────────────
    def _complete_document(self, token: str, verification_id: str, doc_type: str, filename: str = "id-proof.png") -> None:
        ticket = self.call(
            "POST",
            f"/verifications/{verification_id}/documents/upload-url",
            token=token,
            json={"document_type": doc_type, "filename": filename, "content_type": "image/png", "size_bytes": len(PNG_BYTES)},
        )
        put = self.http.put(ticket["upload_url"], data=PNG_BYTES, headers=ticket["headers"], timeout=30)
        if put.status_code not in (200, 201):
            raise ApiError("PUT", "upload_url", put.status_code, put.text[:300])
        self.call("POST", f"/verifications/documents/{ticket['document_id']}/complete", token=token)

    def verify_account(self, account: Account, *, role: str, doc_type: str, guardian_consent: bool = False, guardian_contact: str | None = None) -> None:
        """Submit a verification application (if needed) and, when approving, approve it."""
        me = self.call("GET", "/auth/me", token=account.access)
        if me["permissions"]["is_verified"]:
            return
        existing = self.call("GET", "/verifications/me", token=account.access, expect=(200, 404))
        if existing and existing.get("status") in ("pending", "approved"):
            pass
        elif existing and existing.get("status") == "draft":
            self._complete_document(account.access, existing["id"], doc_type)
            self.call("POST", f"/verifications/{existing['id']}/submit", token=account.access)
        else:
            body = {"document_type": doc_type, "guardian_consent": guardian_consent, "guardian_contact": guardian_contact if guardian_consent else None}
            verification = self.call("POST", "/verifications/me", token=account.access, json=body)
            self._complete_document(account.access, verification["id"], doc_type)
            self.call("POST", f"/verifications/{verification['id']}/submit", token=account.access)

    def approve_verification(self, account: Account, reason: str) -> None:
        queue = self.call("GET", "/admin/verifications", token=self.admin.access, params={"status": "pending", "page_size": 100})
        match = next((v for v in queue["items"] if v.get("account_id") == account.user_id), None)
        if match is None:
            return
        self.call(
            "POST",
            f"/admin/verifications/{match['id']}/decision",
            token=self.admin.access,
            json={"decision": "approve", "reason": reason},
        )

    # ── setup ─────────────────────────────────────────────────────────
    def setup_admin(self) -> None:
        session = self.login("admin@helpx.org")
        if session is None:
            raise SystemExit(
                "admin@helpx.org does not exist. Create the admins first:\n"
                "  python -m app.cli create-admin --email admin@helpx.org --password helpx-demo-123 --name 'Aditi Rao'"
            )
        admin = Account("admin", "Aditi Rao", "admin@helpx.org", "")
        admin.access, admin.user_id = self._tokens_and_account(session)
        self.admin = admin
        for email, name in (("ops@helpx.org", "Rohan Kulkarni"), ("safety@helpx.org", "Farah Sheikh")):
            s = self.login(email)
            if s is None:
                print(f"  ! Secondary admin {email} missing - create it with app.cli create-admin")
            else:
                self.bump(self.skipped, "admins")

    def load_reference(self) -> None:
        self.categories = {c["slug"]: c for c in self.call("GET", "/categories")}
        self.skills = {s["code"]: s for s in self.call("GET", "/categories/skills")}
        self.institutions = self.call("GET", "/institutions")
        assert len(self.categories) == 11, "reference data missing - run `python -m app.cli seed`"

    def _colleges(self) -> list[dict[str, Any]]:
        return [i for i in self.institutions if "college" in i["institution_type"]]

    def seed_admins_check(self) -> None:
        total = self.call("GET", "/admin/accounts", token=self.admin.access, params={"role": "admin", "page_size": 50})
        print(f"  admins in database: {total['total']}")

    def seed_citizens(self) -> None:
        for idx, (name, area_name) in enumerate(CITIZENS, start=1):
            area = next(a for a in AREAS if a["name"] == area_name)
            account = Account(
                key=f"citizen{idx:02d}",
                full_name=name,
                email=f"citizen{idx:02d}@helpx.dev",
                phone=f"+91982010{idx:04d}",
                area=area,
            )
            dob_year = 1950 + (idx * 3) % 45
            payload = {
                "role": "citizen",
                "full_name": name,
                "email": account.email,
                "password": PASSWORD,
                "preferred_language": "hi" if idx % 4 == 0 else "en",
                "phone": account.phone,
                "date_of_birth": f"{dob_year}-{(idx % 12) + 1:02d}-{(idx * 2) % 27 + 1:02d}",
                "locality": area_name,
                "city": "New Delhi",
                "state": "Delhi",
            }
            self.ensure_login(account, payload)
            self.verify_account(account, role="citizen", doc_type="aadhaar")
            self.approve_verification(account, "Identity document clear.")
            self.citizens[idx] = account
            print(f"  citizen {idx:02d} {name:<24} {account.email}  ({account.user_id[:8]})")

    def _volunteer_skills(self, idx: int) -> list[str]:
        picks = [code for code, weight in SKILL_WEIGHTS.items() if ((idx * 7 + len(code)) % 100) / 100.0 < weight]
        # Guarantee a useful spread for the hero volunteers.
        hero = {1: ["grocery_shopping", "household_chores", "companionship", "tutoring", "digital_literacy"],
                2: ["elderly_support", "companionship", "grocery_shopping", "household_chores"],
                3: ["tutoring", "digital_literacy", "companionship", "navigation_support"],
                4: ["household_chores", "grocery_shopping", "elderly_support"],
                5: ["accessibility_support", "companionship", "elderly_support", "language_support"],
                6: ["household_chores", "grocery_shopping", "navigation_support"],
                7: ["household_chores", "accessibility_support", "grocery_shopping"],
                8: ["navigation_support", "companionship", "digital_literacy", "grocery_shopping"]}
        base = hero.get(idx, picks)
        codes = list(dict.fromkeys(base))
        if len(codes) < 2:
            codes = list(dict.fromkeys(codes + ["household_chores", "companionship"]))
        for qtype, _title, _issuer in QUALIFICATIONS.get(idx, []):
            code = QUALIFICATION_SKILL_MAP.get(qtype)
            if code and code not in codes:
                codes.append(code)
        return codes

    def seed_volunteers(self) -> None:
        colleges = self._colleges()
        for idx, (name, vtype) in enumerate(VOLUNTEERS, start=1):
            area = AREAS[(idx * 3) % len(AREAS)]
            account = Account(
                key=f"volunteer{idx:02d}",
                full_name=name,
                email=f"volunteer{idx:02d}@helpx.dev",
                phone=f"+91983010{idx:04d}",
                area=area,
            )
            is_student = vtype == "student"
            institution = colleges[idx % len(colleges)] if is_student and colleges else None
            if idx in (30, 31) and colleges:
                institution = colleges[0]
            dob = f"{2004 + idx % 3}-{(idx % 12) + 1:02d}-{15 + idx % 10:02d}" if is_student else f"{1982 + (idx * 5) % 20}-{(idx % 12) + 1:02d}-{(idx * 3) % 27 + 1:02d}"
            guardian_contact = f"+91981110{idx:04d}" if is_student else None
            payload: dict[str, Any] = {
                "role": "volunteer",
                "full_name": name,
                "email": account.email,
                "password": PASSWORD,
                "preferred_language": "hi" if idx % 5 == 0 else "en",
                "phone": account.phone,
                "volunteer_type": vtype,
                "date_of_birth": dob,
                "city": "New Delhi",
                "languages": ["en", "hi"] if idx % 3 else ["en", "hi", "pa"],
            }
            if is_student:
                payload["institution_id"] = institution["id"]
                payload["guardian_consent"] = True
                payload["guardian_contact"] = guardian_contact
            self.ensure_login(account, payload)
            self.verify_account(
                account,
                role="volunteer",
                doc_type="college_id" if is_student else "aadhaar",
                guardian_consent=is_student,
                guardian_contact=guardian_contact,
            )
            pending_verification = idx in PENDING_VERIFICATION_VOLUNTEERS
            if not pending_verification:
                self.approve_verification(account, "Documents verified.")
                self.setup_volunteer_profile(account, idx, is_student)
            self.volunteers[idx] = account
            tag = "pending verification" if pending_verification else ("student" if is_student else "adult")
            print(f"  volunteer {idx:02d} {name:<20} {account.email}  [{tag}]")

    def setup_volunteer_profile(self, account: Account, idx: int, is_student: bool) -> None:
        area = account.area
        jitter_lat = ((idx % 7) - 3) * 0.0025
        jitter_lng = ((idx % 5) - 2) * 0.0025
        preferred = [slug for slug in self.categories if slug not in ("medical_emergency", "other") and (idx + len(slug)) % 3 == 0][:4]
        profile_body: dict[str, Any] = {
            "is_available": True,
            "service_radius_km": [5.0, 8.0, 10.0, 12.0, 15.0][idx % 5],
            "city": "New Delhi",
            "languages": ["en", "hi"] if idx % 4 else ["en", "hi", "pa"],
            "preferred_category_slugs": preferred,
        }
        if not is_student:
            profile_body["sos_opt_in"] = idx % 6 != 0  # most adults opt in
            profile_body["leaderboard_opt_in"] = idx % 5 != 0
        self.call("PATCH", "/volunteer/profile", token=account.access, json=profile_body)
        self.call(
            "PUT",
            "/volunteer/location",
            token=account.access,
            json={"latitude": round(area["lat"] + jitter_lat, 5), "longitude": round(area["lng"] + jitter_lng, 5)},
        )
        self.call(
            "PUT",
            "/volunteer/availability",
            token=account.access,
            json={"slots": [{"weekday": d, "start_time": "09:00", "end_time": "18:00"} for d in range(0, 6)]},
        )
        # Qualifications (approved ones first).
        for qtype, title, issuer in QUALIFICATIONS.get(idx, []):
            q = self.call_or_none(
                "POST",
                "/volunteer/qualifications",
                token=account.access,
                json={"qualification_type": qtype, "title": title, "issuing_body": issuer},
            )
            if not q:
                continue
            if idx in PENDING_QUALIFICATION_VOLUNTEERS and qtype == "electrical_safety":
                continue  # leave one pending for the admin console
            self.call_or_none(
                "POST",
                f"/admin/qualifications/{q['id']}/review",
                token=self.admin.access,
                json={"decision": "approve", "note": "Certificate verified."},
            )
        # Skills the volunteer may hold (approved qualifications only).
        codes = self._volunteer_skills(idx)
        # Drop skills that require a qualification we did not get approved.
        profile = self.call("GET", "/volunteer/profile", token=account.access)
        approved = set(profile.get("approved_qualifications") or [])
        valid_codes = []
        for code in codes:
            skill = self.skills[code]
            if skill["requires_qualification"] and code not in approved:
                continue
            valid_codes.append(code)
        res = self.call_or_none("PUT", "/volunteer/skills", token=account.access, json={"skill_codes": valid_codes})
        if not res:
            # Retry with guaranteed non-qualified skills.
            self.call("PUT", "/volunteer/skills", token=account.access, json={"skill_codes": ["household_chores", "companionship"]})

    def seed_trusted_contacts(self) -> None:
        contacts = {
            1: [("Sunita Sharma", "+919811100001", "Mother"), ("Rakesh Sharma", "+919811100002", "Neighbour")],
            2: [("Priya Iyer", "+919811100003", "Daughter")],
            5: [("Anil Nair", "+919811100004", "Son")],
            9: [("Zoya Begum", "+919811100005", "Sister")],
            11: [("Mohan Lal", "+919811100006", "Caretaker")],
        }
        for idx, items in contacts.items():
            account = self.citizens[idx]
            existing = self.call("GET", "/trusted-contacts", token=account.access)
            existing_names = {c["name"] for c in existing}
            for name, phone, rel in items:
                if name in existing_names:
                    continue
                self.call(
                    "POST",
                    "/trusted-contacts",
                    token=account.access,
                    json={"name": name, "phone": phone, "relationship_label": rel, "notify_on_sos": True},
                )
                self.bump(self.created, "trusted_contacts")

    # ── requests helper ───────────────────────────────────────────────
    def my_requests(self, account: Account) -> list[dict[str, Any]]:
        return self.call("GET", "/requests", token=account.access, params={"page_size": 100})["items"]

    def find_request(self, account: Account, title: str) -> dict[str, Any] | None:
        return next((r for r in self.my_requests(account) if r["title"] == title), None)

    def create_request(
        self,
        citizen_idx: int,
        *,
        title: str,
        description: str,
        category_slug: str,
        subcategory: str | None = None,
        urgency: str = "normal",
        area_name: str | None = None,
        scheduled_in_hours: int | None = None,
        instructions: str | None = None,
    ) -> dict[str, Any] | None:
        account = self.citizens[citizen_idx]
        existing = self.find_request(account, title)
        if existing:
            self.bump(self.skipped, "requests")
            return existing
        area = next((a for a in AREAS if a["name"] == area_name), account.area)
        body: dict[str, Any] = {
            "title": title,
            "description": description,
            "category_slug": category_slug,
            "subcategory": subcategory,
            "urgency": urgency,
            "when_needed": "scheduled" if scheduled_in_hours else "immediate",
            "location": {
                "latitude": area["lat"],
                "longitude": area["lng"],
                "address_line": area["address"],
                "landmark": area["landmark"],
                "area_label": area["name"],
                "city": "New Delhi",
                "state": "Delhi",
            },
            "submit": True,
        }
        if scheduled_in_hours:
            body["scheduled_for"] = _iso(_now() + timedelta(hours=scheduled_in_hours))
        if instructions:
            body["additional_instructions"] = instructions
        created = self.call("POST", "/requests", token=account.access, json=body)
        self.bump(self.created, "requests")
        return created

    def volunteer_task_for_request(self, account: Account, request_id: str) -> dict[str, Any] | None:
        tasks = self.call("GET", "/volunteer/tasks", token=account.access, params={"page_size": 100})
        items = tasks["items"] if isinstance(tasks, dict) else tasks
        return next((t for t in items if t["request_id"] == request_id), None)

    def offer(self, volunteer_idx: int, request_id: str, message: str) -> dict[str, Any] | None:
        account = self.volunteers[volunteer_idx]
        try:
            offer = self.call(
                "POST",
                f"/volunteer/requests/{request_id}/offers",
                token=account.access,
                json={"message": message},
            )
            self.bump(self.created, "offers")
            return offer
        except ApiError as exc:
            if exc.status == 409:
                self.bump(self.skipped, "offers")
                return None
            print(f"  ! offer by volunteer{volunteer_idx:02d} on {request_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return None

    def select(self, citizen_idx: int, request_id: str, offer_id: str) -> bool:
        try:
            self.call("POST", f"/requests/{request_id}/select-volunteer", token=self.citizens[citizen_idx].access, json={"offer_id": offer_id})
            return True
        except ApiError as exc:
            print(f"  ! select on {request_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return False

    def start_task(self, volunteer_idx: int, assignment_id: str) -> bool:
        try:
            self.call("POST", f"/volunteer/tasks/{assignment_id}/start", token=self.volunteers[volunteer_idx].access)
            return True
        except ApiError as exc:
            print(f"  ! start {assignment_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return False

    def upload_proof(self, volunteer_idx: int, assignment_id: str, caption: str) -> bool:
        account = self.volunteers[volunteer_idx]
        try:
            ticket = self.call(
                "POST",
                f"/volunteer/tasks/{assignment_id}/proofs/upload-url",
                token=account.access,
                json={"content_type": "image/png", "filename": f"proof-{assignment_id[:6]}.png", "size_bytes": len(PNG_BYTES), "caption": caption},
            )
            put = self.http.put(ticket["upload_url"], data=PNG_BYTES, headers=ticket["headers"], timeout=30)
            if put.status_code not in (200, 201):
                raise ApiError("PUT", "proof upload_url", put.status_code, put.text[:300])
            self.call("POST", f"/volunteer/tasks/{assignment_id}/proofs/{ticket['proof_id']}/complete", token=account.access)
            self.bump(self.created, "proofs")
            return True
        except ApiError as exc:
            print(f"  ! proof for {assignment_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return False

    def finish_task(self, volunteer_idx: int, assignment_id: str, note: str) -> bool:
        try:
            self.call("POST", f"/volunteer/tasks/{assignment_id}/finish", token=self.volunteers[volunteer_idx].access, json={"note": note})
            return True
        except ApiError as exc:
            print(f"  ! finish {assignment_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return False

    def confirm_completion(self, citizen_idx: int, request_id: str) -> bool:
        try:
            self.call("POST", f"/requests/{request_id}/confirm-completion", token=self.citizens[citizen_idx].access)
            return True
        except ApiError as exc:
            print(f"  ! confirm {request_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return False

    def feedback(self, citizen_idx: int, request_id: str, rating: int, comment: str, safety_flag: bool = False) -> bool:
        try:
            self.call(
                "POST",
                f"/requests/{request_id}/feedback",
                token=self.citizens[citizen_idx].access,
                json={"rating": rating, "comment": comment, "safety_issue_flag": safety_flag},
            )
            self.bump(self.created, "feedback")
            return True
        except ApiError as exc:
            print(f"  ! feedback {request_id[:8]} failed ({exc.status}): {str(exc.payload)[:240]}")
            return False

    def complete_task_flow(
        self,
        *,
        citizen_idx: int,
        volunteer_idx: int,
        title: str,
        description: str,
        category_slug: str,
        subcategory: str,
        urgency: str,
        offer_message: str,
        finish_note: str,
        proof_caption: str,
        rating: int,
        comment: str,
    ) -> dict[str, Any] | None:
        request = self.create_request(
            citizen_idx,
            title=title,
            description=description,
            category_slug=category_slug,
            subcategory=subcategory,
            urgency=urgency,
        )
        assert request is not None
        if request["status"] == "completed":
            return request
        if request["status"] not in ("open", "offers_received"):
            return request
        offer = self.offer(volunteer_idx, request["id"], offer_message)
        if offer is None:
            existing_offers = self.call("GET", f"/requests/{request['id']}/offers", token=self.citizens[citizen_idx].access, params={"page_size": 50})
            items = existing_offers["items"] if isinstance(existing_offers, dict) else existing_offers
            offer = next((o for o in items if o["volunteer_id"] == self.volunteers[volunteer_idx].user_id), None)
        if offer is None or request["status"] not in ("open", "offers_received"):
            return request
        if request["status"] in ("open", "offers_received"):
            if not self.select(citizen_idx, request["id"], offer["id"]):
                return request
        task = self.volunteer_task_for_request(self.volunteers[volunteer_idx], request["id"])
        if task is None:
            print(f"  ! no assignment found for {title}")
            return request
        task_id = task["id"]
        if task["status"] == "assigned":
            self.start_task(volunteer_idx, task_id)
            task = self.call("GET", f"/volunteer/tasks/{task_id}", token=self.volunteers[volunteer_idx].access)
        if task["status"] == "in_progress":
            self.upload_proof(volunteer_idx, task_id, proof_caption)
            self.finish_task(volunteer_idx, task_id, finish_note)
        detail = self.call("GET", f"/requests/{request['id']}", token=self.citizens[citizen_idx].access)
        if detail["status"] == "awaiting_completion_confirmation":
            self.confirm_completion(citizen_idx, request["id"])
            self.feedback(citizen_idx, request["id"], rating, comment)
        return self.call("GET", f"/requests/{request['id']}", token=self.citizens[citizen_idx].access)

    # ── activity ──────────────────────────────────────────────────────
    def seed_activity(self) -> None:
        print("  completing past tasks ...")
        self.complete_task_flow(
            citizen_idx=1, volunteer_idx=1,
            title="Carry grocery bags up to third floor",
            description="Monthly groceries are at the gate and I need help carrying four bags up to my third-floor flat. No lift in the building.",
            category_slug="grocery_household", subcategory="grocery_pickup", urgency="normal",
            offer_message="I can come by this evening and help carry everything up.",
            finish_note="All four bags carried to the kitchen counter.", proof_caption="Grocery bags kept on the kitchen counter",
            rating=5, comment="Arjun carried the bags upstairs and even helped unpack them. Very kind.",
        )
        self.complete_task_flow(
            citizen_idx=2, volunteer_idx=2,
            title="Companionship visit for my mother",
            description="My mother is 78 and spends most days alone. I would like someone to sit with her for an hour, chat and remind her about her evening medicine.",
            category_slug="elderly_assistance", subcategory="companionship", urgency="normal",
            offer_message="I visit nearby seniors every week and would be glad to help.",
            finish_note="Spent an hour chatting and reminded aunty about her evening tablet.", proof_caption="Evening tea and medicine box in the living room",
            rating=4, comment="Punctual and patient with my mother.",
        )
        self.complete_task_flow(
            citizen_idx=3, volunteer_idx=3,
            title="Help filling an online pension form",
            description="I need help submitting a life certificate form on the pension portal. I have the pension number and Aadhaar linked to my phone.",
            category_slug="digital_literacy", subcategory="online_forms", urgency="normal",
            offer_message="Happy to help with government portals. I will bring my laptop.",
            finish_note="Life certificate submitted online and acknowledgement saved.", proof_caption="Submission acknowledgement number",
            rating=5, comment="Explained every step and wrote down the acknowledgement number for me.",
        )
        self.complete_task_flow(
            citizen_idx=4, volunteer_idx=1,
            title="Maths tuition for Class 8 student",
            description="My son is struggling with fractions and algebra. We need an hour of patient tutoring twice this week before his school test.",
            category_slug="educational_support", subcategory="tutoring", urgency="normal",
            offer_message="I tutor maths on weekends. I can start with fractions this week.",
            finish_note="Covered fractions and two algebra worksheet sets.", proof_caption="Solved worksheets on the study table",
            rating=5, comment="My son finally understood fractions. Very patient teacher.",
        )
        self.complete_task_flow(
            citizen_idx=5, volunteer_idx=5,
            title="Read aloud paperwork to my father",
            description="My father has low vision and needs help reading a bank letter and filling two forms. Everything is at home in Golf Links.",
            category_slug="accessibility_assistance", subcategory="reading_assistance", urgency="normal",
            offer_message="I can read the documents aloud and help with the forms carefully.",
            finish_note="Read the bank letter aloud and filled both forms as dictated.", proof_caption="Completed bank forms on the dining table",
            rating=5, comment="Sana was calm, respectful and double-checked every detail.",
        )
        self.complete_task_flow(
            citizen_idx=6, volunteer_idx=2,
            title="Walk with me to the evening clinic",
            description="I have a follow-up appointment at the neighbourhood clinic and do not want to walk back alone after dark.",
            category_slug="safe_accompaniment", subcategory="night_walk", urgency="high",
            offer_message="I can walk with you to the clinic and back.",
            finish_note="Accompanied to the clinic and walked back home safely.", proof_caption="Clinic appointment slip",
            rating=5, comment="Meera waited through the whole appointment and walked me home. Felt safe.",
        )

        print("  creating open and in-progress requests ...")
        # R7 - in progress, later disputed
        r7 = self.create_request(
            7, title="Help moving a sofa to the second floor",
            description="We are shifting a two-seater sofa within the same building. Need two people for twenty minutes; the stairs are wide.",
            category_slug="daily_assistance", subcategory="household_chores", urgency="normal", area_name="Defence Colony",
        )
        # R8 - awaiting confirmation
        r8 = self.create_request(
            8, title="Assemble a new study chair",
            description="I have a boxed study chair with simple screws and an Allen key. I need someone to assemble it before my daughter's exam week.",
            category_slug="daily_assistance", subcategory="household_chores", urgency="normal", area_name="Lajpat Nagar",
        )
        # R9 - assigned not started
        r9 = self.create_request(
            9, title="Accompany me to the bank branch",
            description="I need to visit the bank branch near Lodhi Colony for a KYC update and would like someone to accompany me in the queue.",
            category_slug="safe_accompaniment", subcategory="appointment_accompaniment", urgency="low", area_name="Lodhi Colony",
        )
        # Open requests (some with offers)
        r10 = self.create_request(
            10, title="Pick up medicines and milk from the chemist",
            description="Please collect a prescription from the chemist near Nizamuddin West and bring it home with two packets of milk.",
            category_slug="grocery_household", subcategory="grocery_pickup", urgency="normal", area_name="Nizamuddin West",
            instructions="The prescription is with the chemist under my name.",
        )
        r11 = self.create_request(
            11, title="Help my grandmother attend a video call",
            description="My grandmother needs help setting up a video call with her sister every Sunday evening. She uses a simple smartphone.",
            category_slug="digital_literacy", subcategory="smartphone_basics", urgency="normal", area_name="Lodhi Colony",
        )
        r12 = self.create_request(
            12, title="Read a doctor's prescription to me",
            description="I receive regular prescriptions that are written in English. I need someone to read the dosage aloud to me.",
            category_slug="accessibility_assistance", subcategory="reading_assistance", urgency="low", area_name="Golf Links",
        )
        r13 = self.create_request(
            13, title="Guidance to reach the passport office",
            description="I have an appointment at the passport office and I am nervous about the metro route and which gate to use. Need someone to guide me.",
            category_slug="navigation_travel", subcategory="local_guide", urgency="normal", area_name="Khan Market",
        )
        r14 = self.create_request(
            14, title="Pick up a pre-booked grocery order",
            description="My grocery order is paid for at a store in Lajpat Nagar Central Market. Please collect it and drop it at my gate.",
            category_slug="grocery_household", subcategory="grocery_pickup", urgency="normal", area_name="Lajpat Nagar",
        )
        r15 = self.create_request(
            15, title="Help filing a water bill payment online",
            description="I have the water bill number but I am not comfortable paying online. Need someone to sit with me and complete the payment.",
            category_slug="digital_literacy", subcategory="online_forms", urgency="low", area_name="Sundar Nagar",
        )
        r16 = self.create_request(
            2, title="Small shelf repair in the kitchen",
            description="A kitchen shelf has come loose and keeps tilting. I need a simple tightening or new bracket. Not an emergency.",
            category_slug="other", subcategory="other", urgency="low", area_name="Jor Bagh",
        )

        # R7: volunteer 4 -> select -> start -> dispute by citizen 7
        if r7 and r7["status"] in ("open", "offers_received"):
            o = self.offer(4, r7["id"], "I can help move the sofa today after 5 pm.")
            if o and self.select(7, r7["id"], o["id"]):
                task = self.volunteer_task_for_request(self.volunteers[4], r7["id"])
                if task and task["status"] == "assigned":
                    self.start_task(4, task["id"])
                if task:
                    existing = self.call("GET", "/disputes/me", token=self.citizens[7].access)
                    if not any(d["request_id"] == r7["id"] for d in existing):
                        res = self.call_or_none(
                            "POST",
                            f"/requests/{r7['id']}/dispute",
                            token=self.citizens[7].access,
                            json={"reason": "The volunteer has not arrived and is not responding to messages. I need help rescheduling."},
                        )
                        if res:
                            self.bump(self.created, "disputes")

        # R8: volunteer 6 -> select -> start -> proof -> finish (awaiting citizen confirmation)
        if r8 and r8["status"] in ("open", "offers_received"):
            o = self.offer(6, r8["id"], "I have an Allen key set and can assemble the chair this afternoon.")
            if o and self.select(8, r8["id"], o["id"]):
                task = self.volunteer_task_for_request(self.volunteers[6], r8["id"])
                if task and task["status"] == "assigned":
                    self.start_task(6, task["id"])
                    task = self.call("GET", f"/volunteer/tasks/{task['id']}", token=self.volunteers[6].access)
                if task and task["status"] == "in_progress":
                    self.upload_proof(6, task["id"], "Assembled study chair placed next to the window")
                    self.finish_task(6, task["id"], "Chair assembled, tightened and tested. All packaging cleared.")

        # R9: volunteer 2 -> select (assigned, not started)
        if r9 and r9["status"] in ("open", "offers_received"):
            o = self.offer(2, r9["id"], "I can accompany you to the bank branch tomorrow morning.")
            if o:
                self.select(9, r9["id"], o["id"])

        # Pending offers on open requests
        if r10 and r10["status"] in ("open", "offers_received"):
            self.offer(1, r10["id"], "I am going to the chemist this evening and can collect the medicines.")
            self.offer(7, r10["id"], "I can bring the medicines and milk on my way home from work.")
            self.offer(4, r10["id"], "Free after 6 pm, can drop them at your door.")
        if r11 and r11["status"] in ("open", "offers_received"):
            self.offer(3, r11["id"], "I can set up the video call and teach her the two-tap method.")
            self.offer(8, r11["id"], "Happy to help with smartphones; I am nearby.")
        if r12 and r12["status"] in ("open", "offers_received"):
            self.offer(5, r12["id"], "I can read it aloud slowly and write the timings in large letters.")
            self.offer(2, r12["id"], "I can visit in the morning and explain the prescription.")
        if r14 and r14["status"] in ("open", "offers_received"):
            self.offer(8, r14["id"], "I pass that market daily and can drop the bags at your gate.")
        # r13, r15, r16 left open with no offers

        # Cancelled request
        cancelled = self.create_request(
            3, title="Need someone to water plants for a week",
            description="I am travelling and need someone to water the balcony plants for a week. I have now made another arrangement.",
            category_slug="other", subcategory="other", urgency="low", area_name="Khan Market",
        )
        if cancelled and cancelled["status"] in ("open", "offers_received"):
            self.call_or_none(
                "POST",
                f"/requests/{cancelled['id']}/cancel",
                token=self.citizens[3].access,
                json={"reason": "Found another arrangement."},
            )
            self.bump(self.created, "cancelled_requests")

    def seed_sos(self) -> None:
        print("  creating SOS events ...")
        existing = self.call("GET", "/sos/me", token=self.citizens[1].access)
        area = self.citizens[1].area
        # 1. A resolved SOS: create -> acknowledge (volunteer 2) -> escalate -> resolve (admin)
        resolved_sos: dict[str, Any] | None = next((s for s in existing if s["category"] == "medical"), None)
        if resolved_sos is None:
            resolved_sos = self.call(
                "POST",
                "/sos",
                token=self.citizens[1].access,
                json={
                    "category": "medical",
                    "description": "Father is breathless and pale. Need urgent help while I call 112.",
                    "latitude": area["lat"],
                    "longitude": area["lng"],
                    "address_text": area["address"],
                    "consent_given": True,
                },
            )
            self.bump(self.created, "sos")
        sos_id = resolved_sos["id"]
        if resolved_sos["status"] in ("alerting",):
            # Find a volunteer recipient among our seeded adult volunteers (2, 1, 12, 15 ...) and acknowledge.
            volunteer_order = [2, 1, 12, 15, 9, 5, 3]
            for vidx in volunteer_order:
                alerts = self.call("GET", "/volunteer/sos/alerts", token=self.volunteers[vidx].access, params={"limit": 20})
                alert = next((a for a in alerts if a["sos_event_id"] == sos_id), None)
                if alert is not None:
                    res = self.call_or_none("POST", f"/sos/recipients/{alert['recipient_id']}/acknowledge", token=self.volunteers[vidx].access)
                    if res:
                        self.bump(self.created, "sos_acknowledgements")
                        break
        current = self.call("GET", f"/sos/{sos_id}", token=self.citizens[1].access)
        if current["status"] in ("alerting", "acknowledged"):
            if not current.get("authorities_notified"):
                self.call_or_none(
                    "POST",
                    f"/admin/sos/{sos_id}/escalate",
                    token=self.admin.access,
                    json={"note": "Called 112 on behalf of the citizen; ambulance dispatched.", "authorities_notified": True},
                )
                self.bump(self.created, "sos_escalations")
            if current["status"] != "resolved":
                self.call_or_none(
                    "POST",
                    f"/admin/sos/{sos_id}/resolve",
                    token=self.admin.access,
                    json={"outcome_note": "Citizen's father taken to hospital; a neighbour accompanied them."},
                )
                self.bump(self.created, "sos_resolutions")

        # 2. A cancelled SOS from citizen 4 (personal safety, false alarm)
        existing4 = self.call("GET", "/sos/me", token=self.citizens[4].access)
        if not any(s["category"] == "personal_safety" for s in existing4):
            area4 = self.citizens[4].area
            sos2 = self.call_or_none(
                "POST",
                "/sos",
                token=self.citizens[4].access,
                json={
                    "category": "personal_safety",
                    "description": "Someone is following me near the market. I am walking towards the main road.",
                    "latitude": area4["lat"],
                    "longitude": area4["lng"],
                    "address_text": area4["address"],
                    "consent_given": True,
                },
            )
            if sos2:
                self.call_or_none("POST", f"/sos/{sos2['id']}/cancel", token=self.citizens[4].access)
                self.bump(self.created, "sos_cancelled")

    def seed_moderation(self) -> None:
        print("  creating safety reports ...")
        # Resolve any pending from a previous aborted run first handled by statuses.
        existing = self.call("GET", "/admin/safety-reports", token=self.admin.access, params={"page_size": 100})["items"]
        by_cat = {(r["category"], r["description"][:40]): r for r in existing}

        open_report_desc = "A caller claiming to be from HelpX asked for the OTP I received after I posted my request."
        resolved_report_desc = "Volunteer asked for extra cash after completing the delivery, contrary to the HelpX rules."
        if not any(r["description"].startswith(open_report_desc[:40]) for r in existing):
            res = self.call_or_none(
                "POST",
                "/safety/reports",
                token=self.citizens[3].access,
                json={"category": "fraud", "description": open_report_desc, "severity": "high"},
            )
            if res:
                self.bump(self.created, "safety_reports")
        resolved = next((r for r in existing if r["description"].startswith(resolved_report_desc[:40])), None)
        if resolved is None:
            res = self.call_or_none(
                "POST",
                "/safety/reports",
                token=self.citizens[5].access,
                json={"category": "other", "description": resolved_report_desc, "severity": "medium"},
            )
            if res:
                resolved = res
                self.bump(self.created, "safety_reports")
        if resolved and resolved["status"] not in ("resolved", "dismissed"):
            self.call_or_none(
                "POST",
                f"/admin/safety-reports/{resolved['id']}/resolve",
                token=self.admin.access,
                json={
                    "status": "resolved",
                    "resolution_note": "Reminded the volunteer of the no-payment policy and recorded a warning on the account.",
                    "suspend_reported_account": False,
                },
            )
            self.bump(self.created, "safety_reports_resolved")

    def summary(self) -> None:
        dash = self.call("GET", "/admin/dashboard", token=self.admin.access)
        accounts = self.call("GET", "/admin/accounts", token=self.admin.access, params={"page_size": 1})["total"]
        print("\nSeed summary")
        for key, value in self.created.items():
            print(f"  created {key}: {value}")
        for key, value in self.skipped.items():
            print(f"  skipped existing {key}: {value}")
        print(
            f"\nDatabase now has {accounts} accounts | citizens={dash['total_citizens']} volunteers={dash['total_volunteers']} "
            f"(approved={dash['approved_volunteers']}) pending_verifications={dash['pending_verifications']}"
        )
        print(
            f"requests open={dash['open_requests']} active_assignments={dash['active_assignments']} completed={dash['completed_tasks']} "
            f"| sos active={dash['sos_events_active']} total={dash['sos_events_total']} | safety_open={dash['safety_reports_open']} "
            f"| disputes_open={dash['disputes_open']} | pending_qualifications={dash['pending_qualifications']} | points_awarded={dash['points_awarded_total']}"
        )
        print(
            "\nLogin credentials (all password: helpx-demo-123)\n"
            "  admins:     admin@helpx.org, ops@helpx.org, safety@helpx.org\n"
            "  citizens:   citizen01@helpx.dev .. citizen15@helpx.dev\n"
            "  volunteers: volunteer01@helpx.dev .. volunteer31@helpx.dev\n"
            "              (01-25 adults, 26-29 verified students, 30-31 pending verification)"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed HelpX dev dataset through the HTTP API")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    args = parser.parse_args()

    seeder = Seeder(args.base_url)
    health = args.base_url.rsplit("/api/", 1)[0].rstrip("/")
    try:
        r = requests.get(f"{health}/health", timeout=5)
        r.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        print(f"Cannot reach {health}/health: {exc}\nStart the API first (see README).")
        return 2

    seeder.setup_admin()
    seeder.load_reference()
    seeder.seed_admins_check()
    print("Seeding citizens ...")
    seeder.seed_citizens()
    print("Seeding volunteers ...")
    seeder.seed_volunteers()
    print("Seeding trusted contacts ...")
    seeder.seed_trusted_contacts()
    print("Seeding activity ...")
    seeder.seed_activity()
    seeder.seed_sos()
    seeder.seed_moderation()
    seeder.summary()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ApiError as exc:
        print(f"\nSeed aborted: {exc}")
        sys.exit(1)

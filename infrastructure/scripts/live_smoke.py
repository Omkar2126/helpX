#!/usr/bin/env python3
"""Live smoke verification for the HelpX backend inside the Compose network.

Usage (from the infrastructure directory, with the stack running):
    Get-Content -Raw scripts/live_smoke.py | docker compose exec -T api python -

This exercises the real MySQL 8.4, MinIO S3 storage (including SSE-S3
enforcement), ClamAV and in-process rate limiter services. It does NOT perform
live LLM classification (see scripts/live_llm_check.py to run the API against a
configured OpenAI-compatible provider such as the optional local Ollama
profile).

Expo Push is called for real by the outbox worker using a dummy Expo token:
the network path and error-ticket handling are verified, but real device
delivery cannot be proven without a real Expo project/device token. No SMS
gateway is integrated, so the trusted-contact outbox row is verified as
completed without delivery (explicit skip, nothing claimed as sent).

Requires the live stack to be up (from infrastructure/):
    docker compose --profile scanner up --build -d
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pymysql
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

BASE = os.environ.get("LIVE_BASE_URL", "http://127.0.0.1:8000")
API = "/api/v1"
ADMIN_EMAIL = os.environ.get("LIVE_ADMIN_EMAIL", "live-admin@example.org")
ADMIN_PASSWORD = os.environ.get("LIVE_ADMIN_PASSWORD", "LiveAdminPass!2345")
PASSWORD = "LiveSmoke!2026"

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
    b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
EICAR_BYTES = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"

RESULTS: list[str] = []


def step(name: str, detail: str = "") -> None:
    line = f"[PASS] {name}" + (f" :: {detail}" if detail else "")
    RESULTS.append(line)
    print(line, flush=True)


def expect(response: httpx.Response, status: int) -> httpx.Response:
    assert response.status_code == status, (
        f"{response.request.method} {response.request.url} -> {response.status_code} "
        f"(expected {status}): {response.text[:900]}"
    )
    return response


def err_code(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["code"])
    except Exception:
        return ""


class Api:
    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def call(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        status: int | None = None,
        **kwargs,
    ) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}) or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = self.client.request(method, f"{API}{path}", headers=headers, **kwargs)
        if status is not None:
            expect(response, status)
        return response


def register(api: Api, email: str, role: str, full_name: str, extra: dict) -> dict:
    body = {
        "role": role,
        "full_name": full_name,
        "preferred_language": "en",
        "email": email,
        "password": PASSWORD,
        **extra,
    }
    data = api.call("POST", "/auth/register", json=body, status=201).json()
    tokens = data["tokens"]
    assert tokens and tokens["refresh_token"] and tokens["access_token"]
    return {
        "id": data["account"]["id"],
        "email": email,
        "token": tokens["access_token"],
        "refresh": tokens["refresh_token"],
    }


def login(api: Api, email: str, password: str = PASSWORD) -> dict:
    return api.call(
        "POST", "/auth/login", json={"email": email, "password": password}, status=200
    ).json()


def mysql_connect(autocommit: bool = False) -> pymysql.connections.Connection:
    from app.core.config import get_settings

    url = make_url(get_settings().DATABASE_URL)
    return pymysql.connect(
        host=url.host or "db",
        port=int(url.port or 3306),
        user=url.username,
        password=url.password,
        database=url.database,
        charset="utf8mb4",
        autocommit=autocommit,
    )


def verify_and_approve(api: Api, account: dict, admin_token: str, label: str) -> dict:
    from app.core.config import get_settings

    verification = api.call(
        "POST", "/verifications/me", token=account["token"],
        json={"document_type": "id_card"}, status=201,
    ).json()
    vid = verification["id"]
    ticket = api.call(
        "POST", f"/verifications/{vid}/documents/upload-url", token=account["token"],
        json={
            "document_type": "id_card",
            "filename": "id.png",
            "content_type": "image/png",
            "size_bytes": len(PNG_BYTES),
        },
        status=201,
    ).json()
    assert ticket["upload_url"].startswith("http://minio:9000/"), ticket["upload_url"]
    put = api.client.put(
        ticket["upload_url"],
        content=PNG_BYTES,
        headers={**ticket["headers"], "Content-Type": "image/png"},
    )
    expect(put, 200)
    actual_sse = get_settings().S3_SERVER_SIDE_ENCRYPTION
    if actual_sse:
        assert {k.lower(): v for k, v in ticket["headers"].items()}.get(
            "x-amz-server-side-encryption"
        ) == actual_sse, ticket["headers"]
    # Private bucket: the same object URL without the signature must be denied.
    unsigned = api.client.get(ticket["upload_url"].split("?")[0])
    assert unsigned.status_code in (403, 404), (
        f"unsigned object access returned {unsigned.status_code}"
    )
    document = api.call(
        "POST", f"/verifications/documents/{ticket['document_id']}/complete",
        token=account["token"], status=200,
    ).json()
    assert document["scan_status"] == "clean", document
    assert "OK" in (document["scan_details"] or "").upper(), document
    submitted = api.call(
        "POST", f"/verifications/{vid}/submit", token=account["token"], status=200
    ).json()
    assert submitted["status"] not in ("draft", "approved", "rejected"), submitted["status"]
    decided = api.call(
        "POST", f"/admin/verifications/{vid}/decision", token=admin_token,
        json={"decision": "approve", "reason": None}, status=200,
    ).json()
    assert decided["status"] == "approved", decided
    download = api.call(
        "GET", f"/admin/verifications/{vid}/documents/{ticket['document_id']}/download-url",
        token=admin_token, status=200,
    ).json()
    got = api.client.get(download["url"])
    expect(got, 200)
    assert got.content == PNG_BYTES, "downloaded document bytes differ from upload"
    me = api.call("GET", "/auth/me", token=account["token"], status=200).json()
    assert me["verification"]["status"] == "approved"
    assert me["permissions"]["is_verified"] is True
    step(
        f"S3 verification + ClamAV clean + admin approval ({label})",
        f"scan={document['scan_status']} ({document['scan_details']}); "
        f"volunteer_code={((me.get('volunteer_profile') or {}).get('volunteer_code'))}",
    )
    return me


def run() -> None:
    from app.db.session import get_session_factory
    from app.models.enums import OutboxStatus
    from app.models.notifications import Notification, NotificationDelivery, OutboxMessage, PushDevice
    from app.models.sos import SosAlertRecipient

    suffix = time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6]
    with httpx.Client(base_url=BASE, timeout=45.0) as client:
        api = Api(client)

        # ── 1. Health and OpenAPI ────────────────────────────────
        health = client.get("/health")
        expect(health, 200)
        health_body = health.json()
        assert health_body["status"] == "ok", health_body
        ready = client.get("/health/ready")
        expect(ready, 200)
        ready_body = ready.json()
        assert ready_body["status"] == "ready" and ready_body["database"] == "ok", ready_body
        spec = client.get("/openapi.json")
        expect(spec, 200)
        spec_body = spec.json()
        methods = {"get", "post", "put", "patch", "delete"}
        operations = sum(
            1 for path in spec_body["paths"].values() for method in path if method in methods
        )
        assert operations >= 120, operations
        step(
            "API health and OpenAPI",
            f"/health ok; /health/ready={ready_body['status']}; "
            f"{len(spec_body['paths'])} paths, {operations} REST operations",
        )

        # ── 2. Admin bootstrap and login ────────────────────────
        login_resp = client.post(
            f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
        )
        if login_resp.status_code != 200:
            subprocess.run(
                [
                    sys.executable, "-m", "app.cli", "create-admin",
                    "--email", ADMIN_EMAIL, "--password", ADMIN_PASSWORD, "--name", "Live Admin",
                ],
                capture_output=True, text=True, check=False,
            )
            login_resp = client.post(
                f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
            )
        expect(login_resp, 200)
        admin = login_resp.json()
        admin_token = admin["access_token"]
        step("Admin email/password login", f"token_type={admin['token_type']} expires_in={admin['expires_in']}")

        # ── 3. Password auth: register, refresh rotation/reuse, logout ──
        citizen = register(
            api, f"live-cit-{suffix}@example.com", "citizen", "Live Smoke Citizen",
            {
                "date_of_birth": "1990-05-10",
                "city": "New Delhi",
                "state": "Delhi",
                "locality": "Central Delhi",
            },
        )
        original_access, refresh1 = citizen["token"], citizen["refresh"]
        rotated = api.call(
            "POST", "/auth/refresh", json={"refresh_token": refresh1}, status=200
        ).json()
        assert rotated["refresh_token"] != refresh1 and rotated["access_token"] != original_access
        reused = api.call("POST", "/auth/refresh", json={"refresh_token": refresh1})
        assert reused.status_code == 401 and err_code(reused) == "REFRESH_TOKEN_REUSED", reused.text
        revoked_me = api.call("GET", "/auth/me", token=original_access)
        assert revoked_me.status_code == 401, revoked_me.text
        successor = api.call("POST", "/auth/refresh", json={"refresh_token": rotated["refresh_token"]})
        assert successor.status_code == 401 and err_code(successor) == "INVALID_REFRESH_TOKEN", successor.text
        fresh_citizen = login(api, citizen["email"])
        citizen["token"] = fresh_citizen["access_token"]
        citizen["refresh"] = fresh_citizen["refresh_token"]
        step(
            "Password auth: register, rotating refresh reuse detection and session revocation",
            "reuse -> 401 REFRESH_TOKEN_REUSED; successor refresh invalidated",
        )

        volunteer1 = register(
            api, f"live-vol1-{suffix}@example.com", "volunteer", "Live Volunteer One",
            {
                "volunteer_type": "adult",
                "date_of_birth": "1992-03-04",
                "city": "New Delhi",
                "languages": ["en", "hi"],
            },
        )
        volunteer2 = register(
            api, f"live-vol2-{suffix}@example.com", "volunteer", "Live Volunteer Two",
            {
                "volunteer_type": "adult",
                "date_of_birth": "1991-08-12",
                "city": "New Delhi",
                "languages": ["en", "hi"],
            },
        )
        # Logout revokes every session (access + refresh) for the account.
        old_access2, old_refresh2 = volunteer2["token"], volunteer2["refresh"]
        logged_out = api.call("POST", "/auth/logout", token=old_access2, status=200).json()
        assert logged_out.get("code") == "LOGGED_OUT", logged_out
        after_logout = api.call("GET", "/auth/me", token=old_access2)
        assert after_logout.status_code == 401 and err_code(after_logout) == "TOKEN_REVOKED", after_logout.text
        old_refresh = api.call("POST", "/auth/refresh", json={"refresh_token": old_refresh2})
        assert old_refresh.status_code == 401 and err_code(old_refresh) == "INVALID_REFRESH_TOKEN", old_refresh.text
        pair2 = login(api, volunteer2["email"])
        volunteer2["token"] = pair2["access_token"]
        volunteer2["refresh"] = pair2["refresh_token"]
        step(
            "Logout revokes all sessions",
            "old access -> 401 TOKEN_REVOKED; old refresh -> 401 INVALID_REFRESH_TOKEN",
        )

        # ── 4. Verification: S3 presigned upload/download + ClamAV clean ──
        verify_and_approve(api, citizen, admin_token, "citizen")
        verify_and_approve(api, volunteer1, admin_token, "volunteer1")
        verify_and_approve(api, volunteer2, admin_token, "volunteer2")

        # ── 4b. SSE-S3 enforced on presigned uploads (MinIO KMS) ─
        from urllib.parse import parse_qs, urlparse

        from app.core.config import get_settings
        from app.services.storage import get_storage

        settings = get_settings()
        if settings.STORAGE_BACKEND == "s3" and settings.S3_SERVER_SIDE_ENCRYPTION:
            import boto3

            sse_storage = get_storage()
            sse_key = f"live-sse-{suffix}/{uuid.uuid4().hex}.png"
            sse_ticket = sse_storage.create_upload_url(sse_key, "image/png", 120)
            sse_header = {k.lower(): v for k, v in sse_ticket.headers.items()}.get(
                "x-amz-server-side-encryption"
            )
            assert sse_header == settings.S3_SERVER_SIDE_ENCRYPTION, sse_ticket.headers
            signed_headers = parse_qs(urlparse(sse_ticket.url).query).get(
                "X-Amz-SignedHeaders", [""]
            )[0].lower()
            assert "x-amz-server-side-encryption" in signed_headers.split(";"), signed_headers
            sse_bytes = PNG_BYTES + b"helpx-sse-s3-check-" + suffix.encode()
            # Dropping the signed SSE header must be rejected by the storage provider.
            downgrade = client.put(
                sse_ticket.url, content=sse_bytes, headers={"Content-Type": "image/png"}
            )
            assert downgrade.status_code in (400, 403), (
                f"PUT without the SSE header was not rejected: {downgrade.status_code} "
                f"{downgrade.text[:200]}"
            )
            sse_put = client.put(sse_ticket.url, content=sse_bytes, headers=sse_ticket.headers)
            expect(sse_put, 200)
            s3_client = boto3.client(
                "s3",
                endpoint_url=settings.S3_ENDPOINT_URL,
                region_name=settings.S3_REGION,
                aws_access_key_id=settings.S3_ACCESS_KEY_ID,
                aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
                use_ssl=settings.S3_USE_SSL,
            )
            try:
                head = s3_client.head_object(Bucket=settings.S3_BUCKET, Key=sse_key)
                assert head.get("ServerSideEncryption") == settings.S3_SERVER_SIDE_ENCRYPTION, (
                    head.get("ServerSideEncryption")
                )
                sse_download = client.get(sse_storage.create_download_url(sse_key, 120))
                expect(sse_download, 200)
                assert sse_download.content == sse_bytes, "SSE object download bytes differ"
            finally:
                sse_storage.delete(sse_key)
            step(
                "SSE-S3 enforced on presigned uploads",
                f"x-amz-server-side-encryption={sse_header} signed; "
                f"PUT without SSE header -> {downgrade.status_code}; "
                f"HEAD ServerSideEncryption={head.get('ServerSideEncryption')}; "
                "download byte-identical; test object deleted",
            )
        else:
            step(
                "SSE-S3 check skipped (not configured)",
                f"STORAGE_BACKEND={settings.STORAGE_BACKEND} "
                f"S3_SERVER_SIDE_ENCRYPTION={settings.S3_SERVER_SIDE_ENCRYPTION!r}",
            )

        # ── 5. ClamAV EICAR detection rejects infected document ─
        infected_acct = register(
            api, f"live-eicar-{suffix}@example.com", "citizen", "Live EICAR Tester",
            {"date_of_birth": "1989-01-01", "city": "New Delhi", "state": "Delhi"},
        )
        ev = api.call(
            "POST", "/verifications/me", token=infected_acct["token"],
            json={"document_type": "id_card"}, status=201,
        ).json()
        eticket = api.call(
            "POST", f"/verifications/{ev['id']}/documents/upload-url", token=infected_acct["token"],
            json={
                "document_type": "id_card",
                "filename": "eicar.png",
                "content_type": "image/png",
                "size_bytes": len(EICAR_BYTES),
            },
            status=201,
        ).json()
        eput = client.put(
            eticket["upload_url"], content=EICAR_BYTES,
            headers={**eticket["headers"], "Content-Type": "image/png"},
        )
        expect(eput, 200)
        edoc = api.call(
            "POST", f"/verifications/documents/{eticket['document_id']}/complete",
            token=infected_acct["token"], status=200,
        ).json()
        assert edoc["scan_status"] == "infected", edoc
        assert "FOUND" in (edoc["scan_details"] or "").upper(), edoc
        esub = api.call(
            "POST", f"/verifications/{ev['id']}/submit", token=infected_acct["token"]
        )
        assert esub.status_code == 422 and err_code(esub) == "DOCUMENT_NOT_READY", esub.text
        enotifs = api.call("GET", "/notifications", token=infected_acct["token"], status=200).json()
        assert any(n["type"] == "verification.document_rejected" for n in enotifs["items"])
        step(
            "ClamAV EICAR detection blocks infected verification document",
            f"scan_status={edoc['scan_status']}; details={edoc['scan_details']}; submit -> 422 DOCUMENT_NOT_READY",
        )

        # ── 6. Configure volunteers ─────────────────────────────
        def configure_volunteer(account: dict, lat: float, lng: float, leaderboard: bool) -> dict:
            api.call(
                "PUT", "/volunteer/skills", token=account["token"],
                json={"skill_codes": ["household_chores"]}, status=200,
            )
            profile = api.call(
                "PATCH", "/volunteer/profile", token=account["token"],
                json={
                    "is_available": True,
                    "service_radius_km": 10,
                    "sos_opt_in": True,
                    "leaderboard_opt_in": leaderboard,
                },
                status=200,
            ).json()
            assert profile["volunteer_code"], profile
            api.call(
                "PUT", "/volunteer/location", token=account["token"],
                json={"latitude": lat, "longitude": lng}, status=200,
            )
            return profile

        p1 = configure_volunteer(volunteer1, 28.6139, 77.2090, True)
        p2 = configure_volunteer(volunteer2, 28.6150, 77.2100, False)
        step(
            "Volunteer profiles configured (skills, availability, SOS opt-in, location)",
            f"v1_code={p1.get('volunteer_code')}; v2_code={p2.get('volunteer_code')}",
        )

        # ── 7. Request -> offers -> assignment -> proof -> completion -> feedback ──
        req = api.call(
            "POST", "/requests", token=citizen["token"],
            json={
                "title": "Live smoke household help",
                "description": "Need help with cleaning and organising the kitchen today for live verification.",
                "category_slug": "daily_assistance",
                "subcategory": "household_chores",
                "location": {
                    "latitude": 28.6139,
                    "longitude": 77.2090,
                    "city": "New Delhi",
                    "state": "Delhi",
                    "area_label": "Connaught Place",
                },
                "submit": True,
            },
            status=201,
        ).json()
        rid = req["id"]
        assert req["status"] == "open", req["status"]
        step("Citizen creates and submits help request", f"request_id={rid} status={req['status']} priority={req['priority_tier']}")

        feed = api.call("GET", "/volunteer/requests/nearby", token=volunteer1["token"], status=200).json()
        assert any(item["id"] == rid for item in feed["items"]), "request missing from nearby feed"
        nearby = api.call("GET", f"/volunteer/requests/{rid}", token=volunteer1["token"], status=200).json()
        assert "requester" not in nearby, "requester details leaked before assignment/offer"
        step("Volunteer nearby feed + requester privacy before assignment", f"feed_total={feed['total']}")

        offer1 = api.call(
            "POST", f"/volunteer/requests/{rid}/offers", token=volunteer1["token"],
            json={"message": "I can help today."}, status=201,
        ).json()
        offer2 = api.call(
            "POST", f"/volunteer/requests/{rid}/offers", token=volunteer2["token"],
            json={"message": "Available too."}, status=201,
        ).json()
        offers = api.call("GET", f"/requests/{rid}/offers", token=citizen["token"], status=200).json()
        assert len(offers) == 2, len(offers)
        for offer in offers:
            assert "phone" not in offer["volunteer"] and "email" not in offer["volunteer"], offer["volunteer"]
        selected = api.call(
            "POST", f"/requests/{rid}/select-volunteer", token=citizen["token"],
            json={"offer_id": offer1["id"]}, status=201,
        ).json()
        assignment = selected["assignment"]
        aid = assignment["id"]
        assert assignment["status"] == "assigned", assignment["status"]
        blocked_select = api.call(
            "POST", f"/requests/{rid}/select-volunteer", token=citizen["token"],
            json={"offer_id": offer2["id"]},
        )
        assert blocked_select.status_code == 409 and err_code(blocked_select) == "INVALID_STATUS", blocked_select.text
        step(
            "Offers and exclusive volunteer selection",
            f"assignment_id={aid}; volunteer contact info not exposed in offers; second selection -> 409 INVALID_STATUS",
        )

        task = api.call("GET", f"/volunteer/tasks/{aid}", token=volunteer1["token"], status=200).json()
        assert task["requester"]["full_name"] == "Live Smoke Citizen", task.get("requester")
        assert task["requester"]["age"] is not None
        other_task = api.call("GET", f"/volunteer/tasks/{aid}", token=volunteer2["token"])
        assert other_task.status_code in (403, 404), other_task.text
        step(
            "Requester details visible to assigned volunteer only",
            f"requester={task['requester']['full_name']} age={task['requester']['age']}; other volunteer -> {other_task.status_code}",
        )

        started = api.call("POST", f"/volunteer/tasks/{aid}/start", token=volunteer1["token"], status=200).json()
        assert started["status"] == "in_progress", started["status"]
        no_proof = api.call(
            "POST", f"/volunteer/tasks/{aid}/finish", token=volunteer1["token"], json={"note": "Done."}
        )
        assert no_proof.status_code in (409, 422) and err_code(no_proof) == "PROOF_REQUIRED", no_proof.text

        pticket = api.call(
            "POST", f"/volunteer/tasks/{aid}/proofs/upload-url", token=volunteer1["token"],
            json={
                "content_type": "image/png",
                "filename": "proof.png",
                "size_bytes": len(PNG_BYTES),
                "caption": "Completed work",
            },
            status=201,
        ).json()
        assert pticket["upload_url"].startswith("http://minio:9000/"), pticket["upload_url"]
        pput = client.put(
            pticket["upload_url"], content=PNG_BYTES,
            headers={**pticket["headers"], "Content-Type": "image/png"},
        )
        expect(pput, 200)
        proof = api.call(
            "POST", f"/volunteer/tasks/{aid}/proofs/{pticket['proof_id']}/complete",
            token=volunteer1["token"], status=200,
        ).json()
        assert proof["scan_status"] == "clean", proof
        if proof.get("url"):
            proof_get = client.get(proof["url"])
            expect(proof_get, 200)
            assert proof_get.content == PNG_BYTES
        step(
            "Task start + proof-photo gating + S3 proof upload + ClamAV clean",
            f"proof_scan={proof['scan_status']}; finish before proof -> {no_proof.status_code} PROOF_REQUIRED",
        )

        finished = api.call(
            "POST", f"/volunteer/tasks/{aid}/finish", token=volunteer1["token"],
            json={"note": "All done."}, status=200,
        ).json()
        assert finished["status"] == "awaiting_confirmation", finished["status"]

        points_before = api.call("GET", "/volunteer/points", token=volunteer1["token"], status=200).json()
        confirmed = api.call(
            "POST", f"/requests/{rid}/confirm-completion", token=citizen["token"], status=200
        ).json()
        assert confirmed["points_awarded"] > 0, confirmed
        points_after_confirm = api.call(
            "GET", "/volunteer/points", token=volunteer1["token"], status=200
        ).json()
        assert points_after_confirm["balance"] == points_before["balance"] + confirmed["points_awarded"], (
            points_before, confirmed, points_after_confirm
        )
        step(
            "Volunteer finishes + citizen confirms completion + points ledger award",
            f"points_awarded={confirmed['points_awarded']}; balance {points_before['balance']} -> {points_after_confirm['balance']}",
        )

        feedback = api.call(
            "POST", f"/requests/{rid}/feedback", token=citizen["token"],
            json={"rating": 5, "comment": "Great work, very helpful!", "safety_issue_flag": False},
            status=201,
        ).json()
        assert feedback["rating"] == 5
        points_after_feedback = api.call(
            "GET", "/volunteer/points", token=volunteer1["token"], status=200
        ).json()
        bonus = points_after_feedback["balance"] - points_after_confirm["balance"]
        assert bonus > 0, (points_after_confirm, points_after_feedback)
        done_task = api.call("GET", f"/volunteer/tasks/{aid}", token=volunteer1["token"], status=200).json()
        assert done_task["status"] == "completed" and done_task["feedback"]["rating"] == 5
        step(
            "Feedback affects bonus points ledger",
            f"5-star bonus=+{bonus}; balance={points_after_feedback['balance']}; task completed",
        )

        # ── 8. Points -> certificate redemption + public verification ──
        rewards = api.call("GET", "/volunteer/rewards", status=200).json()
        cert_item = next(item for item in rewards if item["code"] == "community_helper_certificate")
        assert cert_item["points_cost"] == 50 and cert_item["requires_min_tasks"] <= 1, cert_item
        balance = points_after_feedback["balance"]
        if balance < cert_item["points_cost"]:
            top_up = cert_item["points_cost"] - balance + 5
            api.call(
                "POST", f"/admin/volunteers/{volunteer1['id']}/points/adjust", token=admin_token,
                json={"points": top_up, "reason": "Live smoke certificate redemption test top-up"},
                status=200,
            )
            balance = api.call("GET", "/volunteer/points", token=volunteer1["token"], status=200).json()["balance"]
        certificate = api.call(
            "POST", "/volunteer/rewards/community_helper_certificate/redeem",
            token=volunteer1["token"], status=201,
        ).json()
        assert certificate["certificate_no"] and certificate["points_spent"] == 50, certificate
        after_redeem = api.call("GET", "/volunteer/points", token=volunteer1["token"], status=200).json()
        assert after_redeem["balance"] == balance - 50, (balance, after_redeem["balance"])
        public_verify = api.call(
            "GET", f"/certificates/verify/{certificate['certificate_no']}", status=200
        ).json()
        assert public_verify["valid"] is True and public_verify["recipient_display_name"], public_verify
        step(
            "Points -> certificate redemption (ledger debit) + public verification",
            f"certificate_no={certificate['certificate_no']}; balance {balance} -> {after_redeem['balance']}; "
            f"verify valid={public_verify['valid']} recipient={public_verify['recipient_display_name']}",
        )

        # ── 9. Push device + trusted contact + SOS -> outbox worker -> Expo endpoint ──
        # Let the 5-second worker drain notifications queued by the lifecycle
        # steps above before registering the dummy device. The dummy Expo token
        # is invalidated by the first real Expo call; if an older notification
        # were still queued ahead of the SOS, it would consume that first call
        # and the SOS push would correctly see an inactive device (skipped).
        factory = get_session_factory()
        drain_deadline = time.time() + 120
        while time.time() < drain_deadline:
            db = factory()
            try:
                pending_count = int(
                    db.scalar(
                        select(func.count()).select_from(OutboxMessage).where(
                            OutboxMessage.status.in_(
                                [OutboxStatus.PENDING, OutboxStatus.PROCESSING]
                            )
                        )
                    )
                    or 0
                )
            finally:
                db.close()
            if pending_count == 0:
                break
            time.sleep(1.5)
        else:
            raise AssertionError("outbox backlog did not drain within 120 seconds")
        step("Outbox backlog drained before Expo device registration", "pending outbox rows = 0")

        dummy_expo_token = f"ExponentPushToken[{uuid.uuid4().hex[:22]}]"
        device = api.call(
            "POST", "/devices", token=volunteer1["token"],
            json={
                "platform": "android",
                "provider": "expo",
                "token": dummy_expo_token,
                "device_id": "live-smoke-pixel",
            },
            status=201,
        ).json()
        assert device["provider"] == "expo" and device["is_active"] is True, device
        contact = api.call(
            "POST", "/trusted-contacts", token=citizen["token"],
            json={
                "name": "Live Contact",
                "phone": "+919812345678",
                "relationship_label": "Friend",
                "notify_on_sos": True,
            },
            status=201,
        ).json()
        sos = api.call(
            "POST", "/sos", token=citizen["token"],
            json={
                "category": "medical",
                "description": "Live smoke test SOS for emergency flow verification",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "address_text": "Connaught Place, New Delhi",
                "consent_given": True,
            },
            status=201,
        ).json()
        sos_id = sos["id"]
        assert sos["official_emergency_number"] == "112", sos
        assert sos["authorities_notified"] is False, sos
        assert sos["alerts_queued"] >= 1, sos
        step(
            "SOS created with official number 112 and authorities_notified=false",
            f"sos_id={sos_id}; alerts_queued={sos['alerts_queued']}",
        )

        push_outbox = None
        sms_outbox = None
        realtime_outbox = None
        delivery = None
        recipients = []
        device_row = None
        deadline = time.time() + 60
        while time.time() < deadline:
            db = factory()
            try:
                notif = None
                notifications = db.scalars(
                    select(Notification).where(
                        Notification.account_id == uuid.UUID(volunteer1["id"]),
                        Notification.type == "sos.alert",
                    )
                ).all()
                for candidate in notifications:
                    if str((candidate.data or {}).get("sos_event_id")) == sos_id:
                        notif = candidate
                        break
                recipients = list(
                    db.scalars(
                        select(SosAlertRecipient).where(
                            SosAlertRecipient.sos_event_id == uuid.UUID(sos_id)
                        )
                    ).all()
                )
                device_row = db.get(PushDevice, uuid.UUID(device["id"]))
                outbox_rows = db.scalars(select(OutboxMessage)).all()
                for row in outbox_rows:
                    payload = row.payload or {}
                    if row.topic == "push.notification" and notif is not None and str(payload.get("notification_id")) == str(notif.id):
                        push_outbox = row
                    elif row.topic == "sos.trusted_contact" and str(payload.get("sos_event_id")) == sos_id:
                        sms_outbox = row
                    elif row.topic == "realtime.event" and str((payload.get("data") or {}).get("sos_event_id")) == sos_id:
                        realtime_outbox = row
                if notif is not None:
                    delivery = db.scalar(
                        select(NotificationDelivery).where(NotificationDelivery.notification_id == notif.id)
                    )
                ready = (
                    notif is not None
                    and delivery is not None
                    and push_outbox is not None
                    and push_outbox.status.value == "done"
                    and sms_outbox is not None
                    and sms_outbox.status.value == "done"
                    and realtime_outbox is not None
                    and realtime_outbox.status.value == "done"
                )
                if ready:
                    result = {
                        "delivery_provider": str(delivery.provider),
                        "delivery_status": delivery.status.value,
                        "delivery_error": delivery.error,
                        "delivery_attempts": delivery.attempts,
                        "recipient_statuses": [(str(r.volunteer_id), r.status.value, r.attempts, r.last_error) for r in recipients],
                        "device_active": bool(device_row.is_active) if device_row else None,
                        "device_failures": int(device_row.failure_count) if device_row else None,
                        "sms_status": sms_outbox.status.value,
                        "sms_error": sms_outbox.last_error,
                        "push_status": push_outbox.status.value,
                        "realtime_status": realtime_outbox.status.value,
                        "sms_payload": sms_outbox.payload,
                    }
                    break
            finally:
                db.close()
            time.sleep(1.0)
        else:
            raise AssertionError(
                f"outbox SOS messages were not processed within 60 seconds "
                f"(push={getattr(push_outbox, 'status', None)}, sms={getattr(sms_outbox, 'status', None)}, "
                f"realtime={getattr(realtime_outbox, 'status', None)}, delivery={delivery is not None})"
            )

        assert result["delivery_provider"] == "expo", result
        assert result["delivery_status"] in ("invalid_token", "failed"), result
        assert result["delivery_error"], result
        assert not str(result["delivery_error"]).startswith("expo transport error"), result
        assert result["delivery_error"] not in ("expo returned unexpected response",), result
        assert result["sms_status"] == "done" and result["sms_error"] is None, result
        assert result["sms_payload"].get("phone") == "+919812345678", result["sms_payload"]
        v1_recip = [r for r in result["recipient_statuses"] if r[0] == volunteer1["id"]]
        assert v1_recip and v1_recip[0][1] in ("invalid_token", "failed") and v1_recip[0][2] >= 1, result
        assert all(r[0] != volunteer2["id"] for r in result["recipient_statuses"]), result
        if result["delivery_status"] == "invalid_token":
            assert result["device_active"] is False, result
        step(
            "Outbox worker -> real Expo push endpoint (dummy token) + trusted-contact skip (no SMS gateway)",
            f"expo_provider={result['delivery_provider']} delivery_status={result['delivery_status']} "
            f"error={result['delivery_error']!r}; device_active={result['device_active']}; "
            f"sms_status={result['sms_status']} sms_error={result['sms_error']}; "
            f"sos_recipient={v1_recip[0][1]} attempts={v1_recip[0][2]}; "
            f"realtime_outbox={result['realtime_status']}",
        )

        admin_sos = api.call("GET", f"/admin/sos/{sos_id}", token=admin_token, status=200).json()
        assert admin_sos["official_emergency_number"] == "112"
        assert admin_sos["authorities_notified"] is False
        admin_recip_ids = {r["volunteer_id"] for r in (admin_sos.get("recipients") or [])}
        assert volunteer1["id"] in admin_recip_ids, admin_recip_ids
        assert volunteer2["id"] not in admin_recip_ids, (
            "inexperienced volunteer must not receive an SOS alert"
        )
        alerts = api.call("GET", "/volunteer/sos/alerts", token=volunteer1["token"], status=200).json()
        v1_alert = next(a for a in alerts if a["sos_event_id"] == sos_id)
        assert v1_alert["official_emergency_number"] == "112"
        step(
            "SOS admin/volunteer views and eligibility scoping",
            f"admin recipients={len(admin_recip_ids)} (v1 only, adult+experienced; authorities_notified=false); "
            f"v1 alert status={v1_alert['status']} official={v1_alert['official_emergency_number']}",
        )
        # Cancel the test SOS so the citizen has no active alert left over.
        api.call("POST", f"/sos/{sos_id}/cancel", token=citizen["token"], status=200)

        # ── 10. Direct live-MySQL schema/concurrency/locking checks ──
        conn = mysql_connect(autocommit=True)
        try:
            cur = conn.cursor()
            cur.execute("SHOW CREATE TABLE assignments")
            assign_ddl = cur.fetchone()[1]
            assert "GENERATED ALWAYS AS" in assign_ddl and "VIRTUAL" in assign_ddl, assign_ddl
            assert "uq_assignments_active_request" in assign_ddl, assign_ddl
            assert "ON DELETE CASCADE" in assign_ddl and "ON DELETE SET NULL" in assign_ddl, assign_ddl
            cur.execute("SHOW INDEX FROM assignments")
            idx_rows = cur.fetchall()
            unique_active = [
                r for r in idx_rows
                if r[2] == "uq_assignments_active_request" and r[4] == "active_request_id"
            ]
            assert unique_active and int(unique_active[0][1]) == 0, idx_rows
            cur.execute(
                "SELECT table_name, column_name, column_default, extra "
                "FROM information_schema.columns WHERE table_schema = DATABASE() "
                "AND column_default LIKE 'CURRENT_TIMESTAMP%'"
            )
            ts_rows = cur.fetchall()
            assert ts_rows, "no timestamp defaults found"
            bad_ts = [r for r in ts_rows if not str(r[2]).upper().endswith("(6)")]
            assert not bad_ts, bad_ts
            step(
                "Live MySQL DDL: assignments VIRTUAL generated column + UNIQUE index + FK rules",
                f"generated=VIRTUAL; unique_index=uq_assignments_active_request (unique); "
                f"timestamp_defaults={len(ts_rows)} all CURRENT_TIMESTAMP(6)",
            )
        finally:
            conn.close()

        # Duplicate active assignment rejected by the unique generated-column index.
        conn = mysql_connect()
        try:
            cur = conn.cursor()
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            rid_hex = uuid.UUID(rid).hex
            v1_hex = uuid.UUID(volunteer1["id"]).hex
            dup_ids = (uuid.uuid4().hex, uuid.uuid4().hex)
            insert_sql = (
                "INSERT INTO assignments "
                "(id, request_id, volunteer_id, status, assigned_at, created_at, updated_at) "
                "VALUES (%s, %s, %s, 'assigned', %s, %s, %s)"
            )
            cur.execute(insert_sql, (dup_ids[0], rid_hex, v1_hex, now, now, now))
            duplicate_blocked = None
            try:
                cur.execute(insert_sql, (dup_ids[1], rid_hex, v1_hex, now, now, now))
            except pymysql.err.IntegrityError as exc:
                duplicate_blocked = exc.args[0]
            assert duplicate_blocked == 1062, f"expected duplicate key 1062, got {duplicate_blocked}"
            step(
                "Live MySQL duplicate active assignment blocked by unique generated column",
                f"first active insert OK; second active insert -> IntegrityError {duplicate_blocked} (duplicate key, rolled back)",
            )
        finally:
            conn.rollback()
            conn.close()

        # SELECT ... FOR UPDATE row lock contention (second session times out).
        c1 = mysql_connect()
        c2 = mysql_connect()
        try:
            cur1 = c1.cursor()
            rid_hex = uuid.UUID(rid).hex
            cur1.execute("SELECT id FROM help_requests WHERE id = %s FOR UPDATE", (rid_hex,))
            assert cur1.fetchone() is not None
            cur2 = c2.cursor()
            cur2.execute("SET SESSION innodb_lock_wait_timeout = 1")
            lock_error = None
            try:
                cur2.execute("SELECT id FROM help_requests WHERE id = %s FOR UPDATE", (rid_hex,))
            except pymysql.err.OperationalError as exc:
                lock_error = exc.args[0]
                c2.rollback()
            assert lock_error == 1205, f"expected lock wait timeout 1205, got {lock_error}"
            c1.rollback()
            cur2 = c2.cursor()
            cur2.execute("SELECT id FROM help_requests WHERE id = %s FOR UPDATE", (rid_hex,))
            assert cur2.fetchone() is not None
            c2.rollback()
            step(
                "Live MySQL SELECT ... FOR UPDATE row lock contention",
                "session2 blocked by session1 lock (1205 after 1s innodb_lock_wait_timeout); acquired after rollback",
            )
        finally:
            c1.close()
            c2.close()

        # FOR UPDATE SKIP LOCKED: two sessions claim different pending outbox rows.
        setup = mysql_connect(autocommit=True)
        sid1, sid2 = uuid.uuid4().hex, uuid.uuid4().hex
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        future = now + timedelta(days=1)
        try:
            cur = setup.cursor()
            for sid in (sid1, sid2):
                cur.execute(
                    "INSERT INTO outbox_messages "
                    "(id, topic, payload, status, attempts, available_at, created_at) "
                    "VALUES (%s, 'realtime.event', %s, 'pending', 0, %s, %s)",
                    (sid, json.dumps({"live_smoke_lock_test": True}), future, now),
                )
            c1 = mysql_connect()
            c2 = mysql_connect()
            try:
                cur1 = c1.cursor()
                cur1.execute(
                    "SELECT id FROM outbox_messages WHERE id IN (%s, %s) AND status = 'pending' "
                    "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED",
                    (sid1, sid2),
                )
                row1 = cur1.fetchone()
                cur2 = c2.cursor()
                cur2.execute(
                    "SELECT id FROM outbox_messages WHERE id IN (%s, %s) AND status = 'pending' "
                    "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED",
                    (sid1, sid2),
                )
                row2 = cur2.fetchone()
                assert row1 is not None and row2 is not None and row1[0] != row2[0], (row1, row2)
                c1.rollback()
                c2.rollback()
                locked_other = row2[0] != row1[0]
            finally:
                c1.close()
                c2.close()
            step(
                "Live MySQL outbox FOR UPDATE SKIP LOCKED",
                "session1 locked row A; session2 skipped locked row and locked row B (distinct rows); synthetic rows removed",
            )
        finally:
            cur = setup.cursor()
            cur.execute("DELETE FROM outbox_messages WHERE id IN (%s, %s)", (sid1, sid2))
            setup.close()

        # Geo bounding-box EXPLAIN + index usage.
        conn = mysql_connect(autocommit=True)
        try:
            cur = conn.cursor()

            def index_on(table: str, columns: list[str]) -> str:
                cur.execute(f"SHOW INDEX FROM {table}")
                rows = cur.fetchall()
                by_key: dict[str, list[tuple[int, str]]] = {}
                for r in rows:
                    by_key.setdefault(r[2], []).append((int(r[3]), r[4]))
                for key, cols in by_key.items():
                    if [c for _, c in sorted(cols)] == columns:
                        return key
                raise AssertionError(f"no index on {table}({columns}); have {by_key}")

            req_idx = index_on("request_locations", ["latitude", "longitude"])
            vol_idx = index_on("volunteer_profiles", ["current_lat", "current_lng"])
            geo_checks = []
            for table, id_col, lat_col, lng_col, idx in (
                ("request_locations", "request_id", "latitude", "longitude", req_idx),
                ("volunteer_profiles", "account_id", "current_lat", "current_lng", vol_idx),
            ):
                cur.execute(
                    f"EXPLAIN SELECT {id_col} FROM {table} WHERE {lat_col} BETWEEN 28.55 AND 28.68 "
                    f"AND {lng_col} BETWEEN 77.15 AND 77.27"
                )
                plan = dict(zip([d[0] for d in cur.description], cur.fetchone()))
                cur.execute(
                    f"EXPLAIN SELECT {id_col} FROM {table} FORCE INDEX ({idx}) WHERE {lat_col} BETWEEN 28.55 AND 28.68 "
                    f"AND {lng_col} BETWEEN 77.15 AND 77.27"
                )
                forced = dict(zip([d[0] for d in cur.description], cur.fetchone()))
                assert forced["key"] == idx and forced["type"] == "range", forced
                geo_checks.append(
                    f"{table}: index={idx}; natural(type={plan['type']}, key={plan['key']}, rows={plan['rows']}); "
                    f"forced(type={forced['type']}, key={forced['key']}, rows={forced['rows']})"
                )
            step("Live MySQL geo bounding-box indexes + EXPLAIN", " | ".join(geo_checks))
        finally:
            conn.close()

        # ── 11. In-process rate limiter (RATE_LIMIT_ENABLED=true in live .env) ──
        from app.core.config import get_settings

        if get_settings().RATE_LIMIT_ENABLED:
            first_429 = None
            for attempt in range(1, 75):
                response = api.call("GET", f"/certificates/verify/{certificate['certificate_no']}")
                if response.status_code == 429:
                    first_429 = (attempt, response)
                    break
                expect(response, 200)
            assert first_429 is not None, "rate limiter did not return 429 within 74 requests"
            attempt, limited = first_429
            assert err_code(limited) == "RATE_LIMITED", limited.text
            retry_after = limited.headers.get("retry-after")
            assert retry_after is not None and int(retry_after) > 0, limited.headers
            step(
                "Live in-process rate limiter returns 429 envelope + Retry-After",
                f"certificates.verify (60/60s per IP): 429 on request #{attempt}; "
                f"code=RATE_LIMITED Retry-After={retry_after}s",
            )
        else:
            step("Live in-process rate limiter check skipped", "RATE_LIMIT_ENABLED=false")

    print("\n==== LIVE SMOKE SUMMARY ====")
    for line in RESULTS:
        print(line)
    print(f"ALL {len(RESULTS)} LIVE CHECKS PASSED", flush=True)


if __name__ == "__main__":
    try:
        run()
    except Exception:
        print("\n==== LIVE SMOKE FAILED ====", flush=True)
        traceback.print_exc()
        sys.exit(1)

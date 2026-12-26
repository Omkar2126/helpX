# HelpX Backend — Architecture

This document describes how the backend is structured, how requests flow through it, and which parts are verified versus configuration-gated in this workspace. Product/feature traceability lives in [flow-mapping.md](flow-mapping.md); the endpoint reference is in [api.md](api.md).

## 1. System context

```text
┌──────────────────────┐        ┌──────────────────────┐        ┌──────────────────────┐
│  Citizen app         │        │  Volunteer app       │        │  Admin dashboard     │
│  (React Native/Expo) │        │  (React Native/Expo) │        │  (React.js)          │
└──────────┬───────────┘        └──────────┬───────────┘        └──────────┬───────────┘
           │  HTTPS /api/v1                │                              │
           └───────────────────────────────┼──────────────────────────────┘
                                           ▼
                              ┌────────────────────────┐
                              │  FastAPI API process   │  (uvicorn)
                              │  app.main:app          │  in-process rate limits
                              └──┬──────┬──────┬───────┘
                 SQLAlchemy sync │      │      │ presigned URLs / HTTP
                                 ▼      ▼      ▼
              ┌──────────────────────┐ ┌─────────────┐ ┌───────────────────────────┐
              │  MySQL 8.4 (38 tbls) │ │  MinIO / S3 │ │ ClamAV (optional scanner) │
              │  + refresh_tokens    │ │ private docs│ └───────────────────────────┘
              └──────────▲───────────┘ └─────────────┘
                         │ outbox polling + maintenance
              ┌──────────┴────────────────────────────┐
              │  Worker process                       │
              │  app.workers.run_worker               │
              └───────┬───────────────────┬───────────┘
                      ▼                   ▼
              Expo Push (via HTTPS)   LLM API (optional, called from API request)
```

- **API** (`backend/app/main.py`) holds no Redis or external session state; accounts, refresh tokens, notifications and outbox rows live in MySQL, and document bytes live in S3-compatible storage. It runs sync SQLAlchemy in FastAPI's threadpool. Rate-limit counters are held in each API process's memory.
- **Worker** (`backend/app/workers/run_worker.py`) performs periodic maintenance sweeps and polls MySQL for outbox messages (`push.notification`, `realtime.event`, `sos.trusted_contact`). Start it separately (`python -m app.workers.run_worker` / `app.cli worker`, or the `worker` Compose service).
- **Frontends are not in this repository.** The public `/api/v1` surface is intended to serve them.
- **No SMS gateway is integrated.** Trusted-contact SOS outbox hand-offs (`sos.trusted_contact`) are completed by the worker as an explicit skip: it logs a warning and never claims delivery (see §9).
- **No Redis, no Firebase, no PostGIS.** Auth is backend-issued email/password JWTs + refresh tokens; spatial matching uses plain latitude/longitude columns; realtime delivery to sockets is not implemented (clients poll).

## 2. Code layout and responsibilities

| Path | Responsibility |
| --- | --- |
| `app/main.py` | App factory wiring: middleware, CORS/TrustedHost, exception handlers (envelope + headers), `/health`, `/health/ready`, `/metrics`, router mount at `/api/v1`. |
| `app/api/deps.py` | Request-scoped DB session, bearer auth principal → `Account` load, active/suspended/pending-deletion enforcement, role guards, pagination dependency, per-route `rate_limit(limit, window, scope)`. |
| `app/api/v1/*.py` | Thin HTTP layer (12 REST router modules + `ws.py`, wired by `router.py`): auth, taxonomy, AI, verifications, requests, volunteer, rewards, SOS (citizen + volunteer routers), safety (reports/disputes + trusted contacts), notifications/devices, admin, WebSocket, local storage. Routers deliberately avoid `from __future__ import annotations` so FastAPI/Pydantic route-model resolution stays reliable. |
| `app/services/*.py` | Business rules and object-level authorization: accounts, auth (login/refresh rotation/reuse), verifications, requirements, requests, matching, assignments/offers/tasks/proofs, completion, points ledger, rewards/certificates, leaderboard, SOS, safety/disputes, notifications, admin, settings, audit, storage, seed, events, presenters. |
| `app/repositories/matching.py` | Spatial queries: latitude/longitude bounding-box prefilter in SQL plus Haversine distance/ranking in Python (identical path on MySQL and SQLite; no PostGIS). |
| `app/models/*.py` | SQLAlchemy 2.0 declarative models (38 tables, including `refresh_tokens`) and string enums. |
| `app/schemas/*.py` | Pydantic v2 request/response contracts, including privacy-filtered public/volunteer views. |
| `app/ai/*.py` | LLM classifier (OpenAI-compatible JSON prompt/response), deterministic rules fallback, post-processing that prevents downgrading emergencies. |
| `app/notifications/*.py` | Push sender protocol (`LogPushSender`, `ExpoPushSender`) and MySQL transactional outbox dispatcher (no SMS code). |
| `app/core/*.py` | Settings (12-factor, `.env`), errors, time (`UTCDateTime`/`utcnow`), security (bcrypt + HS256 access/local token verifiers), in-memory rate limiter, logging, request context, Prometheus metrics, pure-ASGI middleware. |
| `app/db/*.py` | Engine/session factory, Base, portable column types (`UTCDateTime`, `JSONType`, `enum_type`). |
| `app/cli.py` | Operator commands: `seed`, `create-admin`, `maintenance`, `worker`. |
| `alembic/` | `env.py` reads `ALEMBIC_DATABASE_URL` or `DATABASE_URL`; `0001_initial_schema.py` creates all 38 tables, indexes and constraints for MySQL/SQLite (no PostGIS or partial indexes). |

## 3. Request pipeline

1. **`HelpXMiddleware`** (pure ASGI): accepts or generates `X-Request-ID`, resolves client IP (honours `X-Forwarded-For` only when `TRUST_PROXY_HEADERS=true`), enforces `MAX_JSON_BODY_BYTES` (413 `PAYLOAD_TOO_LARGE`), adds security headers (`nosniff`, `DENY`, `no-referrer`, permissions policy, COOP; HSTS in production) and `Cache-Control: no-store` for API paths, records access logs and Prometheus metrics.
2. **CORS / TrustedHost** middleware (TrustedHost only when `ALLOWED_HOSTS != "*"`).
3. **Exception envelope:** all app errors are rendered as
   `{"error": {"code": "...", "message": "...", "details": {...}, "request_id": "..."}}`.
   Validation failures are 422 `VALIDATION_ERROR`; `RateLimitError` adds `Retry-After`; 401 responses add `WWW-Authenticate: Bearer`; unexpected errors are logged with request ID and return generic 500.
4. **Auth dependency:** extracts `Authorization: Bearer <token>` via the configured `TokenVerifier` (`AccessTokenVerifier` for `JWT_SECRET` in password mode, `LocalTokenVerifier` for `LOCAL_JWT_SECRET` in local mode), loads `Account` by `auth_subject`, checks token `auth_time` against `tokens_valid_after` (revocation), and enforces account status:
   - suspended → 403 `ACCOUNT_SUSPENDED` (details include reason, suspended_until)
   - pending deletion → allowed on `/auth/*` self-service routes (me, logout, deletion status/cancel, and login/refresh) so the user can cancel; normal app routes using the active-account dependency → 403 `ACCOUNT_PENDING_DELETION`
   - deleted → 401 `ACCOUNT_NOT_REGISTERED`
5. **Role guard / object-level check** in the route and service. Admin endpoints require role `admin` unless explicitly shared with `institution_reviewer` (verification queues/documents), which are constrained to the reviewer's bound `institution_id`.
6. **Service transaction:** mutating services update rows, emit `RequestEvent`s / `AuditLog`s / `AdminAction`s and create notifications + outbox rows in the same DB transaction; the request commits or rolls back atomically. No external network I/O happens inside API DB transactions except the optional LLM classification call (which has its own timeout/retry and falls back deterministically).
7. **Outbox delivery** happens asynchronously in the worker (see §9).

## 4. Authentication model

Authentication is built into the backend (`app/core/security.py`, `app/services/auth.py`, `app/api/v1/auth.py`); there is no Firebase/Supabase integration.

- **`AUTH_PROVIDER=password`** (default, required in production):
  - `POST /api/v1/auth/register` requires `email` and `password` in the body (no bearer token needed) and creates the account + credential atomically, returning the session response with a token pair (`tokens`). Duplicate email → 409 `EMAIL_IN_USE`; duplicate phone → 409 `PHONE_IN_USE`.
  - `POST /api/v1/auth/login` with `{email, password}` returns a `TokenPair` `{access_token, refresh_token, token_type, expires_in, refresh_expires_in}`. Wrong password, unknown email and deleted accounts all return the same generic 401 `INVALID_CREDENTIALS`; suspended accounts get 403 `ACCOUNT_SUSPENDED`; `pending_deletion` accounts can still sign in to cancel deletion.
  - **Passwords** are hashed with bcrypt (`BCRYPT_ROUNDS`, default 12). Password length is 8–72 characters; bcrypt's 72-byte limit is enforced for multi-byte passwords (`INVALID_PASSWORD`).
  - **Access tokens** are HS256 JWTs signed with `JWT_SECRET` (issuer `helpx`, audience `helpx-api`, `token_type=access`, `sub`/`uid` = `Account.auth_subject` = the account's own UUID string). TTL `ACCESS_TOKEN_TTL_SECONDS` (default 900).
  - **Refresh tokens** are opaque 384-bit random strings (`secrets.token_urlsafe(48)`). Only their SHA-256 hex hash is stored in `refresh_tokens` with `account_id`, `family_id`, `expires_at` (`REFRESH_TOKEN_TTL_DAYS`, default 30), `revoked_at`, `revoked_reason`, `replaced_by_id`, `last_used_at`.
  - `POST /api/v1/auth/refresh` locks the token row (`SELECT … FOR UPDATE`), marks the presented row `revoked_reason="rotated"`, links `replaced_by_id` and inserts a successor in the same `family_id`. Presenting an already-rotated token again is treated as theft: the whole family and all refresh tokens of the account are revoked (`reason="compromised"`), `Account.tokens_valid_after` is bumped (invalidating outstanding access tokens too), an `account.refresh_token_reuse_detected` audit row is written, that transaction is committed, and the caller receives 401 `REFRESH_TOKEN_REUSED`. Expired refresh rows are marked `expired` and return 401 `REFRESH_TOKEN_EXPIRED`; unknown/wrong-type/revoked rows return 401 `INVALID_REFRESH_TOKEN`.
  - `POST /api/v1/auth/logout` bumps `tokens_valid_after` and revokes all refresh tokens of the account.
- **`AUTH_PROVIDER=local`** (development/tests only; rejected in production): `POST /api/v1/auth/dev/token` mints an HS256 JWT signed with `LOCAL_JWT_SECRET` (different issuer/audience/token flavour from access tokens) for an arbitrary UID, and `POST /api/v1/auth/register` with that bearer token binds an account to the UID. In password mode the endpoint returns 403 `LOCAL_AUTH_DISABLED`.
- **Token revocation:** `Account.tokens_valid_after` is compared against the token's `auth_time`; older tokens receive 401 `TOKEN_REVOKED`. It is advanced on logout, suspension and refresh-token reuse. The WebSocket endpoint performs the same checks (close code 4401) before accepting.
- **Token failures:** malformed/tampered/wrong-type/wrong-issuer tokens → 401 `INVALID_TOKEN`; expired JWTs → 401 `TOKEN_EXPIRED`; missing/malformed `Authorization` header → 401 (e.g. `INVALID_AUTH_HEADER`/`UNAUTHENTICATED`). All 401s include `WWW-Authenticate: Bearer`.
- **Staff accounts** are created only via the CLI (`python -m app.cli create-admin --email … --password …`), which stores a bcrypt hash and sets `auth_subject` to the account UUID.

**Production hardening** (`Settings._production_hardening` in `app/core/config.py`) refuses to start with `ENVIRONMENT=production` unless `DEBUG=false`, `DATABASE_URL` starts with `mysql+pymysql://`, `AUTH_PROVIDER=password`, `JWT_SECRET` is strong (≥32 chars and not the dev default), `STORAGE_BACKEND=s3`, `PUSH_PROVIDER=expo` and `MALWARE_SCANNER=clamav`. Redis is not part of the stack.

### Roles

| Role | Who | Capabilities |
| --- | --- | --- |
| `citizen` | Help requester | Citizen profile, requests, locations, offers/selection, confirm completion, feedback, SOS, safety reports, disputes, trusted contacts, notifications/devices. |
| `volunteer` | Verified student (16–17) or adult (18+) | Volunteer profile, availability/location updates, skills, qualifications, nearby feed, offers, task lifecycle + proofs, points/rewards/certificates, leaderboard (adults), SOS alerts, trusted contacts, safety reports/disputes. Must be verification-approved before offering. |
| `admin` | Platform staff | Full admin console: dashboard, accounts (suspend/restore), verification review for any institution, qualifications, requests/matching preview, points adjust/reverse, SOS monitor/escalate/resolve, safety reports, disputes, categories, institutions, runtime settings, audit logs, admin actions. |
| `institution_reviewer` | College/verification-center reviewer | Bound to one `institution_id`; may review only identity verifications for that institution and view documents via short-lived URLs. Not an admin: generic admin routes return 403. |

**Object-level privacy** is enforced in services: non-owners/non-participants receive `404` for foreign requests, assignments, offers, notifications, disputes, SOS events, etc., rather than existence-revealing 403s.

## 5. Domain flow summary

### 5.1 Request lifecycle

Statuses: `draft → open → offers_received → volunteer_confirmed → in_progress → awaiting_completion_confirmation → completed`, plus `canceled`, `expired`, `disputed`.

- Creating a request (even as a draft) requires an approved citizen identity verification (`VERIFICATION_REQUIRED` otherwise). Drafts can be updated and submitted later via `/requests/{id}/submit` with a location and category.
- **AI classification** (`POST /api/v1/ai/classify` and optionally during request creation) suggests category/subcategory/priority/skills/risk flags. The category's priority tier is a floor; AI can raise priority, never lower an emergency (`category.is_emergency` forces high). Unknown/low-confidence cases fall back to deterministic keyword rules when the LLM is disabled or fails (`fallback_used=true`). AI suggestions are advisory; final category remains validated against the active taxonomy.
- Location is stored in request-scoped `request_locations` with exact coordinates and rounded public coordinates. Feed/detail views expose only public coordinates; typically rounded to `PRIVACY_LOCATION_DECIMALS` (default 3 decimal places). Exact coordinates are exposed only to the owner, admins, and the selected volunteer after assignment.
- Request feed for volunteers is filtered by service radius (`profile.service_radius_km`) and eligibility; offer creation checks matching radius (`matching_radius_km` platform setting, default 10 km), verification, skills, qualifications, minor restrictions, emergency qualification floor, workload cap (`max_active_tasks_per_volunteer`), availability and category state.
- Open requests broadcast to top matched volunteers (`request_broadcast_limit`, default 20) via notifications; offers close when selected; pending offers expire with the request (`request_expiry_hours`). Request and offer expiry sweeps run in the worker.

### 5.2 Offers, assignment and tasks

- Volunteers submit one pending offer per request (`POST /api/v1/volunteer/requests/{id}/offers`) and may withdraw it (`DELETE /api/v1/volunteer/offers/{id}`).
- Citizen selects a pending offer (`POST /api/v1/requests/{id}/select-volunteer`), which creates one `assignment` and rejects other pending offers (notifying them `offer.not_selected`). Only one active assignment may exist per request: selection locks the request row (`SELECT … FOR UPDATE`), and the database also enforces it with the generated `assignments.active_request_id` column plus unique index `uq_assignments_active_request` (MySQL does not support partial indexes).
- Assignment/task lifecycle: `assigned → in_progress → awaiting_confirmation → completed`, or `canceled` / `disputed`.
  - `start` sets `in_progress`; `finish` requires at least one acceptable proof photo when `task_proof_required=true` (else 409 `PROOF_REQUIRED`); proof photos upload through pre-signed URLs (JPEG/PNG/WebP only, up to 10 MB each, max `MAX_PROOF_PHOTOS` = 3 per task, optional ClamAV scan) and must reach an acceptable scan status via their `complete` call.
  - `cancel` by the volunteer cancels the assignment and reopens the request.
  - Citizen confirms completion (`confirm-completion`), which finalizes completion, awards points/badges, opens feedback, and records events/notifications. Emergency/high-priority requests do not earn points/badges/feedback bonus when `points_disabled_for_emergency=true`.
- `request_events` provides an auditable timeline; visibility is restricted to owner, assigned volunteer(s), and admins.

### 5.3 Feedback, points ledger, rewards, certificates

- `task_feedback` is one per completed assignment (rating 1–5, optional comment, `safety_issue_flag`). A 5★/4★ rating adds configurable feedback bonus points (default +5/+2); 3★ or less adds none. A `safety_issue_flag` skips the bonus and auto-creates a high-severity safety report (`safety_concern`) for admins.
- `point_transactions` is append-only. Unique `reference` enforces idempotency. Types: `award` (`award:<assignment_id>`), `feedback_bonus` (`feedback_bonus:<assignment_id>`), `adjustment` (`adjust:<uuid>`), `redemption` (`redeem:<timestamp>:<hex>`), `reversal` (`reverse:<assignment_id>`). Balance = sum of transactions; negative balance is prevented on admin adjustment.
- Badges (`achievement_badges`, `volunteer_achievements`) are evaluated on completion (thresholds on completed tasks) and are not awarded for emergency completions.
- Reward catalog (`reward_items`): redeeming checks points balance and `requires_min_tasks`, debits the ledger in the same transaction, issues a `volunteer_certificates` row with a random readable certificate number, and exposes public verification `GET /api/v1/certificates/verify/{certificate_no}`.
- Leaderboard lists only opted-in (`leaderboard_opt_in`), verification-approved adults; names are shortened (`display_name`, e.g. `"Vikram V."`); minors are blocked from opting in.

### 5.4 SOS workflow

1. Citizen creates an SOS (`POST /api/v1/sos`) with explicit `consent_given=true`, category, description and coordinates. Payload fields like `authorities_notified` are rejected (422). One active SOS per citizen (`ACTIVE_SOS_EXISTS`, 409).
2. Backend records exact + rounded public location, captures the configured official emergency number (`default_official_emergency_number`, default `112`), and selects alert recipients:
   - verified, available, active adult volunteers
   - `sos_opt_in=true`, not minors
   - within `sos_radius_km` (bounding box + haversine)
   - experienced: at least `sos_min_completed_tasks` completed tasks or an emergency-related verified qualification
   - average rating ≥ `sos_min_volunteer_rating` when configured
   - limited to `sos_max_recipients`
3. Volunteers receive inbox notifications + outbox push jobs; alerts include the official number `112` and do **not** include the citizen's exact address, name or age before acknowledgement. Trusted contacts flagged `notify_on_sos=true` get an outbox `sos.trusted_contact` hand-off; no SMS gateway is integrated, so the worker logs the hand-off and completes the row as an explicit skip without claiming delivery.
4. Recipient privacy: `GET /api/v1/volunteer/sos/alerts/{id}` hides exact location/name/age until that recipient acknowledges. Acknowledgement (`POST /api/v1/sos/recipients/{id}/acknowledge`) transitions the SOS to `acknowledged` (or stays `escalated` if already escalated) and then reveals exact pin + citizen name/age to the acknowledging volunteer; other recipients' alerts expire. Citizen is notified.
5. Escalation:
   - Worker sweep `process_sos_escalations`: if no acknowledgement by `sos_ack_timeout_seconds` or an admin-lowered threshold passes, sets `escalated`, notifies admins (`admin.sos_escalation_due`) and citizen; if past `sos_expiry_minutes`, marks `expired` and notifies. **Auto-escalation never sets `authorities_notified`.**
   - Admin `POST /admin/sos/{id}/escalate` with `authorities_notified` false/true and optional note; setting true records `authorities_notified_at`/`authorities_note`, notifies citizen, and requires admin role. This is the only place the flag can become true.
   - Admin resolve sets `resolved` and notifies citizen + acknowledging responder; post-resolution transitions return 409 `SOS_NOT_ACTIVE`.
6. Cancel is allowed by the owner while active; late acknowledgement returns 409 `SOS_NOT_ACTIVE`.

### 5.5 Safety reports and disputes

- `POST /api/v1/safety/reports` (citizen or volunteer): category, description ≥10 chars, optional `reported_account_id`, `request_id`, `assignment_id`; cannot report self (409 `SELF_REPORT`); reported account must exist; assignment must belong to reporter. Severity defaults to `medium`; admins are notified and see reports in `/admin/safety-reports`.
- Admin resolution (`POST /admin/safety-reports/{id}/resolve`): `status=resolved|dismissed`, `resolution_note` ≥3 chars, optional `suspend_reported_account` + `suspend_reason` (suspends the reported account in the same transaction). Second resolution → 409 `ALREADY_RESOLVED`. Reporter gets `safety.report_resolved`; an `admin_action` and audit log are written.
- Disputes: either party (citizen or the currently assigned volunteer) can open one on a request with an active/awaiting-confirmation assignment (`reason` ≥10 chars). Opening moves request and assignment to `disputed`, creates `dispute.created` event, notifies the counterparty and admins; one open dispute per request (409 `DISPUTE_EXISTS`).
- Admin resolves dispute (`POST /admin/disputes/{id}/resolve`) with outcome:
  - `complete_task`: finalizes the assignment as completed (points/badges as normal), request `completed`.
  - `cancel_task`: cancels assignment and request, rejects pending offers.
  - `reopen`: cancels assignment, rejects pending offers, returns request to `open` with a fresh expiry so a different/new volunteer can be selected; prior selected/offered volunteers cannot re-offer on that request.
  Both parties are notified `dispute.resolved`; events and admin action/audit rows record the outcome. Double resolution → 409 `ALREADY_RESOLVED`.

### 5.6 Account lifecycle and admin console

- **Suspend** (`POST /admin/accounts/{id}/suspend`): only non-staff accounts; sets `suspended` (+ reason, optional timed `suspended_until`), bumps `tokens_valid_after` and revokes refresh tokens, withdraws pending offers, reopens requests whose only pending offers were withdrawn, blocks API access with 403 `ACCOUNT_SUSPENDED` / login with 403 `ACCOUNT_SUSPENDED`, notifies account. Restore (`POST /admin/accounts/{id}/restore`) clears suspension, notifies account, requires re-login for fresh tokens (old access tokens stay revoked; refresh tokens were revoked at suspension); worker auto-restores expired timed suspensions. Suspended volunteers must explicitly re-enable availability/SOS opt-in in profile after restore.
- **Deletion**: request deletion sets `pending_deletion` with grace window (`ACCOUNT_DELETION_GRACE_DAYS`, default 14); worker `purge_due_accounts` anonymizes/purges due accounts, clears `email`/`phone`/`password_hash`, deletes refresh tokens and sets `auth_subject = "deleted:<id>"`, making the old email reusable. Cancel deletion is supported before purge.
- **Admin console capabilities:** dashboard metrics; account list/search/filter; verification review (admin any, reviewer own institution) with document download URLs and revoke; qualifications review; request monitor + matching preview; points adjust/reverse; SOS monitor/escalate/resolve; safety reports; disputes; categories CRUD-like PATCH with invariants (emergency stays high priority; `allow_minor` only low priority + low risk + non-emergency; valid subcategories/skills/qualifications; cannot deactivate category with active requests → 409 `CATEGORY_IN_USE`); institutions create/update; runtime settings GET/PATCH (typed, validated, positive-only keys, bounded `matching_radius_km`); audit logs and admin actions filters.
- Admin actions (`admin_actions`) and general audit events (`audit_logs`) are separate: actions are privileged interventions (suspend, restore, points adjust/reverse, dispute/safety resolution, SOS escalate/resolve, category/setting/institution changes), while audit logs record broad data access/mutations including IP/user-agent/actor.

## 6. Data layer and portability

- Models use portable abstractions in `app/db/types.py`: `UTCDateTime` (UTC handling; `DATETIME(6)` on MySQL, plain timestamp on SQLite), `JSONType` (MySQL `JSON`, SQLite `JSON`), `enum_type()` (VARCHAR enums storing `.value`). UUID PKs via `Uuid(as_uuid=True)` stored as `CHAR(32)` on MySQL.
- Production/staging uses **MySQL 8.4 LTS via PyMySQL** (`mysql+pymysql://`). No PostGIS.
- **Spatial query path** (`app/repositories/matching.py`): every backend uses a latitude/longitude bounding-box prefilter in SQL (`latitude BETWEEN … AND longitude BETWEEN …`, backed by composite B-tree indexes) followed by a Haversine distance computation and radius filter in Python. This is the same code path on MySQL and SQLite. Composite indexes:
  - `ix_request_locations_coords (latitude, longitude)`
  - `ix_volunteer_profiles_location (current_lat, current_lng)`
  - `ix_sos_events_coords (latitude, longitude)`
- **Single active assignment invariant:** `assignments.active_request_id` is a VIRTUAL generated column — `CASE WHEN status IN ('assigned','in_progress','awaiting_confirmation','disputed') THEN request_id ELSE NULL END` — with unique index `uq_assignments_active_request`. MySQL permits multiple `NULL`s in a unique index, so only active assignments conflict. Offer selection also locks the request row (`SELECT … FOR UPDATE`) inside the transaction. This replaces the PostgreSQL partial unique index. It is declared **VIRTUAL** (`Computed(..., persisted=False)`): on MySQL 8.4.13 InnoDB, `STORED` was rejected with error 1215 alongside the `request_id → help_requests.id ON DELETE CASCADE` foreign key, while VIRTUAL still blocks a duplicate active insert (error 1062) and allows a parent delete to cascade. Both were verified on live MySQL.
- Alembic autogenerate parity is verified on SQLite (`alembic check` reports no diff). The same migration ran against live MySQL 8.4.13 in the Compose stack (`alembic current` = `0001_initial_schema (head)`, 38 application tables + `alembic_version`). Live checks confirmed the VIRTUAL generated column + unique index, FK actions, and that all 54 timestamp defaults are `CURRENT_TIMESTAMP(6)`.
- Concurrency: row-level locks (`SELECT … FOR UPDATE`, `SKIP LOCKED` for outbox claiming) are used in selection/assignment/refresh-token/outbox paths. SQLite tests run single-threaded; the live MySQL smoke verified lock contention (`SELECT … FOR UPDATE` in a second session blocked until `innodb_lock_wait_timeout`, error 1205) and that two sessions using `FOR UPDATE SKIP LOCKED` over two pending outbox rows claim distinct rows. This is correctness verification on a small fixture, not a load test.

## 7. Private storage and malware scanning

`app/services/storage.py` abstracts storage:

- **Upload flow:** authenticated caller requests a presigned upload URL for a specific purpose/key (`verifications/{verification_id}/documents/...`, task proof photos). Client uploads directly to storage, then calls a `complete` endpoint. The service records metadata (content type, size, sha256) and validates content type/extension/size (`MAX_DOCUMENT_SIZE_BYTES`, `MAX_PROOF_PHOTOS`). Upload URLs are short-lived (`UPLOAD_URL_TTL_SECONDS`, default 900).
- **Backends:** `STORAGE_BACKEND=s3` uses boto3 presigned PUT/GET against any S3-compatible endpoint (MinIO configured in Compose); `STORAGE_BACKEND=local` serves HMAC-signed PUT/GET at `/api/v1/storage/local/{key:path}` for dev/tests (HMAC key derived from `JWT_SECRET`). Raw buckets are private; downloads are issued as short-lived signed URLs to authorized callers (owner/reviewer/admin). Presigned uploads add `ServerSideEncryption` / `x-amz-server-side-encryption` when `S3_SERVER_SIDE_ENCRYPTION` is set; `infrastructure/env.example` and Compose default to `AES256`, backed by the bundled MinIO's built-in single-key KMS (`MINIO_KMS_SECRET_KEY`, a local/dev key only — use a managed KMS/KES in production). The header is part of the SigV4 signed headers, so with SSE enabled a presigned PUT without `x-amz-server-side-encryption` is rejected by the storage provider. Verified live against MinIO in Compose: presigned PUT, unsigned GET denied (403/404), presigned GET for an authorized admin returns byte-identical content; and with SSE on, the ticket signs `x-amz-server-side-encryption=AES256`, a PUT without the header returns 400, `HEAD` reports `ServerSideEncryption=AES256`, the presigned GET is byte-identical, and the SSE test object is deleted. Losing the KMS key makes encrypted objects unreadable, so back up key material with the data. TLS termination is a deployment-layer concern.
- **Malware scanning:** `MALWARE_SCANNER=clamav` streams bytes to ClamAV (`CLAMAV_HOST/PORT/TIMEOUT`) using the `zINSTREAM` protocol; `none` marks uploads clean for dev/tests only. Verified live against ClamAV in Compose: a clean PNG returned `stream: OK`; the EICAR test file returned `stream: Eicar-Test-Signature FOUND` → `scan_status=infected`, submission rejected with 422 `DOCUMENT_NOT_READY`, infected object deleted, and a `verification.document_rejected` notification created. The same hook is used for task proof photos (clean proof verified live).
- **Proofs** are attached to assignments; finishing requires at least one acceptable proof photo when `task_proof_required` is enabled (`PROOF_REQUIRED` otherwise). Proof photos accept JPEG/PNG/WebP only, up to 10 MB each and `MAX_PROOF_PHOTOS` (3) per task; verification documents may be images/PDF within `MAX_DOCUMENT_SIZE_BYTES` (5 MB default).

## 8. AI classification

`app/ai/` defines a provider interface and schemas:

- `provider.py` implements an OpenAI-compatible chat/completions call using `httpx` with timeout/retry (`AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`), returning structured JSON (category slug, subcategory, priority tier, urgency, required skills, risk indicators, professional-assistance flag, clarification question, explanation, confidence).
- `fallback.py` is a deterministic keyword/rule classifier using the seeded category catalog; it is always available and is used when `AI_PROVIDER=disabled`, when the provider errors/times out/returns invalid JSON, or when validation rejects the model output.
- Post-processing (`classifier.py`):
  - validates the suggested category/subcategory against the active taxonomy,
  - **priority floor:** final tier = max(category tier, AI/fallback tier); if the category is an emergency (`is_emergency`), priority is forced `high` and emergency risk/qualification handling applies — AI can never lower an emergency,
  - sets emergency flags and `professional_assistance_recommended` when risk indicators imply medical/emergency situations,
  - persists `ai_classifications` with provider/model/fallback flag/raw output/confidence for audit.
- LLM calls are advisory; requests require valid category selection and safety validation remains server-side. **Live LLM verified locally (Compose `llm` profile, Ollama `qwen2.5:1.5b`):** with `AI_PROVIDER=openai_compatible`, `AI_BASE_URL=http://ollama:11434/v1`, `AI_API_KEY=ollama`, `AI_MODEL=qwen2.5:1.5b`, `AI_TIMEOUT_SECONDS=120` (Compose now forwards `AI_TIMEOUT_SECONDS` and `AI_MAX_RETRIES`; defaults 12 s / 1), `scripts/live_llm_check.py` called `POST /api/v1/ai/classify` twice and asserted the persisted `ai_classifications` rows had `provider=openai_compatible`, `model=qwen2.5:1.5b`, `fallback_used=false`. The emergency text ("severe chest pain and cannot breathe") returned `medical_emergency`, priority `high`, urgency `critical`, risks `severe_chest_pain`/`breathing_difficulty`/`possible_medical_emergency`, `professional_assistance_recommended=true`, explanation mentioning `112` (23.0 s). The benign electrical text (fan sparks/buzzes) was accepted as LLM output but sanitisation merged `possible_medical_emergency` into the risks and forced `medical_emergency` / `high` / confidence 0.75 with the override note "Emergency keywords detected; reclassified as a medical emergency." (150.4 s). Ollama used ~2.6 GiB RAM when loaded; the model is a small 1.5B one running on CPU, so latency and classification quality are not production-representative. No hosted provider key was verified; after the check `.env` was restored to `AI_PROVIDER=disabled` (model remains in the `ollama_data` volume). Tests cover disabled/fallback and a mocked provider contract.

## 9. Notifications, push, outbox and realtime

### In-app notifications

`app/services/notifications.py`:

- Every notification row belongs to one account, with `type`, `title`, `body`, JSON `data`, and `read_at`.
- **Preference gates:** defaults (all true) in `Account.notification_preferences`, merged with defaults. `in_app=false` suppresses notification record creation entirely. `push_enabled` and group switches (`sos_alerts`, `request_updates`, `verification_updates`, `rewards`, `safety_updates`, `account_updates`, `admin_alerts`) control push eligibility per notification type prefix. Type-to-group mapping is in `app/services/notifications.py`.
- API: paginated inbox with `unread_only`, mark one read (idempotent, foreign → 404), mark all read, GET/PUT preferences (PUT replaces the document; unknown fields rejected 422), device registration/list/deactivation.

### Push devices and outbox

- Devices (`push_devices`): platform `android|ios`, provider `expo` (only; Expo relays to FCM/APNs on-device — no direct FCM SDK), token (unique globally, never echoed back), optional `device_id`, `is_active`, `failure_count`. Re-registering a token for the same account refreshes it; registering an existing token from another account moves ownership to that account (logout/login on shared device). Delete deactivates; re-registering reactivates.
- When a notification is created, if push is allowed for that account/type, an `outbox_messages` row with topic `push.notification` and payload `{"notification_id": "..."}` is inserted in the same DB transaction. Realtime events enqueue topic `realtime.event` with `{event, data, account_ids}`. Trusted contact SOS hand-offs enqueue `sos.trusted_contact`.
- **Dispatcher** (`app/notifications/dispatcher.py::process_outbox_batch`): claims pending due messages with `FOR UPDATE SKIP LOCKED` on MySQL, marks `processing`, increments `attempts`, routes by topic. Caller owns commit. Summary `{processed, done, retried, failed}`.
  - `push.notification`: loads notification/account, re-checks account status and preferences, loads active devices, builds `PushMessage`s, calls the provider sender (`ExpoPushSender` batches of 100 via HTTPS to Expo's push API; `LogPushSender` logs; tests inject `RecordingSender`). With `PUSH_PROVIDER=log` the dispatcher uses the log sender and records deliveries as sent for local development. Records a `notification_deliveries` row per device attempt (status `sent` / `failed` / `invalid_token`, error, attempts, sent_at). Success resets device `failure_count`; invalid token deactivates device immediately; transient failures increment `failure_count` and deactivate at 10 consecutive failures. Also reflects delivery outcome on linked `sos_alert_recipients` rows.
  - `realtime.event`: there is **no Redis and no WebSocket broadcast bridge**. The outbox row is acknowledged and marked done with stats `{"realtime_polled": 1}`; clients poll the REST notification endpoints. Verified live: `realtime.event` rows reached `done`.
  - `sos.trusted_contact`: **no SMS gateway is integrated.** The dispatcher logs a warning (`sos.trusted_contact not delivered (no SMS gateway integrated): sos=...`) and completes the job with `{"sms_skipped_no_gateway": 1}` — **no SMS is sent or claimed**. Verified live: the row reached `done` with `last_error=NULL` and the worker logged the warning; no delivery row is created.
  - **Expo live check:** in the live stack the worker called the real Expo push endpoint (`https://exp.host/--/api/v2/push/send`) with a synthetic dummy token. Expo rejected the token as unregistered; the dispatcher recorded `notification_deliveries.provider=expo, status=invalid_token` (with Expo's error text), mirrored `invalid_token` onto the recipient row, and deactivated the device (`is_active=0`, `failure_count=1`). Real delivery to a device through a valid Expo project token was not verified.
  - Unknown topic / malformed payload: treated as failure; retried with backoff `min(3600, 15 * 2^(attempts-1))` seconds until `outbox_max_attempts` (default 5) then marked `failed`.
- Finished (`done`/`failed`) outbox rows older than 14 days are pruned by the worker (`prune_finished_outbox`). Delivery rows remain attached to notifications.

## 10. Rate limiting and abuse controls

- `app/core/rate_limit.py`: fixed-window limiter keyed by `{scope}:{uid-or-IP}`. Buckets live in memory in the API process (lock-protected dict with periodic sweep); there is no Redis or shared store. **Limits apply per API process** — with multiple API replicas each counts independently, so enforce global limits at the ingress/proxy if you scale out. Verified live with `RATE_LIMIT_ENABLED=true`: public certificate verification (60/60s per IP) returned `429 RATE_LIMITED` + `Retry-After` on the 60th counted request.
- Disabled entirely when `RATE_LIMIT_ENABLED=false` (tests default; Compose/dev default `true`).
- Over-limit raises `RateLimitError` → HTTP 429 with envelope code `RATE_LIMITED`, `Retry-After` header (seconds), and no `WWW-Authenticate`; message tells the client when to retry.
- Example route definitions (limits set in router dependencies): login 10/60s, refresh 30/60s, registration 20/60s, dev token 30/60s, deletion request 5/60s, safety report creation 10/60s, SOS creation 10/60s, certificate verification 60/60s, public taxonomy 120/60s. The dependency runs before the handler, so even rejected (404/409) requests consume the caller's bucket.

## 11. Observability and operations

- **Health:** `GET /health` liveness (no dependencies); `GET /health/ready` executes `SELECT 1` against the DB and returns 503 `not_ready` on failure. Both were verified live against the Compose API container.
- **Metrics:** `METRICS_ENABLED=true` exposes `GET /metrics` in Prometheus text format (request counts/latency/in-flight etc.); `reset_metrics()` for tests.
- **Logging:** configurable level/JSON via `LOG_LEVEL`/`LOG_JSON`; request ID and client IP propagated via contextvars; push tokens truncated in logs.
- **CLI & worker:** see README; worker runs maintenance sweeps in a committed transaction, then one outbox batch in its own transaction. `WORKER_POLL_SECONDS` (clamped 1–300, default 5) controls loop idle. Rate-limit buckets are process-local and reset on restart.
- **Runtime settings:** `platform_settings` table overrides defaults in `app/services/settings.py` (matching radius/weights, request expiry, proof requirement, SOS thresholds, points config, leaderboard threshold, outbox attempts). Admin PATCH validates type, positivity and bounds; updates write `admin_actions` + audit.

## 12. Deployment notes

- **Production requirements:** `ENVIRONMENT=production`, `DEBUG=false`, `DATABASE_URL=mysql+pymysql://…`, `AUTH_PROVIDER=password`, strong `JWT_SECRET` (≥32 chars, non-default), `STORAGE_BACKEND=s3`, `PUSH_PROVIDER=expo`, `MALWARE_SCANNER=clamav`; `ENABLE_DOCS` defaults off in production. Run one API replica unless rate limiting is enforced at the proxy.
- **Migrations:** run `alembic upgrade head` before serving (Dockerfile CMD does this; in multi-replica environments prefer a separate migration job/init container to avoid concurrent upgrades).
- **Worker:** run at least one worker replica for outbox delivery and scheduled maintenance; `FOR UPDATE SKIP LOCKED` permits multiple workers on MySQL. Outbox delivery is at-least-once from the queue perspective; delivery rows/invalid-token handling are idempotent enough for retries but push providers may deduplicate poorly — monitor.
- **Compose:** `infrastructure/compose.yaml` wires MySQL 8.4, MinIO + bucket bootstrap (built-in single-key KMS enabling SSE-S3), optional ClamAV (profile `scanner`), optional Ollama (profile `llm`), API and worker (no Redis/Firebase services). It was run here with `docker compose --profile scanner up --build -d`: all five services became healthy, migrations applied, and `infrastructure/scripts/live_smoke.py` passed **28/28** checks. `S3_SERVER_SIDE_ENCRYPTION=AES256` is on by default; ClamAV is enabled via `MALWARE_SCANNER=clamav` and profile `scanner`.
- **Still unverified / environment-dependent:** real Expo device delivery (requires a real Expo project/device token), a hosted LLM provider API key (the local Ollama path was verified with a small CPU model only), production KMS operations (key rotation/escrow, managed KMS/KES, TLS), and production-scale concurrency/load behaviour on MySQL. No SMS gateway is integrated, so trusted-contact SOS delivery over SMS is not available. Validate production paths in a staging environment before launch.

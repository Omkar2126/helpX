# HelpX Backend — API Reference

All feature endpoints are versioned under **`/api/v1`** and mounted from `backend/app/api/v1/router.py`. Interactive OpenAPI docs are served at `/docs` (Swagger UI) and `/openapi.json` when `ENABLE_DOCS` is not disabled (it defaults to on outside production).

- **REST operations:** 120 (`APIRoute`) across 105 paths in 12 REST router modules (plus the WebSocket module) in `app/api/v1/` (wired together by `router.py`). Confirmed from `/openapi.json` and the live smoke check.
- **WebSocket:** 1 endpoint, `GET /api/v1/ws`.
- **Service endpoints:** `GET /health`, `GET /health/ready`, `GET /metrics`.

## Conventions

### Authentication

- Protected routes require `Authorization: Bearer <token>`.
- Every request reloads the `Account` from the database (`accounts.auth_subject` == token `sub`/`uid`). Account status is enforced: `suspended` → 403 `ACCOUNT_SUSPENDED` (details include `reason`, `suspended_until`); `pending_deletion` → allowed on `/auth/*` self-service routes (login, refresh, me, logout, deletion status/cancel) but normal app routes return 403 `ACCOUNT_PENDING_DELETION`; deleted/unregistered → 401 `ACCOUNT_NOT_REGISTERED`.
- Tokens with `auth_time` before `Account.tokens_valid_after` are rejected with 401 `TOKEN_REVOKED` (logout, suspension and refresh-token reuse bump this value).
- Missing/invalid tokens return 401 with a `WWW-Authenticate: Bearer` header. Malformed/tampered/wrong-type tokens → 401 `INVALID_TOKEN`; expired JWTs → 401 `TOKEN_EXPIRED`.

**Token providers** (`AUTH_PROVIDER`):

| Value | Use | How tokens are obtained |
| --- | --- | --- |
| `password` (default) | Production/staging | `POST /api/v1/auth/register` (creates account + credential, returns a token pair) or `POST /api/v1/auth/login` with `{email, password}` returns `{access_token, refresh_token, token_type, expires_in, refresh_expires_in}`. Access tokens are HS256 JWTs signed with `JWT_SECRET` (default 15-minute TTL); refresh tokens are opaque random strings stored only as SHA-256 hashes. `POST /api/v1/auth/refresh` rotates them. |
| `local` | Development/tests only | `POST /api/v1/auth/dev/token` with `{"uid": "...", ...}` mints an HS256 token signed with `LOCAL_JWT_SECRET` (min 32 chars). The endpoint exists only when `AUTH_PROVIDER=local` and `ENVIRONMENT != production`; in password mode it returns 403 `LOCAL_AUTH_DISABLED`. Rate-limited 30/60s. |

**Registration flow:** in password mode call `POST /api/v1/auth/register` **without** a bearer token and include `role` (`citizen` or `volunteer`), `email` and `password` (8–72 chars; optional `phone`, `full_name`, `preferred_language`, plus role-specific fields). The response (`201`) is the session payload (`account`, `verification`, profiles, `permissions`, `notification_preferences`) plus `tokens`. Missing `email`/`password` → 422 `EMAIL_REQUIRED`/`PASSWORD_REQUIRED`; duplicate email/phone → 409 `EMAIL_IN_USE`/`PHONE_IN_USE`. In local mode, authenticate with the dev token, then `POST /api/v1/auth/register` binds the account to the token's UID and returns no `tokens` block. Volunteers are `pending` until an approved volunteer verification; citizens need approved identity verification before creating help requests. Staff accounts (`admin`, `institution_reviewer`) are created with the CLI (`python -m app.cli create-admin --email … --password …`), not via the API.

**Session rotation and reuse detection:**

- `POST /api/v1/auth/refresh` takes `{"refresh_token": "..."}` and returns a fresh `TokenPair`; the presented token row is marked `revoked_reason="rotated"` and linked to its successor in the same `family_id`.
- Presenting an already-rotated token again returns 401 `REFRESH_TOKEN_REUSED` and revokes the entire token family **and every refresh token of the account**, bumps `tokens_valid_after` (outstanding access tokens return 401 `TOKEN_REVOKED`) and writes an `account.refresh_token_reuse_detected` audit row.
- Unknown, malformed, wrong-kind or logged-out/compromised refresh tokens return 401 `INVALID_REFRESH_TOKEN`; expired rows return 401 `REFRESH_TOKEN_EXPIRED`.
- `POST /api/v1/auth/logout` revokes all refresh tokens and bumps `tokens_valid_after`; the user must sign in again.
- Login with wrong password, unknown email or deleted account all return the same generic 401 `INVALID_CREDENTIALS`. Suspended accounts return 403 `ACCOUNT_SUSPENDED`. `pending_deletion` accounts may still log in and refresh so they can cancel deletion.

### Error envelope

All application, validation, HTTP and unexpected errors use:

```json
{
  "error": {
    "code": "OFFER_EXISTS",
    "message": "You already have an active offer on this request.",
    "details": {},
    "request_id": "b1f0c0d2-..."
  }
}
```

| HTTP | Typical `code` values | Notes |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` (non-body), `INVALID_PRIORITY`, `INVALID_SUBCATEGORIES`, `INVALID_SKILL`, `INVALID_QUALIFICATION`, `INVALID_SETTING`, `MINOR_NOT_PERMITTED`, `OWN_PHONE`, `PROOF_REQUIRED`, … | Business-rule violations |
| 401 | `UNAUTHENTICATED`, `INVALID_TOKEN`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`, `ACCOUNT_NOT_REGISTERED`, `INVALID_CREDENTIALS`, `INVALID_REFRESH_TOKEN`, `REFRESH_TOKEN_EXPIRED`, `REFRESH_TOKEN_REUSED` | `WWW-Authenticate: Bearer` header added |
| 403 | `FORBIDDEN`, `ROLE_FORBIDDEN`, `ACCOUNT_SUSPENDED`, `ACCOUNT_PENDING_DELETION`, `LOCAL_AUTH_DISABLED`, `VERIFICATION_REQUIRED`, `NOT_ELIGIBLE`, … | `ACCOUNT_SUSPENDED` details: `{reason, suspended_until}` |
| 404 | `*_NOT_FOUND` (`REQUEST_NOT_FOUND`, `OFFER_NOT_FOUND`, `NOTIFICATION_NOT_FOUND`, `DEVICE_NOT_FOUND`, `ASSIGNMENT_NOT_FOUND`, `ACCOUNT_NOT_FOUND`, `INSTITUTION_NOT_FOUND`, `CATEGORY_NOT_FOUND`), `NOT_FOUND` | Foreign resources are hidden as 404 |
| 409 | `EMAIL_IN_USE`, `PHONE_IN_USE`, `OFFER_EXISTS`, `OFFER_NOT_PENDING`, `OFFER_NOT_ALLOWED`, `NO_ACTIVE_ASSIGNMENT`, `DISPUTE_EXISTS`, `ALREADY_RESOLVED`, `SELF_REPORT`, `ALREADY_SUSPENDED`, `NOT_SUSPENDED`, `INSTITUTION_EXISTS`, `CATEGORY_IN_USE`, `ACTIVE_SOS_EXISTS`, `SOS_NOT_ACTIVE`, `REWARD_TASK_REQUIREMENT`, `INSUFFICIENT_POINTS`, … | State conflicts; exact codes are asserted in tests |
| 413 | `PAYLOAD_TOO_LARGE` | JSON body over `MAX_JSON_BODY_BYTES` (default 1 MiB) |
| 422 | `VALIDATION_ERROR`, `EMAIL_REQUIRED`, `PASSWORD_REQUIRED`, `INVALID_PASSWORD` | Pydantic request/query validation; `details` lists field errors |
| 429 | `RATE_LIMITED` | Includes `Retry-After` header (seconds) |
| 500 | `INTERNAL_ERROR` | Generic message; real cause logged with `request_id` |
| 503 | `SERVICE_UNAVAILABLE` / readiness `not_ready` | Readiness probe when DB is unreachable |

### Headers, payloads, pagination

- `X-Request-ID` is accepted (validated characters) or generated per request and echoed on responses; it also appears in error envelopes and logs.
- JSON only. Request bodies are capped (`MAX_JSON_BODY_BYTES`).
- Security headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`, `Cache-Control: no-store` on API paths, and HSTS in production.
- CORS allowed origins: `CORS_ORIGINS`. Allowed hosts: `ALLOWED_HOSTS` (`*` disables TrustedHost).
- List endpoints that paginate return `{"items": [...], "total": N, "page": P, "page_size": S}` (notifications also include `unread`). `page >= 1`, `page_size` is bounded (default 20, max 100 unless documented).
- IDs are UUID strings. Timestamps are ISO-8601 UTC.
- Location privacy: request/volunteer/SOS payloads expose rounded **public** coordinates to non-privileged viewers; exact coordinates are only returned to the owner, admins, and the selected/acknowledging volunteer. Volunteer public cards never include phone numbers or raw push tokens.

### Rate limits

Fixed-window per identity (authenticated account, else client IP). Disabled when `RATE_LIMIT_ENABLED=false`. Buckets are held **in each API process's memory** (no Redis); run one API replica or enforce global limits at the proxy when scaling out.

| Scope | Limit | Where |
| --- | --- | --- |
| `auth.login` | 10 / 60s | `POST /auth/login` |
| `auth.refresh` | 30 / 60s | `POST /auth/refresh` |
| `auth.dev_token` | 30 / 60s | `POST /auth/dev/token` (local mode) |
| `auth.register` | 20 / 60s | `POST /auth/register` |
| `auth.deletion` | 5 / 60s | `POST /auth/account/deletion` |
| `taxonomy.*` (institutions/categories/skills/category) | 120 / 60s each, per IP for unauthenticated | Public taxonomy GETs |
| `ai.classify` | 30 / 60s | `POST /ai/classify` |
| `requests.create` | 20 / 60s | `POST /requests` |
| `verification.create` / `verification.submit` | 20 / 60s | verification create/submit |
| `verification.document_upload` / `_complete` | 30 / 60s | document upload URL / complete |
| `qualification.create` | 20 / 60s | `POST /volunteer/qualifications` |
| `volunteer.feed` | 120 / 60s | `GET /volunteer/requests/nearby` |
| `volunteer.offer` | 30 / 60s | `POST /volunteer/requests/{id}/offers` |
| `task.proof_upload` | 30 / 60s | proof upload URL |
| `rewards.redeem` | 20 / 60s | `POST /volunteer/rewards/{code}/redeem` |
| `certificates.verify` | 60 / 60s | public certificate verify |
| `volunteer.leaderboard` | 60 / 60s | leaderboard |
| `safety.report` | 10 / 60s | `POST /safety/reports` |
| `sos.create` | 10 / 60s | `POST /sos` |
| `sos.acknowledge` | 30 / 60s | `POST /sos/recipients/{id}/acknowledge` |

> Rate-limit counters are consumed before handler-level 404/409 outcomes. `Retry-After` is set on 429 responses. The backend issues its own email/password credentials (no external OTP/identity provider); registration requires `email` + `password`, login failures are generic (`INVALID_CREDENTIALS`) and auth routes are rate-limited.

## WebSocket

### `GET /api/v1/ws?token=<bearer token>` (WebSocket upgrade)

- Authenticates the token with the same verifier, account status and `tokens_valid_after` checks. On missing/invalid/revoked/expired token or suspended/deleted account the server closes with code **4401**.
- On success sends a connected frame: `{"type": "connected", "account_id": "...", "server_time": "..."}`.
- Answers JSON `{"type": "ping"}` with `{"type": "pong", "server_time": "..."}` and plain-text `PING` with `pong`; ignores unknown chatter/malformed JSON without closing.
- **Limitation:** this endpoint is currently a heartbeat/connection-auth surface. There is **no broadcast bridge** that pushes database events to connected sockets. Realtime outbox rows (`topic=realtime.event`) are acknowledged and marked done without publishing (no Redis); clients should poll `/api/v1/notifications`. Do not assume real-time delivery over the socket.

## Endpoint reference

Legend: auth column shows required role(s); "public" = no bearer token required. "Owner/party" means service-level object authorization applies (foreign IDs return 404).

### Service endpoints (not under `/api/v1`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | public | Liveness: `{status, service, version, environment, time}` |
| GET | `/health/ready` | public | Runs `SELECT 1`; returns 200 `{status: "ready", database: "ok"}` or 503 |
| GET | `/metrics` | public* | Prometheus text metrics (when `METRICS_ENABLED=true`). Restrict at the proxy in production. |

### Authentication and account (`app/api/v1/auth.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/dev/token` | public (local mode only) | Mint a local HS256 token for a UID. 403 `LOCAL_AUTH_DISABLED` when `AUTH_PROVIDER=password`; blocked in production. |
| POST | `/api/v1/auth/register` | public (password mode) / bearer (local mode) | Password mode: body requires `role` (`citizen`/`volunteer`), `email`, `password` (8–72 chars) and optional `phone`; creates account + profile + credential and returns `201` session payload with `tokens`. Local mode: binds the account to the bearer token's UID and returns no `tokens`. |
| POST | `/api/v1/auth/login` | public | Body `{email, password}` → `TokenPair` (`access_token`, `refresh_token`, `token_type: bearer`, `expires_in`, `refresh_expires_in`). Generic 401 `INVALID_CREDENTIALS`; 403 `ACCOUNT_SUSPENDED`. |
| POST | `/api/v1/auth/refresh` | public (refresh token in body) | Body `{refresh_token}` → rotated `TokenPair`. 401 `INVALID_REFRESH_TOKEN` / `REFRESH_TOKEN_EXPIRED` / `REFRESH_TOKEN_REUSED` (reuse revokes the whole account's sessions). |
| GET | `/api/v1/auth/me` | any active or pending-deletion account | Current account, role, profile summary, verification status, permissions. |
| PATCH | `/api/v1/auth/me` | any active account | Update basic details (`full_name`, `preferred_language`; citizen `date_of_birth`/`locality`/`city`/`state`; volunteer `city`). |
| POST | `/api/v1/auth/logout` | any active account | Revoke all refresh tokens and bump `tokens_valid_after` (revokes outstanding access tokens). |
| GET | `/api/v1/auth/account/deletion` | any active account | Current deletion request status. |
| POST | `/api/v1/auth/account/deletion` | any active account | Request deletion → `pending_deletion`, grace window `ACCOUNT_DELETION_GRACE_DAYS` (default 14). |
| POST | `/api/v1/auth/account/deletion/cancel` | any active account | Cancel pending deletion before purge. |

### Taxonomy (`app/api/v1/taxonomy.py`) — public

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/institutions` | public | Active institutions (for selecting college/centre on verification). |
| GET | `/api/v1/categories` | public | Active help categories with priority tier, risk level, emergency flag, subcategories, requirements, points difficulty. Inactive categories are excluded. |
| GET | `/api/v1/categories/skills` | public | Active skill catalog. |
| GET | `/api/v1/categories/{slug}` | public | One category by slug (404 `CATEGORY_NOT_FOUND`). |

### AI classification (`app/api/v1/ai.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/ai/classify` | bearer (any active account) | Suggest category, subcategory, `priority_tier`, urgency, required skills, risk indicators, professional-assistance flag, clarification question, explanation, confidence, `fallback_used`. Persists `ai_classifications`. Priority is floored by the category tier and emergencies can never be lowered. Advisory only — requests are validated again on creation. |

### Verification and qualifications (`app/api/v1/verifications.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/verifications/me` | bearer | My latest verification application (or none) with documents metadata. |
| POST | `/api/v1/verifications/me` | bearer | Create/update draft application: role, `volunteer_type`, `document_type`, `institution_id`, guardian fields for minors. |
| POST | `/api/v1/verifications/{verification_id}/documents/upload-url` | owner | Request a short-lived signed upload URL (local HMAC or S3 presigned) with content-type/size rules. |
| POST | `/api/v1/verifications/documents/{document_id}/complete` | owner | Confirm upload finished; validates metadata, optionally scans for malware, records `scan_status`. |
| POST | `/api/v1/verifications/{verification_id}/submit` | owner | Submit for review → `pending`; notifies reviewers/admins. |
| GET | `/api/v1/volunteer/qualifications` | volunteer | My qualifications and statuses. |
| POST | `/api/v1/volunteer/qualifications` | volunteer | Submit a qualification for review (e.g. medical/electrical/childcare). |
| GET | `/api/v1/admin/verifications` | admin (`institution_reviewer`: own institution queue only) | List verification applications, filter by status. |
| GET | `/api/v1/admin/verifications/{verification_id}` | admin / reviewer bound to the same institution | Application detail + documents metadata. |
| GET | `/api/v1/admin/verifications/{verification_id}/documents/{document_id}/download-url` | admin / bound reviewer | Short-lived signed download URL. Access is audited. |
| POST | `/api/v1/admin/verifications/{verification_id}/decision` | admin / bound reviewer | Approve, reject, or request resubmission. On volunteer approval assigns human-readable `volunteer_code` (`HX-V-…`). |
| POST | `/api/v1/admin/verifications/{verification_id}/revoke` | admin | Revoke an approved verification. |
| GET | `/api/v1/admin/qualifications` | admin | Pending volunteer qualifications. |
| POST | `/api/v1/admin/qualifications/{qualification_id}/review` | admin | Approve/reject a qualification. |

### Help requests (`app/api/v1/requests.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/requests` | citizen (approved identity verification) | Create a draft or submit a request. Requires active category; disabled categories are rejected. Priority is max(category tier, requested/AI tier); emergency categories force `high`. |
| GET | `/api/v1/requests` | citizen (owner) | List my requests with status filter and pagination. |
| GET | `/api/v1/requests/{request_id}` | owner citizen | Detail with exact location and requester info. Volunteers use `/volunteer/requests/{id}` (feed detail) or task endpoints; admins use `/admin/requests/{id}`. Foreign/unknown → 404 `REQUEST_NOT_FOUND`. |
| PATCH | `/api/v1/requests/{request_id}` | owner | Edit while `draft`, `open`, or `offers_received`. |
| POST | `/api/v1/requests/{request_id}/submit` | owner | Submit a draft with location + category; sets expiry (`request_expiry_hours`), broadcasts to top matched volunteers. |
| POST | `/api/v1/requests/{request_id}/cancel` | owner citizen | Cancel while no active assignment (else 409 `ACTIVE_ASSIGNMENT_EXISTS`; ask the volunteer to cancel or open a dispute). Pending offers become withdrawn/canceled and volunteers are notified; already closed requests → 409 `REQUEST_CLOSED`. |
| GET | `/api/v1/requests/{request_id}/offers` | owner | Offers on my request with volunteer public card (`account_id`, `first_name`, `volunteer_code`, `completed_tasks_count`, rating; no phone). |
| POST | `/api/v1/requests/{request_id}/select-volunteer` | owner | Select a pending offer → `{assignment: ...}`. Other pending offers become `rejected` (notified `offer.not_selected`). Rejects non-pending offers with 409 `OFFER_NOT_PENDING`; previous rejected/selected volunteers cannot re-offer (`OFFER_NOT_ALLOWED`). |
| GET | `/api/v1/requests/{request_id}/events` | owner, admin, or a volunteer who offered on / worked on the request | Auditable request timeline. Foreign → 404. |
| POST | `/api/v1/requests/{request_id}/confirm-completion` | owner | Confirm the volunteer finished. Finalizes completion, awards points/badges unless emergency/high-priority points are disabled. Citizen self-confirmed completion does not send redundant `request.completed` / `task.completion_confirmed` notifications to themselves. |
| POST | `/api/v1/requests/{request_id}/feedback` | owner (after completion) | One feedback per assignment: `rating` 1–5, optional `comment`, `safety_issue_flag`. Award bonus points per config (default 5★ → +5, 4★ → +2); safety flag skips bonus and opens a high-severity safety report. |
| GET | `/api/v1/requests/{request_id}/feedback` | owner citizen | View the feedback left for this request (409 `FEEDBACK_NOT_FOUND` if none yet). |
| POST | `/api/v1/requests/{request_id}/dispute` | owner or currently assigned volunteer | Open a dispute (reason ≥ 10 chars). Requires active/awaiting-confirmation assignment (409 `NO_ACTIVE_ASSIGNMENT`), one open dispute per request (409 `DISPUTE_EXISTS`). Sets assignment/request `disputed`, notifies counterparty + admins. |
| GET | `/api/v1/disputes/me` | bearer | Disputes I raised or am party to. |
| GET | `/api/v1/disputes/{dispute_id}` | party or admin | Dispute detail (foreign → 404). |

### Volunteer profile, discovery and offers (`app/api/v1/volunteer.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/volunteer/profile` | volunteer | My profile including `volunteer_code`, `is_minor`, skills, availability, opt-ins, ratings/task counts. |
| PATCH | `/api/v1/volunteer/profile` | volunteer | Update profile: availability, service radius, `sos_opt_in`, `leaderboard_opt_in`, city, languages. Minors cannot opt in to SOS or leaderboard (400/403). |
| PUT | `/api/v1/volunteer/skills` | volunteer | Replace my skills. |
| GET | `/api/v1/volunteer/availability` | volunteer | Weekly availability slots. |
| PUT | `/api/v1/volunteer/availability` | volunteer | Replace weekly availability slots. |
| PUT | `/api/v1/volunteer/location` | volunteer | Update current location for matching (`current_lat/current_lng`, optional city). |
| GET | `/api/v1/volunteer/requests/nearby` | approved volunteer | Eligible nearby request feed within service radius. Only public rounded coordinates, removed requester PII, eligibility filters (category risk/minor, qualifications, skills, emergency, workload cap). |
| GET | `/api/v1/volunteer/requests/{request_id}` | approved volunteer | Eligible request detail (public coordinates; requester contact details are not shown before assignment / are gated). |
| POST | `/api/v1/volunteer/requests/{request_id}/offers` | approved volunteer | Express interest (optional message). 409 `OFFER_EXISTS` if an active offer already exists; re-offer after withdrawal reuses the same row. |
| DELETE | `/api/v1/volunteer/offers/{offer_id}` | offer owner | Withdraw a pending offer (409 `OFFER_NOT_PENDING` otherwise). |
| GET | `/api/v1/volunteer/tasks` | volunteer | My assignments (active + history). |
| GET | `/api/v1/volunteer/tasks/{assignment_id}` | assigned volunteer | Task detail. **Only after assignment** does this include requester details and exact location. |
| POST | `/api/v1/volunteer/tasks/{assignment_id}/start` | assigned volunteer | `assigned → in_progress`. |
| POST | `/api/v1/volunteer/tasks/{assignment_id}/proofs/upload-url` | assigned volunteer | Request a signed upload URL for a photo proof (JPEG/PNG/WebP, ≤ 10 MB, max `MAX_PROOF_PHOTOS` = 3 per task; only while `in_progress`). Returns `{proof_id, upload_url, method, headers, expires_in}`. |
| POST | `/api/v1/volunteer/tasks/{assignment_id}/proofs/{proof_id}/complete` | assigned volunteer | Confirm upload finished: checks the stored object exists, is non-empty and ≤ 10 MB, runs optional malware scan, records `scan_status` (idempotent if already processed; infected files are deleted and reported). |
| POST | `/api/v1/volunteer/tasks/{assignment_id}/finish` | assigned volunteer | Mark work finished. When `task_proof_required` is on (default) at least one completed proof is required, else 400 `PROOF_REQUIRED`. Moves to `awaiting_confirmation` and notifies the citizen. |
| POST | `/api/v1/volunteer/tasks/{assignment_id}/cancel` | assigned volunteer | Cancel before completion with a reason; assignment `canceled`, request reopens to `open` with a fresh expiry. |
| GET | `/api/v1/volunteer/leaderboard` | public | Opted-in, verification-approved adults ranked by completed tasks; shortened display names (`"Vikram V."`). `note` explains who is shown. Query `limit` 1–100 (default 50). |

> `/api/v1/volunteer/rewards` and `/api/v1/volunteer/leaderboard` are readable without a bearer token for the volunteer app's browsable catalog/leaderboard; they expose no private data.

### Points, rewards and certificates (`app/api/v1/rewards.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/volunteer/points` | volunteer | Summary `{balance, lifetime_earned, completed_tasks, active_tasks, badges, certificates_count, recent_transactions}`. |
| GET | `/api/v1/volunteer/rewards` | public | Active reward catalog (`code`, `title`, `description`, `points_cost`, `requires_min_tasks`, `is_active`, `sort_order`). |
| POST | `/api/v1/volunteer/rewards/{code}/redeem` | volunteer | Redeem a reward/certificate (201, returns the issued certificate). Checks `requires_min_tasks` (409 `REWARD_TASK_REQUIREMENT`) and balance (409 `INSUFFICIENT_POINTS`), writes a negative `redemption` ledger row and issues `volunteer_certificates` with a verifiable `certificate_no`. Unknown/inactive code → 404 `REWARD_NOT_FOUND`. |
| GET | `/api/v1/volunteer/certificates` | volunteer | My issued certificates, paginated. |
| GET | `/api/v1/certificates/verify/{certificate_no}` | public | Public verification of a certificate number (rate-limited): `{certificate_no, valid, title, recipient_display_name, issued_at, status, message}`. Unknown numbers return 200 with `valid: false` and a message. |

### SOS (`app/api/v1/sos.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/sos` | citizen | Raise an SOS: `consent_given=true` required (validated), `category`, optional `description`, `latitude`/`longitude`, optional `address_text`. Non-citizen roles → 403 `ROLE_FORBIDDEN`. Extra payload fields such as `authorities_notified` are rejected (422). One active SOS per citizen (`ACTIVE_SOS_EXISTS`, 409). Always returns `official_emergency_number` (default `112`). |
| GET | `/api/v1/sos/me` | owner | My SOS history. |
| GET | `/api/v1/sos/{sos_id}` | owner citizen | SOS detail for the owner (volunteers use the alert endpoints; admins use `/admin/sos/{id}`). Foreign → 404. |
| POST | `/api/v1/sos/{sos_id}/cancel` | owner | Cancel while active; notifies alerted volunteers. |
| GET | `/api/v1/volunteer/sos/alerts` | volunteer | Alerts assigned to me (paginated). |
| GET | `/api/v1/volunteer/sos/alerts/{recipient_id}` | recipient volunteer | Alert detail. Before acknowledgement exact location and citizen identity are hidden; after acknowledgement they are revealed to the acknowledging volunteer. |
| POST | `/api/v1/sos/recipients/{recipient_id}/acknowledge` | recipient volunteer | Acknowledge the alert (marks recipient `acknowledged`, SOS `acknowledged` unless already `escalated`, expires other recipients' alerts, notifies citizen). Non-active → 409 `SOS_NOT_ACTIVE`. |

### Safety reports and trusted contacts (`app/api/v1/safety.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/safety/reports` | citizen or volunteer | File a report (`category`, `description`, optional `reported_account_id`, `request_id`, `assignment_id`). Self-report → 409 `SELF_REPORT`; unknown account → 404 `ACCOUNT_NOT_FOUND`; foreign/unknown assignment → 404 `ASSIGNMENT_NOT_FOUND`. Notifies admins. |
| GET | `/api/v1/safety/reports/me` | reporter | My reports and resolution notes. |
| GET | `/api/v1/trusted-contacts` | any active account | List my trusted contacts (max 5). |
| POST | `/api/v1/trusted-contacts` | any active account | Add a contact (E.164 phone; own phone rejected 400 `OWN_PHONE`; cap 5). |
| PATCH | `/api/v1/trusted-contacts/{contact_id}` | owner | Update name/label/`notify_on_sos`. |
| DELETE | `/api/v1/trusted-contacts/{contact_id}` | owner | Remove. |

### Notifications and push devices (`app/api/v1/notifications.py`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/notifications` | any active account | Inbox `{items, total, page, page_size, unread}`; `unread_only=true` supported. |
| POST | `/api/v1/notifications/{notification_id}/read` | owner | Mark one read (idempotent; foreign/unknown 404 `NOTIFICATION_NOT_FOUND`). |
| POST | `/api/v1/notifications/read-all` | any active account | Marks all unread; returns `code: "READ_ALL"`, message `Marked N notification(s) as read.` |
| GET | `/api/v1/notifications/preferences` | any active account | Merged preferences document (9 keys). |
| PUT | `/api/v1/notifications/preferences` | any active account | Replace whole document. Keys: `push_enabled`, `in_app`, `sos_alerts`, `request_updates`, `verification_updates`, `rewards`, `safety_updates`, `account_updates`, `admin_alerts` (all default `true`). Extra/wrong-type fields → 422. `in_app=false` mutes the inbox entirely (no rows created). |
| GET | `/api/v1/devices` | any active account | My active devices (`id, platform, provider, device_id, is_active, failure_count, last_seen_at`; never the token). |
| POST | `/api/v1/devices` | any active account | Register/rotate an Expo push token (201). `provider` must be `expo`. Same token+account refreshes row; same token from another account moves ownership to the caller; deactivated rows are reactivated on re-registration. |
| DELETE | `/api/v1/devices/{device_id}` | owner | Deactivate device; returns `code: "DEVICE_DEACTIVATED"`. Foreign/unknown → 404 `DEVICE_NOT_FOUND`. |

Notification types (prefixes map to preference groups in `app/services/notifications.py`): `verification.*`, `qualification.*`, `request.*` (`request.new_offer`, `request.volunteer_selected`, `request.canceled`, `request.reopened`, …), `offer.not_selected`, `task.*` (`task.awaiting_confirmation`, completion updates), `dispute.opened`, `dispute.resolved`, `points.*`, `badge.*`, `sos.*`, `safety.report_resolved`, `account.suspended`, `account.restored`, `admin.*`. Push jobs are enqueued only when `push_enabled` and the matching group switch are true (except `admin_alerts` group for admin notifications).

### Local storage (`app/api/v1/storage_local.py`) — development `STORAGE_BACKEND=local` only

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| PUT | `/api/v1/storage/local/{key:path}` | HMAC-signed URL query params | Upload bytes to a signed local key. |
| GET | `/api/v1/storage/local/{key:path}` | HMAC-signed URL query params | Download from a signed local key. |

With `STORAGE_BACKEND=s3`, uploads/downloads go directly to S3/MinIO via presigned URLs returned by the verification/proof endpoints; these local routes are not used.

### Admin console (`app/api/v1/admin.py`) — role `admin` unless noted

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/admin/dashboard` | admin | Counts and operational snapshot (accounts, requests by status, active SOS, pending verifications, open reports/disputes, etc.). |
| GET | `/api/v1/admin/accounts` | admin | Search/filter accounts (role, status, query), paginated. |
| GET | `/api/v1/admin/accounts/{account_id}` | admin | Account detail with roles, status, suspension info, verification summary. |
| POST | `/api/v1/admin/accounts/{account_id}/suspend` | admin | Suspend non-staff account. Body `{reason (3–500), suspend_for_hours? (1–8760)}`. Staff targets → 403 `ROLE_FORBIDDEN`; already suspended → 409 `ALREADY_SUSPENDED`. Revokes tokens, disables volunteer availability/SOS opt-in, withdraws pending offers (and returns affected requests to `open` when no pending offers remain), notifies account, writes admin action + audit. |
| POST | `/api/v1/admin/accounts/{account_id}/restore` | admin | Lift suspension. Body `{reason (3–500)}`. 409 `NOT_SUSPENDED` if not suspended. Notifies account; old tokens stay revoked. |
| GET | `/api/v1/admin/requests` | admin | Monitor all requests (status, `priority_tier` filters), paginated. |
| GET | `/api/v1/admin/requests/{request_id}` | admin | Full request detail (exact location allowed for admins). |
| GET | `/api/v1/admin/requests/{request_id}/matching` | admin | Matching preview: ranked eligible volunteers and exclusion reasons. |
| GET | `/api/v1/admin/assignments/{assignment_id}` | admin | Assignment detail. |
| POST | `/api/v1/admin/assignments/{assignment_id}/reverse-points` | admin | Reverse award/feedback points once (`reverse:<assignment_id>` reference), audited. |
| POST | `/api/v1/admin/volunteers/{volunteer_id}/points/adjust` | admin | Manual adjustment (positive or negative, not below zero); `adjust:<uuid>` ledger reference, audited. |
| GET | `/api/v1/admin/sos` | admin | Monitor SOS events (status filter). |
| GET | `/api/v1/admin/sos/{sos_id}` | admin | SOS detail with recipients/delivery status. |
| POST | `/api/v1/admin/sos/{sos_id}/escalate` | admin | Manually escalate. Body `{note (3–300), authorities_notified (bool, default false)}`. Setting `authorities_notified=true` records `authorities_notified_at`/`authorities_note`. **Only this endpoint can set `authorities_notified`.** |
| POST | `/api/v1/admin/sos/{sos_id}/resolve` | admin | Resolve an active SOS. Body `{outcome_note (3–500)}`. Notifies citizen and acknowledging volunteer. |
| GET | `/api/v1/admin/safety-reports` | admin | List reports, filter by `status`. |
| POST | `/api/v1/admin/safety-reports/{report_id}/resolve` | admin | Body `{status: resolved|dismissed, resolution_note (≥3), suspend_reported_account?, suspend_reason?}`. 409 `ALREADY_RESOLVED` on repeat. Notifies reporter `safety.report_resolved`; writes admin action. |
| GET | `/api/v1/admin/disputes` | admin | List disputes by status. |
| POST | `/api/v1/admin/disputes/{dispute_id}/resolve` | admin | Body `{outcome: complete_task|cancel_task|reopen, resolution_note (3–1000)}`. 409 `ALREADY_RESOLVED` on repeat. Notifies both parties `dispute.resolved`; records event and admin action. `reopen` reopens request to `open` with new `expires_at` and rejects pending offers. |
| GET | `/api/v1/admin/categories` | admin | All categories (including inactive). |
| PATCH | `/api/v1/admin/categories/{category_id}` | admin | Update category fields with invariant checks: emergency ⇒ high priority/no minors; `allow_minor` only for low priority + low risk + non-emergency (`MINOR_NOT_PERMITTED`); valid subcategories/skills/qualifications; cannot deactivate with active requests (`CATEGORY_IN_USE`). |
| GET | `/api/v1/admin/institutions` | admin | List institutions. |
| POST | `/api/v1/admin/institutions` | admin | Create institution (duplicate name → 409 `INSTITUTION_EXISTS`). |
| PATCH | `/api/v1/admin/institutions/{institution_id}` | admin | Update institution (404 `INSTITUTION_NOT_FOUND`). |
| GET | `/api/v1/admin/settings` | admin | Typed runtime settings: list of `{key, value, default, type, description, is_override}`. |
| PATCH | `/api/v1/admin/settings/{key}` | admin | Override one setting (typed/positive/bounded). Errors `UNKNOWN_SETTING`, `INVALID_SETTING`. Audited. |
| GET | `/api/v1/admin/actions` | admin | Admin action log; exact filters `entity_type` and `action`, paginated. |
| GET | `/api/v1/admin/audit-logs` | admin | Audit log with `action` prefix filter and entity filters, paginated. |

## Runtime settings keys (admin-configurable)

Defaults in `app/services/settings.py`; overrides in `platform_settings`. Use `GET /api/v1/admin/settings` for the authoritative typed list.

- **Matching:** `matching_radius_km` (10.0), `max_matching_radius_km` (50.0), `max_active_tasks_per_volunteer` (3), `request_broadcast_limit` (20), `weight_distance` (40.0), `weight_skills` (25.0), `weight_experience` (15.0), `weight_rating` (10.0), `weight_availability` (10.0).
- **Requests:** `request_expiry_hours` (72), `offer_expiry_hours` (24), `task_proof_required` (true).
- **SOS:** `sos_radius_km` (5.0), `sos_ack_timeout_seconds` (120), `sos_expiry_minutes` (120), `sos_max_recipients` (20), `sos_min_completed_tasks` (1), `sos_min_volunteer_rating` (0.0; disables rating floor), `default_official_emergency_number` ("112").
- **Points:** `points_base` (10), `points_per_10_minutes` (1), `points_duration_cap_minutes` (120), `points_difficulty_medium` (5), `points_difficulty_high` (10), `points_task_cap` (40), `points_feedback_bonus_5` (5), `points_feedback_bonus_4` (2), `points_disabled_for_emergency` (true).
- **Verification / rewards / worker:** `verification_validity_days` (730), `leaderboard_min_tasks` (0), `outbox_max_attempts` (5).

## Contract notes / deliberate behaviours

- Selecting an offer returns `{"assignment": {...}}`; the other pending offers are closed as `rejected`.
- Re-offering after withdrawal reuses the same offer row (unique `(request_id, volunteer_id)`). A volunteer whose offer was rejected/selected on a request cannot offer again (`OFFER_NOT_ALLOWED`).
- Reopening a disputed request rejects pending offers; the old selected assignment remains historical and cannot be reused.
- Account suspension notification is delivered before lockout; restore notification is sent after restore. Old access tokens fail with `TOKEN_REVOKED` / suspended 403 while suspended, and old refresh tokens fail with `INVALID_REFRESH_TOKEN`; after restore the user must sign in again.
- Suspension by admin is limited to non-staff accounts; reviewer accounts are bound to their institution for verification queue and document access.
- Citizen self-service completion confirmation does not send the citizen a redundant `task.completion_confirmed` / `request.completed` notification.
- Saved search/preferences for notifications use a full-document PUT (no partial merge).

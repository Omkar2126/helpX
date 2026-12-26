# HelpX

**Backend:** a production-oriented FastAPI backend for **HelpX**, an AI-assisted community assistance and emergency volunteer coordination platform. It connects citizens who need help with verified nearby volunteers, adds a safety-first SOS workflow, points/rewards, and an admin/institution-reviewer console API.

**Frontend:** a React client for the three apps (citizen, volunteer, admin console) lives in [`frontend/`](frontend/README.md). It is **connected to the backend** through a small fetch client ([`frontend/src/lib/api.ts`](frontend/src/lib/api.ts)): email/password sign-in with rotating refresh tokens, requests/offers/tasks, SOS, verifications, points/rewards, the admin console, and document/proof uploads via the backend's pre-signed storage. Only the JWT session and an in-progress request draft are kept in `localStorage`. There is no SMS gateway and no real push transport wired to the UI, and certificate PDFs are rendered client-side. See [Frontend](#frontend) and [`frontend/README.md`](frontend/README.md).

> **Scope:** the backend in `backend/` exposes the flow the apps need under `/api/v1` (see [`docs/api.md`](docs/api.md)); the React app in `frontend/` calls it directly (fetch client in [`frontend/src/lib/api.ts`](frontend/src/lib/api.ts)).

[![Python 3.11](https://img.shields.io/badge/python-3.11+-3776AB.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg)](https://fastapi.tiangolo.com/)

## Status at a glance

| Area | State |
| --- | --- |
| REST API v1 (120 operations across 105 paths in 12 REST router modules + WebSocket), 38-table schema, Alembic migration | Implemented and running live in the Compose stack |
| Built-in email/password auth (bcrypt), HS256 JWT access tokens, rotating hashed refresh tokens with reuse detection, RBAC, object-level authorization | Implemented; tests on SQLite and live smoke on MySQL |
| Request → offer → assignment → task proof → confirmation → points → rewards | Implemented; tests on SQLite and live smoke (MinIO + ClamAV + MySQL) |
| SOS workflow (volunteer alerts, acknowledgement privacy, escalation, admin authority flag) | Implemented; tests on SQLite and live smoke |
| Safety reports, trusted contacts, disputes, admin console | Implemented and covered by tests |
| Notifications inbox, preferences, Expo push devices, transactional outbox + worker | Implemented and tested; live Expo HTTPS call + invalid-token handling verified with a synthetic token; **real device delivery unverified**. No SMS gateway is integrated: trusted-contact SOS hand-offs are queued and completed as an explicit skip (nothing claims delivery) |
| OpenAI-compatible LLM classification + deterministic fallback | Implemented and tested; **live LLM call verified locally** against the optional Ollama profile (`qwen2.5:1.5b` via `http://ollama:11434/v1`) — both `/ai/classify` calls stored `provider=openai_compatible`, `fallback_used=false`, and the emergency text was classified `medical_emergency`/`high` with 112 guidance; a hosted provider API key was not verified |
| Automated tests | **102 tests / 15 modules passing** locally on Windows + Python 3.11.9 (SQLite) |
| MySQL 8.4 runtime | Migration applied on live MySQL 8.4.13; generated-column uniqueness (1062), row-lock contention (1205), `SKIP LOCKED`, `DATETIME(6)` defaults and location indexes verified live; synthetic 200k-request benchmark confirms the geo indexes are chosen naturally (warm medians 16.7 / 97.3 / 17.5 ms) |
| Docker Compose stack | Ran here: `db`, `minio`, `clamav`, `api`, `worker` healthy with SSE-S3 on; **28/28 live smoke checks passed** |
| MySQL / S3 / ClamAV / Expo transport / rate limiter integration | Verified live via `infrastructure/scripts/live_smoke.py` (including SSE-S3); real device push remains unverified; no SMS gateway is integrated |
| Frontend (`frontend/`) | React 19 + TypeScript + Vite 7 SPA covering the role chooser and all citizen/volunteer/admin screens. **Connected to the FastAPI backend** via a fetch client (`frontend/src/lib/api.ts`): password auth with rotating refresh tokens, requests/offers/tasks, SOS, verifications, points/rewards, the admin console and pre-signed document/proof uploads. Session tokens persist in `localStorage`; push/SMS are not integrated. `npm run typecheck` and `npm run build` pass |
| End-to-end UI ↔ API integration | **Implemented.** The frontend calls `/api/v1` end-to-end (auth, requests, offers, tasks/proofs, SOS, points/rewards, admin); no browser-only demo data layer remains. Exercised in a browser against the local backend; no automated frontend test suite is checked in |

See [Verified vs unverified](#verified-vs-unverified) for the honest breakdown.

## Tech stack

- **Python 3.11**, **FastAPI 0.115**, **SQLAlchemy 2.0** (sync sessions), **Alembic**, **Pydantic v2 / pydantic-settings**
- **MySQL 8.4 LTS + PyMySQL** (`mysql+pymysql://`) for production/staging; **SQLite** fallback for tests and quick local trials
- **Built-in auth** (no external identity provider): email/password registration and login, bcrypt password hashes, short-lived HS256 JWT access tokens and opaque rotating refresh tokens stored as SHA-256 hashes in MySQL; refresh-token reuse revokes the account's sessions. `AUTH_PROVIDER=local` exposes `POST /auth/dev/token` for development/tests only
- **S3-compatible private storage** (AWS S3, MinIO, R2) or local HMAC-signed storage for development, with optional **SSE-S3 (`AES256`)** on presigned uploads (enabled by default; bundled MinIO uses its built-in single-key KMS for local dev, use a managed KMS/KES in production)
- **ClamAV** hook for uploaded document/proof malware scanning (`none` in dev)
- **Expo Push** sender behind an outbox dispatcher (no direct FCM SDK; Expo relays notifications to FCM/APNs on-device)
- **Trusted-contact SOS hand-offs:** queued as `sos.trusted_contact` outbox jobs; **no SMS gateway is integrated**, so the worker logs the hand-off and completes the job as an explicit skip (`sms_skipped_no_gateway`) without claiming any message was sent
- **OpenAI-compatible LLM** classification with a deterministic rules fallback that can never downgrade an emergency
- **No Redis:** rate limiting is an in-process fixed-window limiter per API replica; the outbox is polled from the database by the worker
- **No Firebase / PostGIS:** spatial queries use plain `latitude`/`longitude` columns with B-tree indexes, a bounding-box prefilter and a Haversine calculation

## Repository layout

```text
.
├── main.md / dev.md              Original product and engineering briefs
├── README.md
├── infrastructure/
│   ├── compose.yaml              MySQL 8.4, MinIO (KMS/SSE), optional ClamAV, optional Ollama, API, worker
│   ├── env.example               Compose/deployment environment template
│   └── scripts/
│       ├── live_smoke.py         28-check live integration smoke test (run inside the API container)
│       ├── live_llm_check.py     Live LLM classification check (Ollama profile or any OpenAI-compatible provider)
│       └── benchmark_matching.py Synthetic MySQL scale benchmark for geo queries (uses bench_* clones)
├── docs/
│   ├── architecture.md           Components, security model, outbox, worker, deployment
│   ├── database.md               38 tables, conventions, relationships, indexes
│   ├── api.md                    Auth, errors, pagination, full endpoint reference
│   └── flow-mapping.md           Traceability from main.md/dev.md/flow diagram → code
├── frontend/                       React 19 + TypeScript + Vite 7 client for the FastAPI backend
│   ├── README.md                   Screens, seeded accounts, what is (and isn't) integrated, QA notes
│   ├── package.json                Scripts: dev / build / preview / typecheck
│   ├── index.html, vite.config.ts, tsconfig.json
│   └── src/
│       ├── App.tsx                 Routes, role guards, scroll restoration
│       ├── pages/                  RoleGate, Welcome, citizen/*, volunteer/*, admin/*, shared/*
│       ├── components/             Shared UI + shells, RequestCard, MapPicker, UploadBox, AlertPopup, StatusTimeline…
│       ├── store/                  Zustand store calling the API (`useAppStore.ts`); session in localStorage (`helpx.session.v2`)
│       ├── data/                   Static catalogue mirrored from the backend taxonomy
│       ├── lib/                    API fetch client, backend type mirrors, mappers, rules classifier, certificate PDF
│       └── styles/                 Custom CSS design system + responsive rules
└── backend/
    ├── alembic/                  Migration environment + 0001_initial_schema
    ├── app/
    │   ├── main.py               FastAPI app, middleware, error handlers, health/metrics
    │   ├── api/v1/               Versioned routers (12 REST router modules + ws.py, wired by router.py)
    │   ├── services/             Business logic, authorization, points ledger, SOS, admin, auth
    │   ├── models/               SQLAlchemy models (38 tables, incl. refresh_tokens)
    │   ├── schemas/              Pydantic request/response models
    │   ├── repositories/         Matching/filter queries (bounding box + haversine)
    │   ├── ai/                   Classifier provider + deterministic fallback
    │   ├── notifications/        Expo/log push senders + transactional outbox dispatcher
    │   ├── workers/run_worker.py Periodic maintenance + outbox polling loop
    │   ├── core/                 Config, errors, security (JWT/bcrypt), rate limit, middleware, metrics
    │   ├── cli.py                seed / create-admin / maintenance / worker
    │   └── seed_data.py          Taxonomy, institutions, badges, reward catalog
    ├── tests/                    15 pytest modules (102 tests)
    ├── Dockerfile
    ├── requirements.txt / requirements-dev.txt
    ├── pyproject.toml
    └── .env.example
```

## Frontend

`frontend/` is the working React 19 + TypeScript + Vite 7 client for the **Citizen app**, **Volunteer app** and **Admin console** (React Router 7, Zustand, lucide-react, jsPDF and a custom CSS design system). It talks to the FastAPI backend through a small fetch client ([`frontend/src/lib/api.ts`](frontend/src/lib/api.ts)). Screen-by-screen notes are in [`frontend/README.md`](frontend/README.md).

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # set VITE_API_BASE_URL, e.g. http://localhost:8001/api/v1
npm run dev        # http://localhost:5173  (role chooser -> Citizen / Volunteer / Admin console)
npm run typecheck  # tsc -b
npm run build      # production build in frontend/dist
```

- **Backend wiring:** sign-up and sign-in with email + password (`POST /auth/register`, `/auth/login`), rotating refresh tokens with single-flight refresh on `401`, and logout. The citizen/volunteer/admin screens read and write real data over `/api/v1` (requests, offers, assignments/tasks, proofs, SOS, verifications, points/rewards/certificates, reports, disputes and the admin console), and documents/proofs upload through the backend's pre-signed tickets.
- **Session storage:** JWTs live in `localStorage` under `helpx.session.v2`; an in-progress request draft and dismissed SOS alerts are also kept locally. There is no whole-store demo snapshot.
- **Seeded demo accounts** (created by `python -m app.cli seed`): citizens `citizen01@helpx.dev` … `citizen15@helpx.dev`, volunteers `volunteer01@helpx.dev` … `volunteer31@helpx.dev`, and admins `admin@helpx.org` / `ops@helpx.org` / `safety@helpx.org` — password `helpx-demo-123`.
- **AI review:** the citizen review screen uses the built-in deterministic keyword classifier in [`frontend/src/lib/ai.ts`](frontend/src/lib/ai.ts) with an emergency floor; the backend exposes the same advisory contract at `POST /api/v1/ai/classify`.
- **Still local / not integrated:**
  - **SMS:** no SMS gateway exists in this project; nothing sends a text.
  - **Push:** the notification inbox reads the backend notifications API, but no real push transport is wired to the UI.
  - **Certificates:** previewed and downloaded client-side with jsPDF from backend certificate records.
  - **Realtime:** a WebSocket heartbeat reports availability presence only; there is no server-side realtime broadcast.
- **Safety/privacy rules enforced in the UI:** emergency wording or the medical-emergency category is intercepted before matching and sent to SOS with a one-tap **Call 112**; the UI never claims police/ambulance/fire were notified (only an admin's manually logged call note can record that authorities were contacted); AI ranks offers but the citizen confirms; volunteers see first name + approximate area until the citizen confirms an offer, then exact address/phone unlock only for the confirmed volunteer; photo proof is opt-in and face-free.
- **Not delivered in the frontend:** no automated test suite is checked into the repo, no on-device mobile build, and no accessibility audit. See [`frontend/README.md`](frontend/README.md) for the full list.

## Quick start (local, no Docker required)

### Option A — SQLite quick trial (fastest)

The test suite and local smoke runs use SQLite. Spatial queries use the same bounding-box + haversine path as MySQL (there is no PostGIS-specific SQL anywhere), so **SQLite is for development/tests only**; use MySQL for staging/production.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

Copy-Item .env.example .env
# Edit backend/.env for a zero-service local run:
#   ENVIRONMENT=development
#   DATABASE_URL=sqlite:///./var/dev.db
#   AUTH_PROVIDER=password           (or "local" to use /auth/dev/token)
#   JWT_SECRET=<any 32+ character random string>
#   STORAGE_BACKEND=local
#   MALWARE_SCANNER=none
#   PUSH_PROVIDER=log
#   AI_PROVIDER=disabled
#   RATE_LIMIT_ENABLED=false

New-Item -ItemType Directory -Force var\storage | Out-Null

python -m alembic -c alembic.ini upgrade head
python -m app.cli seed
python -m app.cli create-admin --email admin@example.org --password "<strong-password>" --name "Dev Admin"

# Terminal 1: API (interactive docs at http://localhost:8000/docs)
python -m uvicorn app.main:app --reload --port 8000

# Terminal 2 (optional): outbox dispatcher + maintenance loop
python -m app.cli maintenance
```

In password mode, citizens/volunteers register with `POST /api/v1/auth/register` (`email` + `password`) and log in with `POST /api/v1/auth/login`. With `AUTH_PROVIDER=local` (development/tests only), `POST /api/v1/auth/dev/token` mints a local bearer token for a UID. See `docs/api.md`.

### Option B — MySQL 8.4 LTS + MinIO (recommended for dev/staging parity)

Start a MySQL 8.4 server and MinIO (for example with the provided Compose stack, or your own services), point `backend/.env` at them, then run migrations and start the API and worker:

```powershell
cd backend
Copy-Item .env.example .env
# Set DATABASE_URL=mysql+pymysql://helpx:helpx@<host>:3306/helpx?charset=utf8mb4
# Set AUTH_PROVIDER=password, JWT_SECRET=<strong 32+ char secret>, etc.
# Set STORAGE_BACKEND=s3 + S3_ENDPOINT_URL/S3_BUCKET/S3_ACCESS_KEY_ID/S3_SECRET_ACCESS_KEY
#           S3_SERVER_SIDE_ENCRYPTION=AES256 only for S3 providers with SSE-S3/KMS (Compose MinIO does)
# Optional: MALWARE_SCANNER=clamav + CLAMAV_HOST/PORT, AI_PROVIDER=openai_compatible + AI_API_KEY,
#           PUSH_PROVIDER=expo + EXPO_ACCESS_TOKEN

python -m alembic -c alembic.ini upgrade head
python -m app.cli seed
python -m app.cli create-admin --email admin@example.org --password "<strong-password>" --name "Admin Name"
python -m app.cli create-admin --email reviewer@example.org --password "<strong-password>" --name "Reviewer Name" --role institution_reviewer --institution "<institution name or UUID>"

python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
# Separate process:
python -m app.workers.run_worker
```

`ALEMBIC_DATABASE_URL` overrides `DATABASE_URL` for operator tooling. `create-admin` reads the password from `--password` or an interactive prompt (non-interactive runs without `--password` exit with code 2).

### Option C — Docker Compose stack

`infrastructure/compose.yaml` defines:

| Service | Purpose |
| --- | --- |
| `db` | `mysql:8.4` (utf8mb4) |
| `minio` + `createbuckets` | S3-compatible private document storage, automatic bucket creation, built-in single-key KMS enabling SSE-S3 (local dev key) |
| `clamav` (profile `scanner`) | Optional malware scanner (`docker compose --profile scanner up -d`) |
| `ollama` + `ollama-pull` (profile `llm`) | Optional local LLM for live AI classification; OpenAI-compatible endpoint at `http://ollama:11434/v1` |
| `api` | Builds `backend/Dockerfile`; runs `alembic upgrade head` then Uvicorn on port 8000 |
| `worker` | Same image; runs `python -m app.workers.run_worker` |

```powershell
cd infrastructure
Copy-Item env.example .env      # optional: override defaults
docker compose up --build -d
# With malware scanning enabled:
#   set MALWARE_SCANNER=clamav in infrastructure/.env (and CLAMAV_HOST=clamav, CLAMAV_PORT=3310)
#   docker compose --profile scanner up --build -d
# Optional local LLM for live AI classification (no paid API key):
#   docker compose --profile llm up -d ollama
#   docker compose --profile llm run --rm ollama-pull          # pulls OLLAMA_MODEL (default qwen2.5:1.5b)
#   then set in infrastructure/.env:
#     AI_PROVIDER=openai_compatible
#     AI_BASE_URL=http://ollama:11434/v1
#     AI_API_KEY=ollama
#     AI_MODEL=qwen2.5:1.5b
#     AI_TIMEOUT_SECONDS=120
#   and: docker compose up -d api worker
# No SMS gateway is integrated; trusted-contact SOS hand-offs are queued in the
# outbox and completed by the worker as an explicit skip (no SMS is sent).
docker compose logs -f api
```

Compose defaults are for **local development** (`AUTH_PROVIDER=password`, `PUSH_PROVIDER=log`, `MALWARE_SCANNER=none`, `AI_PROVIDER=disabled`, bundled MinIO credentials). `S3_SERVER_SIDE_ENCRYPTION` defaults to `AES256`, backed by the bundled MinIO's built-in single-key KMS (`MINIO_KMS_SECRET_KEY`, a committed local-dev key — never reuse it for real data). For production set `ENVIRONMENT=production`; Settings then refuses to boot unless `DATABASE_URL` uses `mysql+pymysql://`, `AUTH_PROVIDER=password`, `JWT_SECRET` is a strong non-default secret (32+ chars), `STORAGE_BACKEND=s3`, `PUSH_PROVIDER=expo`, `MALWARE_SCANNER=clamav` and `DEBUG=false`. In production supply your own KMS/KES key material (or clear `S3_SERVER_SIDE_ENCRYPTION` only for providers without SSE-S3), and a real `AI_API_KEY`/`AI_BASE_URL`/`AI_MODEL` if LLM classification is wanted. The local Ollama route was verified here on CPU with `qwen2.5:1.5b` (image 8.65 GB; model 986 MB; 2.6 GiB RAM when loaded); first-token latency was 23–150 s on this VM, which is fine for a local check but not for production — use a hosted provider key or a GPU-backed model there. No SMS gateway is integrated.

There is **no Redis** service: rate limits are held in each API process, so run one API replica (or enforce global limits at the proxy) until a shared limiter is added.

> **Verified:** this stack was started here with `docker compose --profile scanner up --build -d` (MySQL 8.4.13, MinIO with SSE-S3, ClamAV, API and worker healthy). The API container applied `0001_initial_schema (head)`, and the live smoke script passed **28/28** checks:
>
> ```powershell
> cd infrastructure
> docker compose exec -T api python -m app.cli seed
> docker compose exec -T api python -m app.cli create-admin --email live-admin@example.org --password "LiveAdminPass!2345" --name "Live Admin"
> Get-Content -Raw -Encoding UTF8 scripts/live_smoke.py | docker compose exec -T api python -
> ```
>
> `LiveAdminPass!2345` is a local-only smoke-test credential; change it for anything non-local. The script logs in as `live-admin@example.org` with that password by default and creates the admin itself if login fails; override with `LIVE_ADMIN_EMAIL` / `LIVE_ADMIN_PASSWORD` when you used different values (running the script with `docker compose exec` has no TTY, so an interactive CLI password prompt cannot be used there). The script expects the seeded reference data; it creates uniquely named test accounts on every run. The bundled MinIO runs a built-in single-key KMS (`MINIO_KMS_SECRET_KEY`) and `S3_SERVER_SIDE_ENCRYPTION=AES256` is on by default, so upload tickets include a signed `x-amz-server-side-encryption: AES256` header and uploads without it are rejected by MinIO; for an S3-compatible provider without SSE-S3, clear `S3_SERVER_SIDE_ENCRYPTION` and the smoke check reports a skipped SSE step instead of failing.

## Operator CLI

All commands are `python -m app.cli <command>` from `backend/` with the same environment/DB configuration as the API:

| Command | Behaviour |
| --- | --- |
| `seed` | Idempotently upserts reference data (4 pilot institutions, 11 categories, skills, badges, 3 reward certificates). Safe to re-run. |
| `create-admin --email EMAIL --name NAME [--password PW] [--role admin\|institution_reviewer] [--institution NAME_OR_UUID] [--phone ...]` | Bootstraps a staff account with a bcrypt password hash. Refuses to overwrite an existing email (exit 1). `institution_reviewer` requires `--institution` (exit 2 if missing, exit 1 if unknown). Writes an `admin.account.bootstrap` audit entry. |
| `maintenance` | Runs one worker tick: expire requests/verifications, SOS auto-escalation/expiry, restore expired suspensions, purge deletion-due accounts, prune finished outbox rows, process one outbox batch. |
| `worker` | Runs the maintenance + outbox loop forever (`WORKER_POLL_SECONDS` default 5). |

## Tests

```powershell
cd backend
python -m pytest                 # 102 tests, SQLite in-memory, no external services
python -m pytest --cov=app        # optional coverage (pytest-cov in requirements-dev.txt)
python -m pytest tests/test_password_auth.py -q --tb=short
python -m pytest tests/test_migration_cli.py -q --tb=short
```

`tests/conftest.py` configures the app before importing it: SQLite, `AUTH_PROVIDER=local`, local HMAC storage in a temp folder, `PUSH_PROVIDER=log`, `MALWARE_SCANNER=none`, `AI_PROVIDER=disabled`, rate limiting off by default (dedicated tests enable it temporarily). `test_password_auth.py` switches to the production-style `AUTH_PROVIDER=password` provider and resets the token-verifier cache per test. `test_migration_cli.py` runs real `alembic` and `python -m app.cli` subprocesses against a temporary SQLite file, including logging in with credentials created by `create-admin`.

The suite covers health/probes, auth/RBAC and object-level authorization, password registration/login/refresh rotation/reuse detection/session revocation, verifications (including minor safeguards), AI classification + emergency floor + fallback, request lifecycle, matching/location privacy, offers/assignments/tasks/proofs, points ledger/badges/rewards/redemptions/certificates/leaderboard, SOS selection/privacy/ack/escalation/expiry, safety reports/trusted contacts/disputes, admin console (accounts, categories, institutions, settings, audit/actions), notifications/preferences/devices/outbox/websocket auth, rate limiting, Alembic/CLI, and a MySQL-dialect compile check for SOS recipient ordering (`NULLS LAST` is unsupported by MySQL 8). The live integration smoke (`infrastructure/scripts/live_smoke.py`), the live LLM check (`infrastructure/scripts/live_llm_check.py`) and the synthetic benchmark (`infrastructure/scripts/benchmark_matching.py`) are separate from pytest and require the Compose stack.

## Security and privacy highlights

- **Built-in auth:** email/password accounts store only bcrypt hashes (`BCRYPT_ROUNDS`, default 12); access tokens are HS256 JWTs signed with `JWT_SECRET` (`ACCESS_TOKEN_TTL_SECONDS`, default 900); refresh tokens are opaque random strings whose SHA-256 hashes are stored in `refresh_tokens` (`REFRESH_TOKEN_TTL_DAYS`, default 30). Refresh rotates the token; replaying an already-rotated token revokes every session for the account and records an audit entry. Every request resolves the account fresh from the DB; `Account.tokens_valid_after` revokes older access tokens on logout and suspension. Login failures return a generic 401 `INVALID_CREDENTIALS`.
- **RBAC + object-level checks:** `citizen`, `volunteer`, `admin`, and institution-bound `institution_reviewer`. Admin routes require admin; reviewers only see verifications/queues for their own institution. Foreign resources generally return `404` to avoid existence leaks.
- **Location privacy:** public/feed/detail views expose rounded public coordinates (`PRIVACY_LOCATION_DECIMALS`, default 3); exact request location is shown only to the requester, admin, or the assigned volunteer after selection. SOS alert views hide the citizen's exact pin and name until the volunteer acknowledges.
- **Minors (16–17):** must be students with an institution, guardian consent and guardian contact; only permitted on `low` priority + `low` risk + `allow_minor` non-emergency categories; blocked from SOS opt-in and leaderboard opt-in.
- **Emergency floor:** AI can raise priority but never lower it below the category tier; emergency categories are always high priority and never gameable with points (points/badges/feedback bonus disabled for emergency/high-priority requests when configured).
- **SOS reality:** official emergency number (`112` by default) is always surfaced in API responses/alerts; the app does not dispatch authorities. `authorities_notified` can only be set to `true` by an admin (`POST /api/v1/admin/sos/{id}/escalate`) with a note; the worker's auto-escalation notifies the citizen and admins only and never sets that flag.
- **No points for emergencies:** governed by `points_disabled_for_emergency` (default `true`) and high-priority checks.
- **Private documents:** uploads use short-lived pre-signed URLs (S3) or HMAC-signed local URLs, content-type/size checks, optional ClamAV scan, optional SSE-S3 (`AES256`, on by default) and private download URLs only for the owner/reviewer. Not public.
- **Push honesty, no SMS gateway:** push deliveries record provider tickets/errors and deactivate invalid tokens. **No SMS gateway is integrated:** trusted-contact SOS hand-offs are queued in the outbox (`sos.trusted_contact`) and completed by the worker as an explicit skip (`sms_skipped_no_gateway`) with a warning log; nothing claims an SMS was sent.
- **Points ledger:** append-only `point_transactions` with unique idempotent references (`award:<assignment>`, `feedback_bonus:<assignment>`, `adjust:<uuid>`, `reverse:<assignment>`, `redeem:<timestamp>:<hex>`); admin adjustments/reversals are audited.
- **Safety and disputes:** safety reports require a description; admins resolve (optionally suspending the reported account); disputes on active/awaiting-confirmation assignments are resolved as `complete_task`, `cancel_task`, or `reopen` with notifications, events and audit trail.
- **HTTP hardening:** request IDs, JSON error envelope, security headers, body size cap, CORS/TrustedHost middleware, Prometheus metrics, in-memory fixed-window rate limiting with `Retry-After`, optional HSTS in production.

## Verified vs unverified

### Verified in this workspace (Windows, Python 3.11.9 + Docker Compose)

- **Full test suite:** **102 passed, 0 failed, 0 errors, 0 skipped** across 15 modules (in-memory SQLite, local auth-mode fixtures, password-mode login/refresh tests, local storage, deterministic AI fallback, fake push sender, outbox skip handling). Includes a MySQL-dialect compile check that SOS recipient ordering does not emit unsupported `NULLS LAST` syntax.
- **Docker Compose stack:** `docker compose --profile scanner up --build -d` started MySQL 8.4.13, MinIO (built-in KMS enabling SSE-S3), ClamAV, API and worker healthy. `alembic current` = `0001_initial_schema (head)`; 38 application tables plus `alembic_version` exist in `helpx`.
- **Live smoke test:** `infrastructure/scripts/live_smoke.py` passed **28/28** checks against the running stack:
  - `/health`, `/health/ready` and `/openapi.json` (105 paths / 120 REST operations).
  - Password auth: register, login, refresh rotation, reuse detection (`401 REFRESH_TOKEN_REUSED` with the successor refresh invalidated), logout revoking access + refresh tokens (`TOKEN_REVOKED` / `INVALID_REFRESH_TOKEN`).
  - Private S3/MinIO storage: presigned PUT upload, unsigned GET denied (`403`/`404`), clean ClamAV scan (`stream: OK`), admin approval, presigned download byte-identical to the upload.
  - SSE-S3 on presigned uploads: the upload ticket signs `x-amz-server-side-encryption: AES256`; a PUT without that header is rejected by MinIO (`400`); a proper PUT reports `ServerSideEncryption=AES256` on `HEAD`; the presigned admin GET is byte-identical; the test object is deleted.
  - ClamAV EICAR detection: `scan_status=infected` (`stream: Eicar-Test-Signature FOUND`), submission rejected with `422 DOCUMENT_NOT_READY`, `verification.document_rejected` notification, infected object deleted.
  - Task flow: request creation; nearby feed; volunteer contact info not exposed in offers; requester details hidden before assignment and visible only to the assigned volunteer (the other volunteer gets `404`); exclusive selection (second selection `409 INVALID_STATUS`); `409 PROOF_REQUIRED` before proof; S3 proof upload + clean scan; finish; citizen confirmation; points ledger award (`+10`); 5★ feedback bonus (`+5`); points → certificate redemption (ledger debit `55 → 5`) and public certificate verification.
  - SOS + outbox worker: official number `112`; `authorities_notified=false`; recipient filtering (an inexperienced adult volunteer was excluded, the experienced opted-in adult volunteer received the alert); admin recipient view; volunteer alert view. The worker called the **real** Expo push endpoint (`https://exp.host/--/api/v2/push/send`) with a synthetic token: Expo answered that the token is not a registered push recipient, recorded as `notification_deliveries.provider=expo, status=invalid_token`, the recipient row mirrored `invalid_token`, and the dummy device was deactivated after `failure_count=1`. Trusted-contact outbox row → `done`, with worker warning `sos.trusted_contact not delivered (no SMS gateway integrated)`: **no SMS gateway is integrated and no SMS is sent**. `realtime.event` rows were marked `done` without broadcasting.
  - Live MySQL: `assignments.active_request_id` is `GENERATED ALWAYS AS (...) VIRTUAL` with unique index `uq_assignments_active_request`; FK rules (`ON DELETE CASCADE` for `request_id`, `ON DELETE SET NULL` for `offer_id`) present; a duplicate active assignment insert failed with `1062` (rolled back); `SELECT … FOR UPDATE` contention timed out with `1205` under a 1s session timeout and succeeded after rollback; two sessions using `FOR UPDATE SKIP LOCKED` on two synthetic outbox rows locked distinct rows; all 54 `CURRENT_TIMESTAMP%` column defaults end in `(6)`; both location indexes exist and matching/feed queries select them naturally as `type=range` (see the synthetic scale benchmark below).
  - In-process rate limiter with `RATE_LIMIT_ENABLED=true`: public certificate verification returned `429 RATE_LIMITED` with `Retry-After: 43` after 60 requests from the same IP in the 60/60s window.
- **Synthetic scale benchmark (`infrastructure/scripts/benchmark_matching.py`, live MySQL 8.4.13):** 200,000 requests, 200,000 locations and 50,000 volunteers (uniform Delhi NCR box), measured inside the Compose network on `bench_*` clone tables (dropped afterwards). Warm medians with the index ignored vs chosen naturally: 5 km bbox `COUNT` **76.1 ms → 16.7 ms** (6,148 matches), nearby open-request feed join + `ORDER BY submitted_at DESC LIMIT 500` **214.2 ms → 97.3 ms**, volunteer bbox candidate ids **36.1 ms → 17.5 ms**. The optimizer chose the composite geo indexes without hints; `FORCE INDEX` gave no benefit. Single-node synthetic sample, not a production capacity guarantee — see `docs/database.md`.
- **Live LLM classification (`infrastructure/scripts/live_llm_check.py`, optional `llm` profile):** with Ollama (`ollama/ollama:latest`, 8.65 GB image) running the `qwen2.5:1.5b` model (986 MB) inside Compose and the API configured for `AI_PROVIDER=openai_compatible`, `AI_BASE_URL=http://ollama:11434/v1`, `AI_API_KEY=ollama`, `AI_MODEL=qwen2.5:1.5b`, `AI_TIMEOUT_SECONDS=120`, both `POST /api/v1/ai/classify` calls returned 200 and stored `ai_classifications` rows with `provider=openai_compatible`, `model=qwen2.5:1.5b`, `fallback_used=false`:
  - Emergency text ("severe chest pain and cannot breathe"): `medical_emergency`, priority `high`, urgency `critical`, risks `severe_chest_pain`/`breathing_difficulty`/`possible_medical_emergency`, `professional_assistance_recommended=true`, explanation tells the citizen to call `112` (23.0 s).
  - Benign electrical text (fan sparks/buzzes): the LLM response was accepted (`fallback_used=false`) but sanitisation merged `possible_medical_emergency` into the risk indicators and forced `medical_emergency` / `high` / confidence `0.75` with the override note "Emergency keywords detected; reclassified as a medical emergency." (150.4 s on CPU). The small 1.5B model ran on this VM's CPU; hosted APIs were not called (no key), and Ollama memory use was ~2.6 GiB while loaded. Latency and classification quality are not production-representative — validate prompts/model on staging.
- **Offline/static checks:** Alembic `upgrade head` and `alembic check` on SQLite plus `ALEMBIC_DATABASE_URL` override; offline MySQL DDL compile (`CREATE TABLE`/`CREATE INDEX` for all 38 tables, no PostGIS/Firebase/JSONB remnants).
- **Other local checks:** operator CLI `seed`, `create-admin` (admin/reviewer/error cases, credential login proof via subprocess), `maintenance`; rate limiter HTTP 429 envelope/headers and per-key isolation; WebSocket `/api/v1/ws` authentication/ping/pong/close and suspension rejection; deterministic AI fallback + mocked LLM provider contract.
- **Frontend (Node 24, Windows, headless Chrome):** `npm run typecheck` and `npm run build` pass in `frontend/`. Scripted DevTools-Protocol walkthroughs (not checked into this repo) visited all 30 public and signed-in routes (32 screenshots, including popup states) at **1440×1000** and **390×844**: **0 console errors and 0 horizontal-overflow pages**. The walkthroughs also exercised modals/bottom-sheets, both onboarding flows, verification pending/rejected/not-started states, the emergency-interception path, offer confirmation, the student-volunteer SOS exclusion, and certificate PDF download. This is UI smoke/visual QA only — there is no checked-in frontend test suite.

### Still **not verified** or not delivered

| Area | Status | What is in place / what is missing |
| --- | --- | --- |
| Real Expo device delivery | **Not verified** | No physical device, no real Expo project/device token, and `EXPO_ACCESS_TOKEN` is empty. The live run proved outbound HTTPS reachability to `exp.host` and correct invalid-token handling; end-to-end delivery through Expo → FCM/APNs needs a real device and EAS project token. |
| Trusted-contact SOS SMS | **Not integrated (removed by request)** | No SMS provider/gateway code exists. Trusted contacts flagged `notify_on_sos=true` still get an outbox `sos.trusted_contact` row, which the worker completes as an explicit skip (`sms_skipped_no_gateway`) and logs `sos.trusted_contact not delivered (no SMS gateway integrated)`; nothing claims an SMS was delivered. Staff/citizens must contact trusted contacts by phone or other channels. |
| Live LLM classification | **Verified locally via Ollama (`qwen2.5:1.5b`); hosted provider unverified** | `scripts/live_llm_check.py` passed against `http://ollama:11434/v1` (both rows `provider=openai_compatible`, `fallback_used=false`; emergency → `medical_emergency`/`high` with 112 guidance). No hosted `AI_API_KEY` was available or called; CPU latency was 23–150 s and the 1.5B model over-classified a benign electrical text under the safety sanitisation. Compose `.env` was restored to `AI_PROVIDER=disabled`; the model stays in the `ollama_data` volume for the `llm` profile. |
| Server-side encryption (SSE/KMS) | **SSE-S3 verified live on bundled MinIO; production KMS unverified** | Compose enables MinIO's built-in single-key KMS (`MINIO_KMS_SECRET_KEY`, local dev key) and defaults `S3_SERVER_SIDE_ENCRYPTION=AES256`; presigned uploads sign `x-amz-server-side-encryption`, uploads without it are rejected (400), objects report `ServerSideEncryption=AES256`, and downloads are byte-identical (smoke step 4b). Production should use managed KMS/KES, key rotation/escrow and TLS; TLS termination is a deployment-layer concern. |
| MySQL performance at scale | **Synthetic 200k-request benchmark passed; production load untested** | `scripts/benchmark_matching.py` on live MySQL 8.4.13 with clone tables: warm medians 16.7 ms (5 km bbox `COUNT`), 97.3 ms (nearby open-request feed join+sort+LIMIT 500), 17.5 ms (volunteer bbox candidates); geo index 2.1–4.6× faster than ignoring it, chosen without hints. Single-node synthetic data; no concurrent load test and no schema/index changes were made based on it — see `docs/database.md` for tuning notes. |
| Multi-replica rate limiting / global limits | **Not implemented** | The limiter is in-process (per API replica). Run one API replica or enforce global limits at the proxy. |
| WebSocket broadcast / realtime push | **Not implemented** | `/api/v1/ws` handles auth and ping/pong only; `realtime.event` outbox rows are marked done without publishing. Clients poll `/notifications` or rely on Expo push. |
| Frontend ↔ backend integration | **Wired; device E2E not done** | The React app in `frontend/` calls `/api/v1` for auth, requests, offers, tasks/proofs, SOS, points/rewards and the admin console (fetch client `frontend/src/lib/api.ts`). It has been exercised in a browser against the local backend, but there is no automated frontend test suite and no on-device mobile build. |

Production readiness for real users still requires a real Expo project/device token, a hosted LLM provider key (or a GPU-backed self-hosted model; the local Ollama route is verified only as a dev check), managed KMS + TLS + secret management, and staging load tests. Trusted-contact SOS delivery needs a separate channel chosen by the operator because no SMS gateway is integrated. The API, schema, business rules and safety invariants are in place, covered by the 102-test SQLite suite, and exercised end-to-end by the 28-check live smoke, the live Ollama LLM check and the synthetic MySQL benchmark on the Compose stack.

The frontend in `frontend/` is a **live client for this backend**: it authenticates and reads/writes real data over `/api/v1`, and uploads through the backend's pre-signed storage. Push/SMS remain unintegrated (no SMS gateway) and certificate PDFs are generated client-side. It is a working app rather than a demo, but it is not accessibility-audited and has no automated test suite.

## Documentation

- [frontend/README.md](frontend/README.md) — frontend client: screens, seeded accounts, what is (and isn't) integrated, QA notes and limitations.
- [docs/architecture.md](docs/architecture.md) — components, data flow, auth/RBAC, storage, outbox, worker, rate limiting, deployment.
- [docs/database.md](docs/database.md) — all 38 tables, conventions, relationships, indexes, generated-column invariant.
- [docs/api.md](docs/api.md) — conventions and full `/api/v1` endpoint reference.
- [docs/flow-mapping.md](docs/flow-mapping.md) — requirement/flow-diagram traceability and deliberate deviations/notes.

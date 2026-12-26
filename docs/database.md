# HelpX Backend — Database Guide

The backend defines **38 tables** with SQLAlchemy 2.0 models in `backend/app/models/` and a single Alembic migration, `backend/alembic/versions/0001_initial_schema.py`.

- **Target database:** MySQL 8.4 LTS via PyMySQL (`mysql+pymysql://…?charset=utf8mb4`); Compose uses `mysql:8.4` (see `infrastructure/compose.yaml`).
- **Test database:** SQLite in memory (`tests/conftest.py`) using the same models and a portable type layer.
- **Primary keys:** UUID (`Uuid(as_uuid=True)`), generated in Python (`uuid4`) so they work identically on MySQL and SQLite; stored as `CHAR(32)` on MySQL.
- **Timestamps:** `created_at` / `updated_at` (where applicable) as timezone-aware UTC (`UTCDateTime`) backed by `DATETIME(6)` on MySQL, with server defaults.
- **Enums:** stored as validated `VARCHAR` values (`enum_type()`), not native `ENUM` types, to keep migrations simple and portable. Values live in `app/models/enums.py`.
- **JSON:** `JSONType` maps to native `JSON` on MySQL and `JSON` on SQLite.
- **Alembic check:** `alembic upgrade head` and `alembic check` are verified on SQLite (`tests/test_migration_cli.py`). The same migration was executed against **live MySQL 8.4.13** in the Compose stack (`alembic current` = `0001_initial_schema (head)`); all 38 application tables plus `alembic_version` were created.
- **No PostGIS.** Spatial queries use plain `latitude`/`longitude` columns with composite B-tree indexes, a bounding-box prefilter and Haversine distance in Python.

## Conventions

- All foreign keys are explicit. Deletion behaviour is chosen per relationship: `CASCADE` for data that is meaningless without its parent (profile rows, location rows, events, offer rows, proof/feedback rows attached to an assignment, notifications, devices, refresh tokens), `SET NULL` for historical audit/history references (actor/reviewer/resolver columns), `RESTRICT` for taxonomy/reward references that must not silently disappear (`help_requests.category_id` when set, `volunteer_certificates.reward_item_id`).
- Unique constraints enforce business invariants at the database level where possible: one account per `auth_subject`, one pending/active offer row per `(request, volunteer)`, one active assignment per request via the generated `assignments.active_request_id` unique index, one feedback per assignment, one award per assignment via `point_transactions.reference`, one certificate per reward redemption, one trusted contact phone per account, one SOS alert per `(sos_event, volunteer)`, one skill/badge/preferred-category per volunteer, and one refresh-token row per SHA-256 token hash.
- Check constraints guard coordinate ranges, ratings (1–5), weekday (0–6), availability time ranges, and non-negative counters/points where declared in the model.
- Status transitions are enforced in services inside a single transaction; MySQL paths use row locks (`SELECT … FOR UPDATE`, and `SKIP LOCKED` for outbox claiming). SQLite tests run single-threaded; live MySQL smoke checks additionally verified lock contention (error 1205 under a 1s `innodb_lock_wait_timeout`) and two sessions claiming distinct outbox rows with `FOR UPDATE SKIP LOCKED`. Not load-tested at scale.
- **Retention / deletion:** accounts are soft-deleted via `deletion_requested_at` / `deletion_scheduled_for` / `deleted_at`; the worker `purge_due_accounts` sweep anonymizes accounts whose grace window passed (`ACCOUNT_DELETION_GRACE_DAYS`, default 14), clears `email`/`phone`/`password_hash`, deletes their `refresh_tokens` rows and sets `auth_subject = "deleted:<id>"`. Finished outbox rows are pruned by `prune_finished_outbox` (14-day window). Expired requests/verifications, SOS escalations/expiry and timed suspensions are swept by the worker maintenance tick.

## Tables by domain

### Identity, accounts, sessions and institutions (7)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `accounts` | One row per authenticated user (citizen, volunteer, admin, institution reviewer). | `auth_subject` (unique index `ix_accounts_auth_subject`; token subject: own UUID for password accounts, external UID for local auth, `deleted:<id>` after purge), `password_hash` (nullable bcrypt hash), `phone` UNIQUE, `email` UNIQUE, `role`, `status` (`active/suspended/pending_deletion/deleted`), `institution_id → institutions.id` (SET NULL; required for `institution_reviewer`), `suspended_reason`, `suspended_at`, `suspended_until`, `tokens_valid_after` (token revocation), `notification_preferences` JSON, `deletion_requested_at`, `deletion_scheduled_for`, `deleted_at`, `last_seen_at`. |
| `refresh_tokens` | Rotating refresh-token sessions for password auth. | `account_id → accounts` (CASCADE), `family_id` (rotation chain), `token_hash` UNIQUE (SHA-256 hex of the opaque token), `expires_at`, `revoked_at`, `revoked_reason` (`rotated/logout/suspended/compromised/expired`), `replaced_by_id`, `last_used_at`, `created_at`; composite indexes `ix_refresh_tokens_account_family (account_id, family_id)` and `ix_refresh_tokens_account_revoked (account_id, revoked_at)`. Raw tokens are never stored. |
| `citizen_profiles` | Citizen-specific profile. | `account_id` PK/FK → accounts (CASCADE), `date_of_birth`, `locality`, `city`, `state`. |
| `volunteer_profiles` | Volunteer profile, location and matching fields. | `account_id` PK/FK → accounts (CASCADE), `volunteer_type` (`student/adult`), `date_of_birth`, `institution_id → institutions.id`, `guardian_consent`, `guardian_contact`, `volunteer_code` UNIQUE (human-readable `HX-V-…` assigned at approval), `is_available`, `service_radius_km`, `current_lat/current_lng`, `location_updated_at`, `city`, `languages`, `completed_tasks_count`, `sos_opt_in`, `leaderboard_opt_in`. Check constraints on latitude/longitude and radii; index `ix_volunteer_profiles_location (current_lat, current_lng)`. |
| `institutions` | Verification centres, colleges, NGOs. | `name` UNIQUE, `institution_type` (`verification_center/college/ngo`), `city`, `state`, `contact_email`, `is_active`. |
| `trusted_contacts` | Up to 5 emergency contacts per account (E.164 phone). | `account_id → accounts` (CASCADE), `name`, `phone`, `relationship_label`, `notify_on_sos`; UNIQUE `(account_id, phone)`. |
| `push_devices` | Registered Expo push tokens. | `account_id → accounts` (CASCADE), `platform` (`android/ios`), `provider` (`expo`), `token` UNIQUE, `device_id`, `is_active`, `failure_count`, `last_seen_at`; UNIQUE `(account_id, token)`; index `(account_id, is_active)`. Raw tokens are never returned by the API. |

### Verification (3)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `identity_verifications` | Citizen/volunteer verification applications and decisions. | `account_id → accounts` (CASCADE), `role`, `volunteer_type`, `document_type`, `institution_id → institutions.id` (SET NULL), `guardian_consent`, `guardian_contact`, `status` (`draft/pending/resubmission_requested/approved/rejected/revoked/expired`), `submitted_at`, `reviewed_at`, `reviewed_by_id → accounts.id`, `decision_reason`, `expires_at`. Indexes on `(account_id, status)` and `(status, created_at)`. |
| `verification_documents` | Metadata for private identity documents; bytes live in object storage. | `verification_id → identity_verifications` (CASCADE), `document_type`, `storage_key` UNIQUE, `original_filename`, `content_type`, `size_bytes`, `sha256`, `scan_status`, `scan_details`, `uploaded_at`. |
| `volunteer_qualifications` | Skill qualifications submitted for review (e.g. medical, electrical, childcare). | `volunteer_id → volunteer_profiles.account_id` (CASCADE), `qualification_type`, `title`, `issuing_body`, `status` (pending/approved/rejected/expired/revoked), `expires_at`, `reviewed_by_id`, `reviewed_at`, `review_note`; index `(volunteer_id, qualification_type, status)`. |

### Taxonomy, skills and volunteer configuration (6)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `help_categories` | Seeded assistance taxonomy with priority/risk/safety flags. | `slug` UNIQUE, `name`, `priority_tier` (`low/medium/high`), `risk_level` (`low/medium/high`), `is_emergency`, `subcategories` JSON, `required_skills` JSON, `requires_qualifications` JSON, `min_volunteer_age`, `allow_minor`, `points_difficulty`, `is_active`, `sort_order`. Admin updates validate the minors/emergency invariants. |
| `skills` | Skill catalog. | `code` UNIQUE, `name`, `description`, `requires_qualification`, `qualification_type`, `is_active`. |
| `volunteer_skills` | Volunteer ↔ skill, with verified flag. | `volunteer_id → volunteer_profiles.account_id` (CASCADE), `skill_id → skills.id` (CASCADE), UNIQUE `(volunteer_id, skill_id)`. |
| `volunteer_availability_slots` | Weekly availability slots. | `volunteer_id → volunteer_profiles.account_id` (CASCADE), `weekday` 0–6, `start_time`, `end_time`, check `end_time > start_time`. **Naming note:** `dev.md` lists `volunteer_availability`; the implementation calls this table `volunteer_availability_slots`. |
| `volunteer_preferred_categories` | Preferred request categories for a volunteer. | Composite PK `(volunteer_id, category_id)`, both FKs CASCADE. |
| `achievement_badges` | Seeded badge definitions. | `code` UNIQUE, `name`, `description`, `icon`, `criteria`, `is_active`. |

### Requests, offers, assignments and task lifecycle (8)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `help_requests` | Citizen help requests across draft → completed/canceled/expired/disputed. | `citizen_id → accounts` (CASCADE), `category_id → help_categories` (RESTRICT, nullable), `title`, `description`, `subcategory`, `priority_tier`, `urgency`, `status`, `when_needed`, `scheduled_for`, `additional_instructions`, `public_area_label`, `cancel_reason`, `canceled_by_id`, `expires_at`, `submitted_at`, `completed_at`, `canceled_at`, `version`. Indexes on `(citizen_id, status)`, `(status, category_id)`, `(status, expires_at)`. `version` is an optimistic-concurrency counter. |
| `request_locations` | 1:1 location for a request, with rounded public coordinates. | `request_id` PK/FK → help_requests (CASCADE), `latitude`, `longitude`, `public_latitude`, `public_longitude`, `address_line`, `landmark`, `area_label`, `city`, `state`; check constraints on latitude/longitude ranges; index `ix_request_locations_coords (latitude, longitude)`. |
| `ai_classifications` | Audit trail of AI/fallback classifications. | `account_id → accounts` (CASCADE), `request_id → help_requests` (SET NULL), `input_text`, `provider`, `model`, `category_id → help_categories` (SET NULL), `suggested_category_slug`, `subcategory`, `priority_tier`, `urgency`, `required_skills` JSON, `risk_indicators` JSON, `professional_assistance_recommended`, `clarification_required`, `clarification_question`, `explanation`, `confidence`, `fallback_used`, `raw_output` JSON; index `(account_id, created_at)`. |
| `request_offers` | A volunteer's offer to help; reused when re-offering after withdrawal. | `request_id → help_requests` (CASCADE), `volunteer_id → accounts` (CASCADE), `message`, `status` (`pending/rejected/selected/withdrawn/expired`), `responded_at`; UNIQUE `(request_id, volunteer_id)`; index `(volunteer_id, status)`. |
| `assignments` | One volunteer's active/historical task for a request. | `request_id → help_requests` (CASCADE), `volunteer_id → accounts` (CASCADE), `offer_id → request_offers` (SET NULL), `status` (`assigned/in_progress/awaiting_confirmation/completed/canceled/disputed`), **`active_request_id`** (VIRTUAL generated column, see below), timestamps (`assigned_at`, `started_at`, `finished_at`, `completed_at`, `canceled_at`), `cancel_reason`, `canceled_by_id`, `duration_minutes`. Indexes on `(request_id, status)` and `(volunteer_id, status)`; UNIQUE `uq_assignments_active_request (active_request_id)`. |
| `request_events` | Append-only timeline per request (created, submitted, offer events, assignment, proofs, completion, dispute, reopen, cancel, …). | `request_id → help_requests` (CASCADE), `actor_id → accounts` (SET NULL), `event_type`, `payload` JSON; index `(request_id, created_at)`. |
| `task_feedback` | Citizen feedback after completion (one per assignment). | `assignment_id` UNIQUE/FK (CASCADE), `request_id` (CASCADE), `citizen_id` (CASCADE), `rating` 1–5 (check), `comment`, `safety_issue_flag`. |
| `task_proofs` | Completion proof photos attached to assignments. | `assignment_id → assignments` (CASCADE), `uploaded_by_id → accounts` (CASCADE), `storage_key` UNIQUE, `content_type`, `size_bytes`, `caption`, `scan_status`. Required before finishing when `task_proof_required` is on. |

### Points, rewards and certificates (4)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `point_transactions` | Append-only, idempotent points ledger. | `volunteer_id → accounts` (CASCADE), `assignment_id → assignments` (SET NULL), `txn_type` (`award/feedback_bonus/adjustment/redemption/reversal`), `points` (signed int), `reason`, `reference` UNIQUE, `created_by_id → accounts` (SET NULL). Indexes `(volunteer_id, created_at)` and `(txn_type)`. Reference schemes: `award:<assignment_id>`, `feedback_bonus:<assignment_id>`, `adjust:<uuid>`, `redeem:<timestamp>:<hex>`, `reverse:<assignment_id>`. |
| `volunteer_achievements` | Badges earned by a volunteer. | `volunteer_id → accounts` (CASCADE), `badge_id → achievement_badges` (CASCADE), `awarded_at`; UNIQUE `(volunteer_id, badge_id)`. |
| `reward_items` | Seeded reward/certificate catalog. | `code` UNIQUE (`community_helper_certificate` 50 pts/1 task, `trusted_volunteer_certificate` 150 pts/5 tasks, `district_champion_certificate` 300 pts/15 tasks), `title`, `description`, `points_cost`, `requires_min_tasks`, `is_active`, `sort_order`. |
| `volunteer_certificates` | Issued certificate with a verifiable public number. | `volunteer_id → accounts` (CASCADE), `reward_item_id → reward_items` (RESTRICT), `certificate_no` UNIQUE, `title`, `points_spent`, `status`, `issued_at`. |

> `dev.md` names a table `volunteer_availability`; the implementation stores weekly availability in `volunteer_availability_slots` (see the taxonomy/volunteer section above).

### SOS (2)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `sos_events` | Citizen SOS events with escalation and admin authority flag. | `citizen_id → accounts` (CASCADE), `category` (`medical/personal_safety/fire/accident/other`), `description`, `latitude`, `longitude`, `public_latitude`, `public_longitude`, `address_text`, `consent_given`, `status` (`alerting/acknowledged/escalated/resolved/canceled/expired`), `official_emergency_number`, `authorities_notified` (default false; only admin can set true), `authorities_notified_at`, `authorities_note`, `escalation_due_at`, `escalated_at`, `acknowledged_by_id`, `acknowledged_at`, `resolved_at`, `canceled_at`, `expires_at`; indexes `(citizen_id, created_at)`, `(status, escalation_due_at)` and `ix_sos_events_coords (latitude, longitude)`. |
| `sos_alert_recipients` | One row per selected volunteer alerted for an SOS. | `sos_event_id → sos_events` (CASCADE), `volunteer_id → accounts` (CASCADE), `distance_m`, `status` (`queued/sent/failed/invalid_token/acknowledged/expired`), `notification_id → notifications` (SET NULL), `attempts`, `last_error`, `sent_at`, `acknowledged_at`; UNIQUE `(sos_event_id, volunteer_id)`; index `(volunteer_id, status)`. |

### Safety, disputes and admin audit (5)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `safety_reports` | Safety concerns filed by citizens/volunteers. | `reporter_id → accounts` (CASCADE), `reported_account_id → accounts` (SET NULL), `request_id → help_requests` (SET NULL), `assignment_id → assignments` (SET NULL), `category`, `description`, `severity`, `status` (`open/under_review/resolved/dismissed`), `resolution_note`, `resolved_by_id`, `resolved_at`; index `(status, created_at)`. |
| `disputes` | Task disputes opened by either party and resolved by admins. | `request_id → help_requests` (CASCADE), `assignment_id → assignments` (SET NULL), `raised_by_id → accounts` (CASCADE), `reason`, `status` (`open/under_review/resolved`), `outcome` (`complete_task/cancel_task/reopen`), `resolution_note`, `resolved_by_id`, `resolved_at`; indexes `(status, created_at)` and `(request_id, status)`. |
| `admin_actions` | Privileged interventions for the admin audit console. | `admin_id → accounts` (SET NULL), `action`, `entity_type`, `entity_id`, `reason`, `details` JSON; index `(entity_type, entity_id)`. |
| `audit_logs` | Broad data-access/mutation audit trail. | `actor_id → accounts` (SET NULL), `actor_role`, `action`, `entity_type`, `entity_id`, `ip_address`, `user_agent`, `details` JSON; indexes `(entity_type, entity_id)` and `(action)`. |
| `platform_settings` | Runtime-overridable settings. | `key` PK, `value` JSON, `description`, `updated_by_id → accounts` (SET NULL), `updated_at`. Typed defaults and validation live in `app/services/settings.py`. |

### Notifications and outbox (3)

| Table | Purpose | Key columns / constraints |
| --- | --- | --- |
| `notifications` | In-app notification inbox rows. | `account_id → accounts` (CASCADE), `type`, `title`, `body`, `data` JSON, `read_at`; index `(account_id, created_at)`. |
| `notification_deliveries` | Per-device delivery attempts for a notification. | `notification_id → notifications` (CASCADE), `device_id → push_devices` (SET NULL), `provider`, `status` (`queued/sent/failed/invalid_token`), `attempts`, `error`, `sent_at`. |
| `outbox_messages` | Transactional outbox for async side effects. | `topic` (`push.notification`, `realtime.event`, `sos.trusted_contact`), `payload` JSON, `status` (`pending/processing/done/failed`), `attempts`, `available_at`, `last_error`, `processed_at`; index `(status, available_at)`. |

## 38-table count verification

The model modules register the following tables in `Base.metadata` (in alphabetical order):

```text
accounts, achievement_badges, admin_actions, ai_classifications, assignments,
audit_logs, citizen_profiles, disputes, help_categories, help_requests,
identity_verifications, institutions, notification_deliveries, notifications,
outbox_messages, platform_settings, point_transactions, push_devices,
refresh_tokens, request_events, request_locations, request_offers, reward_items,
safety_reports, skills, sos_alert_recipients, sos_events, task_feedback,
task_proofs, trusted_contacts, verification_documents, volunteer_achievements,
volunteer_availability_slots, volunteer_certificates,
volunteer_preferred_categories, volunteer_profiles, volunteer_qualifications,
volunteer_skills
```

Group totals: identity/accounts/devices/sessions 7, verification 3, taxonomy/volunteer config 6, requests/assignments 8, points/rewards 4, SOS 2, safety/audit 5, notifications/outbox 3 = **38**.

## Active-assignment uniqueness (MySQL generated column)

MySQL has no partial/filtered unique indexes, so the single-active-assignment invariant is enforced with a VIRTUAL generated column plus a plain unique index in `assignments`:

```sql
active_request_id CHAR(32)
  GENERATED ALWAYS AS (
    CASE WHEN status IN ('assigned','in_progress','awaiting_confirmation','disputed')
      THEN request_id ELSE NULL END
  ) VIRTUAL,
UNIQUE INDEX uq_assignments_active_request (active_request_id)
```

- `active_request_id` is declared **VIRTUAL**, not STORED (`Computed(..., persisted=False)` in `app/models/requests.py`, `sa.Computed(..., persisted=False)` in `0001_initial_schema.py`). On MySQL 8.4.13 InnoDB, STORED failed with error 1215 alongside the `request_id` foreign key's `ON DELETE CASCADE`; VIRTUAL works with that FK and behaves as intended.
- Active assignments carry `active_request_id = request_id`, so a second active assignment for the same request violates the unique index. Verified live on MySQL 8.4: first active insert succeeded; a second active insert in the same transaction failed with error **1062** (duplicate key) and was rolled back.
- Completed/canceled historical rows get `NULL`; MySQL allows multiple `NULL`s in a unique index.
- The same definition is declared on the SQLAlchemy model (`app/models/requests.py::_ACTIVE_ASSIGNMENT_SQL`) and in `0001_initial_schema.py`, and service selection also locks the request row (`SELECT … FOR UPDATE`) before choosing an offer.
- Live MySQL smoke also verified `SHOW CREATE TABLE assignments`: `active_request_id` is `GENERATED ALWAYS AS (...) VIRTUAL`, unique index `uq_assignments_active_request` exists on `(active_request_id)`, `request_id` FK is `ON DELETE CASCADE`, `offer_id` FK is `ON DELETE SET NULL`, and all 54 `CURRENT_TIMESTAMP%` column defaults in the schema end with `(6)` (`CURRENT_TIMESTAMP(6)`).

## Spatial queries and indexes

There is no PostGIS. Matching uses plain coordinate columns:

```sql
CREATE INDEX ix_request_locations_coords ON request_locations (latitude, longitude);
CREATE INDEX ix_volunteer_profiles_location ON volunteer_profiles (current_lat, current_lng);
CREATE INDEX ix_sos_events_coords ON sos_events (latitude, longitude);
```

Runtime queries (`app/repositories/matching.py`) use a bounding-box prefilter on latitude/longitude (backed by the indexes above) followed by a Haversine distance calculation and radius filter in Python. This is the same path on MySQL and SQLite. The downgrade drops the indexes before dropping tables.

> **Verification status:** the bounding-box + Haversine path is covered by `tests/test_matching.py` and the SOS/feed tests on SQLite, and was exercised end-to-end in the live smoke (feed/offer/task flow). On live MySQL 8.4.13 the indexes were confirmed via `SHOW INDEX` and `EXPLAIN`: the optimizer picks `ix_request_locations_coords` / `ix_volunteer_profiles_location` as `type=range` without hints for the matching/feed query shapes (the earlier tiny-fixture full index scan on `request_locations` was a cost-based choice at 4 rows, not a missing index).

### Synthetic scale benchmark (live MySQL 8.4.13)

`infrastructure/scripts/benchmark_matching.py` (run inside the API container; it creates `bench_*` clone tables with `CREATE TABLE … LIKE`, seeds them, runs `ANALYZE TABLE`, measures, and drops the clones even on failure — real tables are never modified). **Synthetic single-node result, local Docker container — not a production capacity guarantee.**

- **Data:** 200,000 help requests (35% open, 10% offers_received, 30% completed, 15% canceled, 10% expired), 200,000 request locations and 50,000 volunteer profiles spread uniformly over the Delhi NCR box (lat 28.35–28.85, lng 76.90–77.50, ~55 × 58 km). Seeding with batched multi-row INSERTs took 498 s.
- **Query center:** 28.6139, 77.2090 (Connaught Place), radius 5 km → bbox lat [28.5689, 28.6589], lng [77.1578, 77.2602]. 6,148 of the 200,000 requests (3.1%) fall inside it.
- **Method:** `EXPLAIN` for the plan, 2 warm-up runs + 7 timed runs per variant, median (min–max). "Ignore index" runs the identical SQL with `IGNORE INDEX (<geo index>)` as a full-scan baseline.

| Query shape | Natural plan | Natural median ms (min–max) | FORCE INDEX median ms | IGNORE INDEX median ms |
| --- | --- | ---: | ---: | ---: |
| `COUNT(*)` on `bench_request_locations` in bbox (returns 6,148) | `range` on `ix_request_locations_coords`, covering index, 58,436 rows estimated / 11.11% filtered | **16.67** (14.21–20.46) | 18.13 | 76.09 (70.68–92.22) |
| Nearby open-request feed: bbox on locations → `eq_ref` PK lookup into requests, `status IN ('open','offers_received')`, `category_id IS NOT NULL`, expiry check, `ORDER BY submitted_at DESC, id DESC LIMIT 500` (returns 500; 1,568 rows after request filters; `Using temporary; Using filesort`) | `range` on `ix_request_locations_coords` + `eq_ref` PRIMARY | **97.33** (83.76–171.82) | 127.21 | 214.22 (189.92–225.53) |
| `volunteer_profiles` bbox candidate ids (returns 1,462 of 50,000) | `range` on `ix_volunteer_profiles_location`, covering index | **17.47** (14.32–22.75) | 16.70 | 36.14 (31.19–43.13) |

**Reading the numbers**

- MySQL chooses the composite geo indexes naturally for all three shapes; `FORCE INDEX` gave no benefit (it was slower on the feed shape in this run), so no index hints are shipped.
- The geo index reduces the synthetic workloads about 4.6× (bbox COUNT), 2.2× (feed query) and 2.1× (volunteer bbox) versus the same SQL with the index ignored. Most of the remaining cost is real work: the bbox COUNT touches ~58k index entries (covering range scan) to return 6,148 matches; the feed query performs 6,148 primary-key lookups, filters to 1,568 rows and filesorts them before `LIMIT 500`.
- The single cold `EXPLAIN ANALYZE` of the feed shape (immediately after the bulk seed) reported ~2.77 s for the same query that then ran at a 97 ms warm median; run-to-run range was 84–172 ms. On one small container, medians are more meaningful than any single cold execution.
- **Limits:** uniform synthetic distribution, one connection, warm buffer cache, no concurrent writes, and a simplified feed predicate (the real query adds category/skill/qualification/workload filters). It shows the existing MySQL 8.4 design and indexes are sound at this scale, not that the API will sustain a given request rate. Before launch, re-run against production-like geography and data volume, drive concurrent load through the API, and enable the slow query log. If the feed latency grows: keep bounding boxes tight, consider a composite/covering index aligned with the final `WHERE`/`ORDER BY` (e.g. status/expiry/submitted_at) or a grid-cell column, archive finished requests, and move to keyset pagination. No schema change was made on the basis of this synthetic run.

## Migration workflow

```powershell
cd backend
python -m alembic -c alembic.ini upgrade head     # or: python -m alembic upgrade head
python -m alembic current
python -m alembic check                           # confirms models == migration (verified on SQLite; migration also applied to live MySQL 8.4)
```

`alembic/env.py` resolves the URL from `ALEMBIC_DATABASE_URL` first, then `get_settings().DATABASE_URL`. The API container runs `alembic upgrade head` before Uvicorn (see `backend/Dockerfile`); in multi-replica deployments prefer a separate migration job to avoid concurrent upgrades.

Seeding (`python -m app.cli seed`) is idempotent and creates:

- 4 pilot institutions (1 verification centre, 2 colleges, 1 NGO)
- 11 help categories (including `medical_emergency` as `high` priority/emergency and `safe_accompaniment`/`specialized_services` not open to minors)
- skill catalog entries, achievement badges, and 3 reward certificate items

## Data retention and privacy notes

- Exact request/SOS coordinates are stored separately from rounded `public_*` coordinates (3 decimal places by default, `PRIVACY_LOCATION_DECIMALS`). Public/feed/detail payloads use rounded values; exact values are released only to the owner, admins (including SOS), and the assigned/acknowledging volunteer.
- Verification documents are never stored in the database; only metadata (`verification_documents`) and private `storage_key`s. Downloads go through short-lived signed URLs.
- `audit_logs` and `admin_actions` are append-only in application code. Account purge anonymizes the account row and cancels/anonymizes personal fields per `purge_due_accounts`; historic audit rows keep `actor_id` as `SET NULL` if a row is removed.
- Access tokens are not stored; revocation uses `accounts.tokens_valid_after` compared with the token's `auth_time` claim. Refresh tokens are stored only as SHA-256 hashes; logout and account purge delete/revoke them.

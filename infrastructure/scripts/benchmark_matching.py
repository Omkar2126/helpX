#!/usr/bin/env python3
"""Synthetic scale benchmark for the HelpX bounding-box geo queries on live MySQL.

Runs INSIDE the API container (it uses the app's DATABASE_URL and pymysql):

    Get-Content -Raw scripts/benchmark_matching.py | docker compose exec -T api python -

It clones the real ``help_requests``, ``request_locations`` and
``volunteer_profiles`` tables (``CREATE TABLE ... LIKE`` keeps the exact
columns, checks and indexes, but no foreign keys), seeds synthetic rows spread
over the Delhi NCR region, runs ``ANALYZE TABLE``, then compares EXPLAIN plans
and query latency for the matching/feed bounding-box predicates:

  * natural optimizer plan
  * explicit FORCE INDEX (the composite lat/lng index)
  * IGNORE INDEX (full-scan baseline, to measure what the index buys)

Everything is created in the current schema under ``bench_*`` names and
dropped in a ``finally`` block. The temporary clones and seed rows never touch
the real tables. Numbers are synthetic and reflect this single-node MySQL 8.4
container inside Docker on the local machine — not a production capacity plan.
"""

from __future__ import annotations

import json
import random
import statistics
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import pymysql
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.services.geo import bounding_box

N_REQUESTS = 200_000
N_VOLUNTEERS = 50_000
BATCH = 5_000
SEED = 20261225

# Synthetic city: roughly 55 km x 58 km around Delhi.
LAT_MIN, LAT_MAX = 28.35, 28.85
LNG_MIN, LNG_MAX = 76.90, 77.50
CENTER_LAT, CENTER_LNG = 28.6139, 77.2090  # Connaught Place
RADIUS_KM = 5.0

BENCH_TABLES = (
    "bench_request_locations",
    "bench_volunteer_profiles",
    "bench_help_requests",
)


def connect(autocommit: bool = True) -> pymysql.connections.Connection:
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


def drop_bench_tables(cur) -> None:
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for table in BENCH_TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {table}")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")


def bulk_insert(cur, table: str, columns: tuple[str, ...], rows: list[tuple], *, chunk: int = 1000) -> None:
    """Multi-row INSERT (much faster than PyMySQL row-by-row executemany)."""
    if not rows:
        return
    row_placeholder = "(" + ", ".join(["%s"] * len(columns)) + ")"
    prefix = f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
    for start in range(0, len(rows), chunk):
        part = rows[start : start + chunk]
        cur.execute(prefix + ", ".join([row_placeholder] * len(part)), [v for row in part for v in row])


REQUEST_COLUMNS = (
    "id", "citizen_id", "category_id", "title", "description", "priority_tier",
    "urgency", "status", "when_needed", "expires_at", "submitted_at",
)
LOCATION_COLUMNS = (
    "request_id", "latitude", "longitude", "public_latitude", "public_longitude",
    "address_line", "city",
)
VOLUNTEER_COLUMNS = (
    "account_id", "volunteer_type", "guardian_consent", "is_available", "service_radius_km",
    "current_lat", "current_lng", "location_updated_at", "city", "languages",
    "completed_tasks_count", "sos_opt_in", "leaderboard_opt_in",
)


def seed(cur) -> None:
    rng = random.Random(SEED)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    drop_bench_tables(cur)
    for src, dst in (
        ("help_requests", "bench_help_requests"),
        ("request_locations", "bench_request_locations"),
        ("volunteer_profiles", "bench_volunteer_profiles"),
    ):
        cur.execute(f"CREATE TABLE {dst} LIKE {src}")

    ids: list[str] = []
    request_rows: list[tuple] = []
    location_rows: list[tuple] = []
    statuses = ["open"] * 35 + ["offers_received"] * 10 + ["completed"] * 30 + [
        "canceled"
    ] * 15 + ["expired"] * 10
    for i in range(N_REQUESTS):
        rid = uuid.UUID(int=rng.getrandbits(128)).hex
        ids.append(rid)
        lat = rng.uniform(LAT_MIN, LAT_MAX)
        lng = rng.uniform(LNG_MIN, LNG_MAX)
        submitted = now - timedelta(days=rng.uniform(0, 30))
        expires = None if rng.random() < 0.45 else submitted + timedelta(days=rng.choice([1, 3, 7, 14]))
        request_rows.append(
            (
                rid,
                uuid.UUID(int=rng.getrandbits(128)).hex,  # citizen_id
                uuid.UUID(int=rng.getrandbits(128)).hex,  # category_id
                "Benchmark request",
                "Synthetic scale-benchmark row; not a real request.",
                "low",
                "normal",
                rng.choice(statuses),
                "immediate",
                expires,
                submitted,
            )
        )
        location_rows.append(
            (rid, lat, lng, round(lat, 3), round(lng, 3), "Bench area", "Delhi")
        )
        if len(location_rows) == BATCH:
            bulk_insert(cur, "bench_help_requests", REQUEST_COLUMNS, request_rows)
            bulk_insert(cur, "bench_request_locations", LOCATION_COLUMNS, location_rows)
            request_rows.clear()
            location_rows.clear()
    if request_rows:
        bulk_insert(cur, "bench_help_requests", REQUEST_COLUMNS, request_rows)
        bulk_insert(cur, "bench_request_locations", LOCATION_COLUMNS, location_rows)

    volunteer_rows: list[tuple] = []
    for _ in range(N_VOLUNTEERS):
        volunteer_rows.append(
            (
                uuid.UUID(int=rng.getrandbits(128)).hex,
                "adult",
                0,
                1,
                round(rng.uniform(3.0, 15.0), 1),
                rng.uniform(LAT_MIN, LAT_MAX),
                rng.uniform(LNG_MIN, LNG_MAX),
                now,
                "Delhi",
                "[]",
                rng.randint(0, 20),
                1 if rng.random() < 0.8 else 0,
                0,
            )
        )
        if len(volunteer_rows) == BATCH:
            bulk_insert(cur, "bench_volunteer_profiles", VOLUNTEER_COLUMNS, volunteer_rows)
            volunteer_rows.clear()
    if volunteer_rows:
        bulk_insert(cur, "bench_volunteer_profiles", VOLUNTEER_COLUMNS, volunteer_rows)
    cur.execute(
        "ANALYZE TABLE bench_help_requests, bench_request_locations, bench_volunteer_profiles"
    )


def explain(cur, sql: str, params: tuple) -> list[dict]:
    cur.execute("EXPLAIN " + sql, params)
    columns = [d[0] for d in cur.description]
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def explain_analyze(cur, sql: str, params: tuple) -> str:
    cur.execute("EXPLAIN ANALYZE " + sql, params)
    return "\n".join(str(row[0]) for row in cur.fetchall())


def measure(cur, sql: str, params: tuple, *, warmups: int = 2, runs: int = 7) -> dict:
    rows = None
    for _ in range(warmups):
        cur.execute(sql, params)
        rows = cur.fetchall()
    samples: list[float] = []
    for _ in range(runs):
        started = time.perf_counter()
        cur.execute(sql, params)
        rows = cur.fetchall()
        samples.append((time.perf_counter() - started) * 1000.0)
    return {
        "median_ms": round(statistics.median(samples), 2),
        "min_ms": round(min(samples), 2),
        "max_ms": round(max(samples), 2),
        "rows_returned": len(rows),
        "sample_first_row": str(rows[0])[:120] if rows else None,
    }


def run() -> None:
    conn = connect(autocommit=True)
    try:
        cur = conn.cursor()
        try:
            _run(cur)
        finally:
            drop_bench_tables(conn.cursor())
    finally:
        conn.close()


def _run(cur) -> None:
    started = time.perf_counter()
    seed(cur)
    seed_seconds = round(time.perf_counter() - started, 1)

    cur.execute(
        "SELECT "
        "(SELECT COUNT(*) FROM bench_help_requests), "
        "(SELECT COUNT(*) FROM bench_request_locations), "
        "(SELECT COUNT(*) FROM bench_volunteer_profiles)"
    )
    counts = cur.fetchone()
    min_lat, max_lat, min_lng, max_lng = bounding_box(CENTER_LAT, CENTER_LNG, RADIUS_KM)
    bbox = (min_lat, max_lat, min_lng, max_lng)

    # ── Q1: request_locations bounding-box count (pure geo pre-filter) ──
    q_req_count = (
        "SELECT COUNT(*) FROM bench_request_locations "
        "WHERE latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s"
    )
    req_natural = explain(cur, q_req_count, bbox)
    req_force = explain(
        cur,
        "SELECT COUNT(*) FROM bench_request_locations FORCE INDEX (ix_request_locations_coords) "
        "WHERE latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s",
        bbox,
    )
    req_ignore = explain(
        cur,
        "SELECT COUNT(*) FROM bench_request_locations IGNORE INDEX (ix_request_locations_coords) "
        "WHERE latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s",
        bbox,
    )

    # ── Q2: the nearby open-requests feed query shape (join + order + limit) ──
    q_feed_base = (
        "SELECT hr.id FROM {request_table} hr "
        "JOIN {location_table} rl {index_hint} ON rl.request_id = hr.id "
        "WHERE hr.status IN ('open', 'offers_received') AND hr.category_id IS NOT NULL "
        "AND (hr.expires_at IS NULL OR hr.expires_at > %s) "
        "AND rl.latitude BETWEEN %s AND %s AND rl.longitude BETWEEN %s AND %s "
        "ORDER BY hr.submitted_at DESC, hr.id DESC LIMIT 500"
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    feed_params = (now, *bbox)
    q_feed_natural = q_feed_base.format(
        request_table="bench_help_requests",
        location_table="bench_request_locations",
        index_hint="",
    )
    q_feed_force = q_feed_base.format(
        request_table="bench_help_requests",
        location_table="bench_request_locations",
        index_hint="FORCE INDEX (ix_request_locations_coords)",
    )
    q_feed_ignore = q_feed_base.format(
        request_table="bench_help_requests",
        location_table="bench_request_locations",
        index_hint="IGNORE INDEX (ix_request_locations_coords)",
    )

    # ── Q3: volunteer_profiles bounding-box candidate scan ──
    q_vol = (
        "SELECT account_id FROM bench_volunteer_profiles "
        "WHERE current_lat BETWEEN %s AND %s AND current_lng BETWEEN %s AND %s"
    )
    vol_natural = explain(cur, q_vol, bbox)
    vol_force = explain(
        cur,
        "SELECT account_id FROM bench_volunteer_profiles FORCE INDEX (ix_volunteer_profiles_location) "
        "WHERE current_lat BETWEEN %s AND %s AND current_lng BETWEEN %s AND %s",
        bbox,
    )
    vol_ignore = explain(
        cur,
        "SELECT account_id FROM bench_volunteer_profiles IGNORE INDEX (ix_volunteer_profiles_location) "
        "WHERE current_lat BETWEEN %s AND %s AND current_lng BETWEEN %s AND %s",
        bbox,
    )

    report = {
        "mysql_version": None,
        "seed_seconds": seed_seconds,
        "row_counts": {
            "help_requests": counts[0],
            "request_locations": counts[1],
            "volunteer_profiles": counts[2],
        },
        "center": {"lat": CENTER_LAT, "lng": CENTER_LNG, "radius_km": RADIUS_KM},
        "bounding_box": {
            "min_lat": min_lat,
            "max_lat": max_lat,
            "min_lng": min_lng,
            "max_lng": max_lng,
        },
        "request_count_prefilter": {
            "natural": {
                "plan": req_natural,
                "explain_analyze": explain_analyze(cur, q_req_count, bbox),
                "timing": measure(cur, q_req_count, bbox),
            },
            "force_index": {
                "plan": req_force,
                "timing": measure(
                    cur,
                    "SELECT COUNT(*) FROM bench_request_locations FORCE INDEX (ix_request_locations_coords) "
                    "WHERE latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s",
                    bbox,
                ),
            },
            "full_scan_baseline": {
                "plan": req_ignore,
                "timing": measure(
                    cur,
                    "SELECT COUNT(*) FROM bench_request_locations IGNORE INDEX (ix_request_locations_coords) "
                    "WHERE latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s",
                    bbox,
                ),
            },
        },
        "nearby_feed_query": {
            "natural": {
                "plan": explain(cur, q_feed_natural, feed_params),
                "explain_analyze": explain_analyze(cur, q_feed_natural, feed_params)[:4000],
                "timing": measure(cur, q_feed_natural, feed_params),
            },
            "force_geo_index": {
                "plan": explain(cur, q_feed_force, feed_params),
                "timing": measure(cur, q_feed_force, feed_params),
            },
            "ignore_geo_index_baseline": {
                "plan": explain(cur, q_feed_ignore, feed_params),
                "timing": measure(cur, q_feed_ignore, feed_params),
            },
        },
        "volunteer_bbox_prefilter": {
            "natural": {
                "plan": vol_natural,
                "timing": measure(cur, q_vol, bbox),
            },
            "force_index": {
                "plan": vol_force,
                "timing": measure(
                    cur,
                    "SELECT account_id FROM bench_volunteer_profiles FORCE INDEX (ix_volunteer_profiles_location) "
                    "WHERE current_lat BETWEEN %s AND %s AND current_lng BETWEEN %s AND %s",
                    bbox,
                ),
            },
            "full_scan_baseline": {
                "plan": vol_ignore,
                "timing": measure(
                    cur,
                    "SELECT account_id FROM bench_volunteer_profiles IGNORE INDEX (ix_volunteer_profiles_location) "
                    "WHERE current_lat BETWEEN %s AND %s AND current_lng BETWEEN %s AND %s",
                    bbox,
                ),
            },
        },
    }
    cur.execute("SELECT VERSION()")
    report["mysql_version"] = cur.fetchone()[0]

    # Human-readable summary (ASCII only for Windows console safety).
    print("=== HelpX MySQL scale benchmark (synthetic, live MySQL) ===")
    print(f"MySQL {report['mysql_version']}; seed {seed_seconds}s")
    print(
        "rows: "
        f"help_requests={counts[0]}, request_locations={counts[1]}, "
        f"volunteer_profiles={counts[2]}"
    )
    print(
        f"center=({CENTER_LAT}, {CENTER_LNG}) radius={RADIUS_KM}km "
        f"bbox=lat[{min_lat:.4f},{max_lat:.4f}] lng[{min_lng:.4f},{max_lng:.4f}]"
    )

    def summarize(label: str, natural: dict, natural_plan: list[dict], ignore_dict: dict, force_plan: list[dict] | None = None):
        def side(plan: list[dict]) -> str:
            parts = []
            for row in plan:
                parts.append(
                    f"{row.get('table')}:type={row.get('type')},key={row.get('key')},"
                    f"rows~{row.get('rows')},filtered={row.get('filtered')},extra={row.get('Extra')}"
                )
            return " | ".join(parts)

        print(f"\n[{label}]")
        print(f"  natural plan: {side(natural_plan)}")
        if force_plan is not None:
            print(f"  FORCE plan:   {side(force_plan)}")
        print(f"  IGNORE plan:  {side(ignore_dict['plan'])}")
        print(f"  natural timing: {natural['timing']}")
        print(f"  ignore timing:  {ignore_dict['timing']}")

    rc = report["request_count_prefilter"]
    summarize(
        "request_locations bbox COUNT",
        rc["natural"],
        rc["natural"]["plan"],
        rc["full_scan_baseline"],
        rc["force_index"]["plan"],
    )
    print(f"  force timing:   {rc['force_index']['timing']}")

    fq = report["nearby_feed_query"]
    summarize(
        "nearby open-request feed (join + ORDER BY + LIMIT 500)",
        fq["natural"],
        fq["natural"]["plan"],
        fq["ignore_geo_index_baseline"],
        fq["force_geo_index"]["plan"],
    )
    print(f"  force timing:   {fq['force_geo_index']['timing']}")

    vb = report["volunteer_bbox_prefilter"]
    summarize(
        "volunteer_profiles bbox candidate ids",
        vb["natural"],
        vb["natural"]["plan"],
        vb["full_scan_baseline"],
        vb["force_index"]["plan"],
    )
    print(f"  force timing:   {vb['force_index']['timing']}")

    print("\n=== EXPLAIN ANALYZE: request_locations bbox COUNT (natural) ===")
    print(rc["natural"]["explain_analyze"])
    print("\n=== EXPLAIN ANALYZE: nearby feed query (natural) ===")
    print(fq["natural"]["explain_analyze"])
    print("\nBENCHMARK_JSON_BEGIN")
    print(json.dumps(report, default=str, indent=2))
    print("BENCHMARK_JSON_END")


if __name__ == "__main__":
    try:
        run()
    except Exception:
        import traceback

        traceback.print_exc()
        sys.exit(1)

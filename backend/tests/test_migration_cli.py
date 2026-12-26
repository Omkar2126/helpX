"""Real subprocess tests for Alembic migrations and the operator CLI."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _env(db_url: str, **extra: str) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "DATABASE_URL": db_url,
            "ENVIRONMENT": "test",
            "AUTH_PROVIDER": "local",
            "LOCAL_JWT_SECRET": "test-secret-that-is-long-enough-0123456789",
            "STORAGE_BACKEND": "local",
            "MALWARE_SCANNER": "none",
            "PUSH_PROVIDER": "log",
            "AI_PROVIDER": "disabled",
            "RATE_LIMIT_ENABLED": "false",
            "PUBLIC_BASE_URL": "http://testserver",
            "LOG_LEVEL": "WARNING",
        }
    )
    env.pop("ALEMBIC_DATABASE_URL", None)
    env.update(extra)
    return env


def _run(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )


def _migrate(db_url: str) -> subprocess.CompletedProcess[str]:
    return _run(["-m", "alembic", "-c", "alembic.ini", "upgrade", "head"], _env(db_url))


def test_alembic_upgrade_head_matches_models_and_env_override(tmp_path):
    db_path = tmp_path / "migrated.db"
    db_url = _sqlite_url(db_path)
    upgraded = _migrate(db_url)
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    assert "Running upgrade  -> 0001_initial_schema" in upgraded.stderr

    expected_tables = set(Base.metadata.tables) | {"alembic_version"}
    with sqlite3.connect(db_path) as conn:
        actual_tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    assert version == ("0001_initial_schema",)
    assert expected_tables <= actual_tables
    assert len(Base.metadata.tables) >= 35

    checked = _run(
        ["-m", "alembic", "-c", "alembic.ini", "check"], _env(db_url)
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "No new upgrade operations detected." in checked.stdout

    # ALEMBIC_DATABASE_URL takes precedence over DATABASE_URL for operator tooling.
    override_path = tmp_path / "override.db"
    wrong_path = tmp_path / "wrong.db"
    overridden = _run(
        ["-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
        _env(_sqlite_url(wrong_path), ALEMBIC_DATABASE_URL=_sqlite_url(override_path)),
    )
    assert overridden.returncode == 0, overridden.stdout + overridden.stderr
    assert override_path.exists()
    assert not wrong_path.exists()


def test_cli_seed_create_admin_and_maintenance(tmp_path):
    db_path = tmp_path / "cli.db"
    db_url = _sqlite_url(db_path)
    migrated = _migrate(db_url)
    assert migrated.returncode == 0, migrated.stdout + migrated.stderr
    env = _env(db_url)

    # ── seed (idempotent) ──────────────────────────────────────
    seeded = _run(["-m", "app.cli", "seed"], env)
    assert seeded.returncode == 0, seeded.stdout + seeded.stderr
    assert "Reference data seeded:" in seeded.stdout
    for key in (
        "institutions_created",
        "categories_created",
        "skills_created",
        "badges_created",
        "reward_items_created",
    ):
        assert f"  {key}:" in seeded.stdout, seeded.stdout
        assert f"  {key}: 0" not in seeded.stdout or key == "categories_updated", seeded.stdout
    seeded_again = _run(["-m", "app.cli", "seed"], env)
    assert seeded_again.returncode == 0, seeded_again.stdout + seeded_again.stderr
    assert "  institutions_created: 0" in seeded_again.stdout
    assert "  categories_created: 0" in seeded_again.stdout
    assert "  skills_created: 0" in seeded_again.stdout
    assert "  badges_created: 0" in seeded_again.stdout
    assert "  reward_items_created: 0" in seeded_again.stdout

    with sqlite3.connect(db_path) as conn:
        institutions = conn.execute(
            "SELECT id, name, institution_type FROM institutions ORDER BY name"
        ).fetchall()
        assert len(institutions) >= 1
        institution_id = str(uuid.UUID(institutions[0][0]))
        assert institutions[0][1].strip()
        assert institutions[0][2] in {"college", "verification_center", "ngo"}

    # ── create-admin: admin ────────────────────────────────────
    created = _run(
        [
            "-m",
            "app.cli",
            "create-admin",
            "--email",
            "cli-admin@example.org",
            "--password",
            "Cli-admin-pass-123!",
            "--name",
            "  CLI   Admin  ",
            "--phone",
            "+919800000001",
        ],
        env,
    )
    assert created.returncode == 0, created.stdout + created.stderr
    assert "Created admin account" in created.stdout

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        admin_row = conn.execute(
            "SELECT * FROM accounts WHERE email = ?", ("cli-admin@example.org",)
        ).fetchone()
        assert admin_row is not None
        assert admin_row["role"] == "admin"
        assert admin_row["full_name"] == "CLI Admin"
        assert admin_row["phone"] == "+919800000001"
        assert admin_row["email"] == "cli-admin@example.org"
        assert admin_row["status"] == "active"
        assert admin_row["institution_id"] is None
        admin_id = str(uuid.UUID(admin_row["id"]))
        # The account authenticates with a bcrypt password hash and its own UUID subject.
        assert str(uuid.UUID(admin_row["auth_subject"])) == admin_id
        assert admin_row["password_hash"].startswith("$2")
        assert "Cli-admin-pass-123!" not in admin_row["password_hash"]

        audit_rows = conn.execute(
            "SELECT * FROM audit_logs WHERE action = 'admin.account.bootstrap'"
        ).fetchall()
        assert len(audit_rows) == 1
        audit = audit_rows[0]
        assert audit["entity_type"] == "account"
        assert str(uuid.UUID(audit["entity_id"])) == admin_id
        assert audit["actor_id"] is None
        details = json.loads(audit["details"])
        assert details == {
            "role": "admin",
            "email": "cli-admin@example.org",
            "institution_id": None,
            "source": "operator-cli",
        }

    # The created credentials are usable immediately: log in and verify the access token.
    login_script = (
        "from sqlalchemy import create_engine\n"
        "from sqlalchemy.orm import Session\n"
        "from app.core.config import get_settings\n"
        "from app.core.security import get_token_verifier\n"
        "from app.services.auth import login_with_password\n"
        "engine = create_engine(get_settings().DATABASE_URL)\n"
        "with Session(engine) as session:\n"
        "    account, tokens = login_with_password(session, 'cli-admin@example.org', 'Cli-admin-pass-123!')\n"
        "    session.commit()\n"
        "    claims = get_token_verifier().verify(tokens.access_token)\n"
        "    assert claims.provider == 'password'\n"
        "    assert claims.uid == account.auth_subject == str(account.id)\n"
        "    assert len(tokens.refresh_token) >= 32\n"
        "print('CLI_LOGIN_OK')\n"
    )
    login = _run(
        ["-c", login_script],
        _env(
            db_url,
            AUTH_PROVIDER="password",
            JWT_SECRET="cli-login-test-secret-that-is-long-enough-0123456789",
        ),
    )
    assert login.returncode == 0, login.stdout + login.stderr
    assert "CLI_LOGIN_OK" in login.stdout
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM refresh_tokens").fetchone()[0] == 1

    # Duplicate email is refused without touching the existing account.
    duplicate = _run(
        [
            "-m",
            "app.cli",
            "create-admin",
            "--email",
            "cli-admin@example.org",
            "--password",
            "Another-pass-123!",
            "--name",
            "Impostor",
        ],
        env,
    )
    assert duplicate.returncode == 1
    assert "already exists" in duplicate.stderr
    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM accounts WHERE email = 'cli-admin@example.org'"
        ).fetchone()[0]
        assert count == 1
        audit_count = conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE action = 'admin.account.bootstrap'"
        ).fetchone()[0]
        assert audit_count == 1

    # ── create-admin: reviewer validation ──────────────────────
    missing_inst = _run(
        [
            "-m",
            "app.cli",
            "create-admin",
            "--email",
            "cli-rev-missing@example.org",
            "--password",
            "Reviewer-pass-123!",
            "--name",
            "Missing Inst",
            "--role",
            "institution_reviewer",
        ],
        env,
    )
    assert missing_inst.returncode == 2
    assert "--institution is required" in missing_inst.stderr

    unknown_inst = _run(
        [
            "-m",
            "app.cli",
            "create-admin",
            "--email",
            "cli-rev-bad@example.org",
            "--password",
            "Reviewer-pass-123!",
            "--name",
            "Bad Inst",
            "--role",
            "institution_reviewer",
            "--institution",
            "No Such Institution",
        ],
        env,
    )
    assert unknown_inst.returncode == 1
    assert "not found" in unknown_inst.stderr
    with sqlite3.connect(db_path) as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM accounts WHERE email IN "
                "('cli-rev-missing@example.org', 'cli-rev-bad@example.org')"
            ).fetchone()[0]
            == 0
        )

    reviewer = _run(
        [
            "-m",
            "app.cli",
            "create-admin",
            "--email",
            "cli-reviewer@example.org",
            "--password",
            "Reviewer-pass-123!",
            "--name",
            "CLI Reviewer",
            "--role",
            "institution_reviewer",
            "--institution",
            institution_id,
        ],
        env,
    )
    assert reviewer.returncode == 0, reviewer.stdout + reviewer.stderr
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rev_row = conn.execute(
            "SELECT * FROM accounts WHERE email = 'cli-reviewer@example.org'"
        ).fetchone()
        assert rev_row["role"] == "institution_reviewer"
        assert str(uuid.UUID(rev_row["institution_id"])) == institution_id
        rev_audit = conn.execute(
            "SELECT details FROM audit_logs WHERE entity_id = ?",
            (str(uuid.UUID(rev_row["id"])),),
        ).fetchall()
    # entity_id may be stored with or without hyphens depending on the String column
    # binding; look the row up by action if needed.
    if not rev_audit:
        with sqlite3.connect(db_path) as conn:
            rev_audit = conn.execute(
                "SELECT details FROM audit_logs WHERE action = 'admin.account.bootstrap'"
            ).fetchall()
    assert any(json.loads(row[0])["institution_id"] == institution_id for row in rev_audit)

    # ── maintenance (one worker cycle) ──────────────────────────
    maintenance = _run(["-m", "app.cli", "maintenance"], env)
    assert maintenance.returncode == 0, maintenance.stdout + maintenance.stderr
    assert "Maintenance completed" in maintenance.stdout
    for key in ("expired_requests", "sos", "verifications", "outbox", "pruned_outbox"):
        assert f"  {key}:" in maintenance.stdout, maintenance.stdout

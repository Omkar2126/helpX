"""Operator CLI: ``python -m app.cli <command>``.

Commands:
  seed           Seed/refresh reference catalog (institutions, categories, skills, badges, rewards)
  create-admin   Create an admin or institution reviewer account with email/password login
  maintenance    Run one maintenance + outbox cycle (same as one worker tick)
  worker         Run the background worker loop
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.core.time import utcnow
from app.db.session import dispose_engine, get_session_factory
from app.models.account import Account, Institution
from app.models.enums import AccountRole, AccountStatus
from app.services.audit import record_audit
from app.services.seed import seed_reference_data


def _session() -> Session:
    return get_session_factory()()


def command_seed(_args: argparse.Namespace) -> int:
    db = _session()
    try:
        counts = seed_reference_data(db)
        db.commit()
        print("Reference data seeded:")
        for key, value in counts.items():
            print(f"  {key}: {value}")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _find_institution(db: Session, value: str) -> Institution | None:
    try:
        institution_id = uuid.UUID(value)
    except ValueError:
        institution_id = None
    if institution_id is not None:
        row = db.get(Institution, institution_id)
        if row is not None:
            return row
    return db.scalar(select(Institution).where(Institution.name == value))


def command_create_admin(args: argparse.Namespace) -> int:
    role = AccountRole(args.role)
    email = (args.email or "").strip().lower()
    if not email or "@" not in email:
        print("--email must be a valid email address.", file=sys.stderr)
        return 2
    password = args.password
    if not password:
        if not sys.stdin.isatty():
            print("--password is required when stdin is not an interactive terminal.", file=sys.stderr)
            return 2
        password = getpass.getpass("Password for the new account: ")
    if len(password) < 8 or len(password.encode("utf-8")) > 72:
        print("Password must be at least 8 characters and at most 72 UTF-8 bytes.", file=sys.stderr)
        return 2
    phone = (args.phone or "").strip() or None

    db = _session()
    try:
        existing = db.scalar(select(Account).where(Account.email == email))
        if existing is not None:
            print(
                f"An account already exists for email '{email}' (role={existing.role.value}, status={existing.status.value}). "
                "Refusing to change privileges automatically.",
                file=sys.stderr,
            )
            return 1
        if phone is not None and db.scalar(select(Account.id).where(Account.phone == phone)) is not None:
            print(f"An account already exists with phone '{phone}'.", file=sys.stderr)
            return 1

        institution_id = None
        if role == AccountRole.INSTITUTION_REVIEWER:
            if not args.institution:
                print("--institution is required for institution_reviewer accounts.", file=sys.stderr)
                return 2
            institution = _find_institution(db, args.institution)
            if institution is None:
                print(f"Institution '{args.institution}' not found. Run 'seed' first.", file=sys.stderr)
                return 1
            institution_id = institution.id

        account_id = uuid.uuid4()
        account = Account(
            id=account_id,
            role=role,
            auth_subject=str(account_id),
            password_hash=hash_password(password),
            full_name=" ".join(args.name.split()),
            phone=phone,
            email=email,
            status=AccountStatus.ACTIVE,
            institution_id=institution_id,
            notification_preferences={},
        )
        db.add(account)
        db.flush()
        record_audit(
            db,
            "admin.account.bootstrap",
            entity_type="account",
            entity_id=account.id,
            details={
                "role": role.value,
                "email": email,
                "institution_id": str(institution_id) if institution_id else None,
                "source": "operator-cli",
            },
        )
        db.commit()
        print(f"Created {role.value} account {account.id} for {email}. Sign in via POST /api/v1/auth/login.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def command_maintenance(_args: argparse.Namespace) -> int:
    from app.workers.run_worker import run_once

    results = run_once()
    print(f"Maintenance completed at {utcnow().isoformat()}:")
    for key, value in results.items():
        print(f"  {key}: {value}")
    return 0


def command_worker(_args: argparse.Namespace) -> int:
    from app.workers.run_worker import main as worker_main

    worker_main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="HelpX operator CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    seed = sub.add_parser("seed", help="Seed reference catalog data (idempotent)")
    seed.set_defaults(func=command_seed)

    admin = sub.add_parser(
        "create-admin", help="Create an admin or institution reviewer account with email/password login"
    )
    admin.add_argument("--email", required=True, help="Login email address (also the account identifier)")
    admin.add_argument(
        "--password",
        help="Initial password (8-72 chars). Omit to be prompted interactively.",
    )
    admin.add_argument("--name", required=True, help="Full name")
    admin.add_argument(
        "--role", choices=["admin", "institution_reviewer"], default="admin", help="Account role"
    )
    admin.add_argument("--institution", help="Institution name or UUID (required for institution_reviewer)")
    admin.add_argument("--phone", help="Optional phone number (E.164)")
    admin.set_defaults(func=command_create_admin)

    maintenance = sub.add_parser("maintenance", help="Run one maintenance + outbox cycle")
    maintenance.set_defaults(func=command_maintenance)

    worker = sub.add_parser("worker", help="Run the background worker loop")
    worker.set_defaults(func=command_worker)
    return parser


def main(argv: list[str] | None = None) -> int:
    get_settings()  # fail fast on invalid configuration
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    finally:
        dispose_engine()


if __name__ == "__main__":
    raise SystemExit(main())

"""Periodic maintenance worker for HelpX.

Run with ``python -m app.workers.run_worker`` (or ``python -m app.cli worker``).
Each tick runs the idempotent maintenance sweeps in their own transaction. The
outbox dispatcher owns its transaction and must not be wrapped in another.

Honest note: the outbox dispatcher only *logs* push messages unless Expo Push
is configured (PUSH_PROVIDER=expo). No SMS gateway is integrated, so
trusted-contact SMS hand-offs are completed without delivery. Realtime is
polled over REST; see ``docs/architecture.md`` for the delivery semantics.
"""

from __future__ import annotations

import logging
import os
import signal
import time
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.time import utcnow
from app.db.session import dispose_engine, get_session_factory
from app.notifications.dispatcher import process_outbox_batch, prune_finished_outbox
from app.services.accounts import purge_due_accounts
from app.services.admin import restore_expired_suspensions
from app.services.requests import expire_due_requests
from app.services.sos import process_sos_escalations
from app.services.verifications import expire_verifications

logger = logging.getLogger("helpx.worker")

_running = True


def run_maintenance_once(db: Session, now: datetime | None = None) -> dict[str, object]:
    """Run the DB maintenance sweeps on one session (caller commits)."""
    now = now or utcnow()
    results: dict[str, object] = {}
    results["expired_requests"] = expire_due_requests(db, now=now)
    results["sos"] = process_sos_escalations(db, now=now)
    results["verifications"] = expire_verifications(db, now=now)
    results["restored_accounts"] = restore_expired_suspensions(db, now=now)
    results["purged_accounts"] = purge_due_accounts(db, now=now)
    results["pruned_outbox"] = prune_finished_outbox(db, now=now)
    db.commit()
    return results


def run_once() -> dict[str, object]:
    """One full worker cycle: maintenance transaction + outbox batch (own transaction)."""
    factory = get_session_factory()
    db = factory()
    try:
        results = run_maintenance_once(db)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    outbox_db = factory()
    try:
        results["outbox"] = process_outbox_batch(outbox_db)
        outbox_db.commit()
    except Exception:  # pragma: no cover - defensive; dispatcher logs internally
        outbox_db.rollback()
        logger.exception("Outbox batch failed")
        results["outbox"] = {"error": True}
    finally:
        outbox_db.close()
    return results


def _handle_signal(signum, _frame) -> None:  # pragma: no cover - signal path
    global _running
    logger.info("Worker received signal %s; shutting down after this cycle", signum)
    _running = False


def main() -> None:  # pragma: no cover - long-running loop
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_JSON)
    interval = float(os.environ.get("WORKER_POLL_SECONDS", "5"))
    interval = max(1.0, min(interval, 300.0))
    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)
    logger.info("HelpX worker started (poll=%ss, env=%s)", interval, settings.ENVIRONMENT)
    try:
        while _running:
            started = time.monotonic()
            try:
                results = run_once()
                logger.info("Worker cycle complete", extra={"extra_fields": {"results": results}})
            except Exception:
                logger.exception("Worker cycle failed; will retry")
            elapsed = time.monotonic() - started
            remaining = interval - elapsed
            # Sleep in short slices so signals are handled promptly.
            while _running and remaining > 0:
                time.sleep(min(0.5, remaining))
                remaining -= 0.5
    finally:
        dispose_engine()
        logger.info("HelpX worker stopped")


if __name__ == "__main__":  # pragma: no cover
    main()

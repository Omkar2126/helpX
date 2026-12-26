"""Shared time helpers (always timezone-aware UTC)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def add_seconds(value: datetime, seconds: int | float) -> datetime:
    return ensure_utc(value) + timedelta(seconds=seconds)


def add_minutes(value: datetime, minutes: int | float) -> datetime:
    return ensure_utc(value) + timedelta(minutes=minutes)


def add_hours(value: datetime, hours: int | float) -> datetime:
    return ensure_utc(value) + timedelta(hours=hours)


def add_days(value: datetime, days: int | float) -> datetime:
    return ensure_utc(value) + timedelta(days=days)


def years_before(on: date, years: int) -> date:
    """Date exactly `years` earlier (29 Feb maps to 28 Feb in non-leap years)."""
    try:
        return on.replace(year=on.year - years)
    except ValueError:
        return date(on.year - years, 2, 28)


def age_years(date_of_birth: date | None, on: date | None = None) -> int | None:
    """Whole years of age on a given date (UTC today by default)."""
    if date_of_birth is None:
        return None
    today = on or utcnow().date()
    years = today.year - date_of_birth.year
    if (today.month, today.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years

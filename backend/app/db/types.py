"""Portable column types: timezone-aware UTC timestamps, JSON and string enums."""

from __future__ import annotations

from datetime import timezone
from enum import Enum as PyEnum
from typing import Any

from sqlalchemy import JSON, DateTime, Enum as SAEnum, TypeDecorator
from sqlalchemy.dialects import mysql
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement


class UTCDateTime(TypeDecorator):
    """Stores timestamps in UTC and always returns timezone-aware datetimes.

    MySQL stores ``DATETIME(6)`` in UTC (MySQL has no timezone-aware datetime
    type; microsecond precision is kept so token revocation comparisons stay
    deterministic). SQLite stores naive UTC strings. Values are normalised to
    UTC and stripped of tzinfo before binding, then re-tagged as UTC on load.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "mysql":
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        if dialect.name in ("sqlite", "mysql", "mariadb"):
            return value.replace(tzinfo=None)
        return value

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class current_timestamp(FunctionElement):
    """Server-side ``CURRENT_TIMESTAMP`` with dialect-correct precision.

    MySQL rejects ``DATETIME(6) DEFAULT CURRENT_TIMESTAMP`` (precision mismatch
    on the default); the fractional default must be ``CURRENT_TIMESTAMP(6)``.
    SQLite and other dialects use plain ``CURRENT_TIMESTAMP``.
    """

    type = DateTime()
    inherit_cache = True


@compiles(current_timestamp)
def _compile_current_timestamp(element, compiler, **kw):  # noqa: ANN001, ARG001
    return "CURRENT_TIMESTAMP"


@compiles(current_timestamp, "mysql")
def _compile_current_timestamp_mysql(element, compiler, **kw):  # noqa: ANN001, ARG001
    return "CURRENT_TIMESTAMP(6)"


@compiles(current_timestamp, "mariadb")
def _compile_current_timestamp_mariadb(element, compiler, **kw):  # noqa: ANN001, ARG001
    return "CURRENT_TIMESTAMP(6)"


# Portable JSON column (JSON on MySQL, TEXT-backed JSON on SQLite).
JSONType = JSON()


def enum_type(enum_cls: type[PyEnum], length: int = 48) -> SAEnum:
    """VARCHAR-backed enum storing the enum *values*, validated in Python."""

    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        create_constraint=False,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )

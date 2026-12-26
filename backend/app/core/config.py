"""Application configuration loaded from environment / .env (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_JWT_SECRET = "dev-jwt-secret-change-me-at-least-32-chars"
_DEV_LOCAL_JWT_SECRET = "local-dev-secret-change-me-at-least-32-chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ── App ────────────────────────────────────────────────
    APP_NAME: str = "HelpX API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True
    API_V1_PREFIX: str = "/api/v1"
    ENABLE_DOCS: bool | None = None  # defaults to True outside production
    METRICS_ENABLED: bool = True

    # ── Database (MySQL 8.4 LTS via PyMySQL; SQLite is used for tests) ──
    DATABASE_URL: str = "mysql+pymysql://helpx:helpx@localhost:3306/helpx?charset=utf8mb4"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_ECHO: bool = False
    DATABASE_POOL_RECYCLE_SECONDS: int = 1800

    # ── Auth (backend-issued JWTs + rotating refresh tokens) ──
    # "password": email/password login (the only provider allowed in production).
    # "local": development/test helper that also exposes /auth/dev/token.
    AUTH_PROVIDER: Literal["password", "local"] = "password"
    JWT_SECRET: str = _DEV_JWT_SECRET
    ACCESS_TOKEN_TTL_SECONDS: int = 900
    REFRESH_TOKEN_TTL_DAYS: int = 30
    BCRYPT_ROUNDS: int = 12
    # Signing secret and TTL for local dev tokens (AUTH_PROVIDER=local only).
    LOCAL_JWT_SECRET: str = _DEV_LOCAL_JWT_SECRET
    LOCAL_JWT_TTL_SECONDS: int = 3600

    # ── HTTP / network ─────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    ALLOWED_HOSTS: str = "*"
    PUBLIC_BASE_URL: str = "http://localhost:8000"
    TRUST_PROXY_HEADERS: bool = False
    MAX_JSON_BODY_BYTES: int = 1_048_576

    # ── Storage ────────────────────────────────────────────
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_DIR: str = "./var/storage"
    S3_ENDPOINT_URL: str = ""
    S3_REGION: str = "ap-south-1"
    S3_BUCKET: str = "helpx-private-documents"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_USE_SSL: bool = True
    # Optional server-side encryption for presigned uploads. "AES256" sends
    # SSE-S3 and works with the bundled MinIO (single-key KMS) as well as AWS
    # S3 / providers with managed SSE-S3. Leave empty only when the provider
    # does not support SSE-S3.
    S3_SERVER_SIDE_ENCRYPTION: Literal["", "AES256"] = ""
    UPLOAD_URL_TTL_SECONDS: int = 900
    DOWNLOAD_URL_TTL_SECONDS: int = 300
    MAX_DOCUMENT_SIZE_BYTES: int = 5 * 1024 * 1024
    MAX_PROOF_PHOTOS: int = 3

    # ── Malware scanning ───────────────────────────────────
    MALWARE_SCANNER: Literal["none", "clamav"] = "none"
    CLAMAV_HOST: str = "localhost"
    CLAMAV_PORT: int = 3310
    CLAMAV_TIMEOUT_SECONDS: float = 10.0

    # ── AI classification ──────────────────────────────────
    AI_PROVIDER: Literal["openai_compatible", "disabled"] = "disabled"
    AI_BASE_URL: str = "https://api.openai.com/v1"
    AI_API_KEY: str = ""
    AI_MODEL: str = "gpt-4o-mini"
    AI_TIMEOUT_SECONDS: float = 12.0
    AI_MAX_RETRIES: int = 1

    # ── Push notifications (Expo Push only) ────────────────
    PUSH_PROVIDER: Literal["expo", "log"] = "log"
    EXPO_ACCESS_TOKEN: str = ""
    EXPO_PUSH_URL: str = "https://exp.host/--/api/v2/push/send"

    # ── Matching / safety defaults ─────────────────────────
    DEFAULT_MATCHING_RADIUS_KM: float = 10.0
    MAX_MATCHING_RADIUS_KM: float = 50.0
    SOS_RADIUS_KM: float = 5.0
    DEFAULT_SERVICE_RADIUS_KM: float = 5.0
    MAX_SERVICE_RADIUS_KM: float = 25.0
    PRIVACY_LOCATION_DECIMALS: int = 3
    LOCATION_FRESHNESS_HOURS: int = 48
    RATE_LIMIT_ENABLED: bool = True
    ACCOUNT_DELETION_GRACE_DAYS: int = 14

    # ── Validators ─────────────────────────────────────────
    @field_validator("ENVIRONMENT", mode="before")
    @classmethod
    def _normalise_env(cls, value: str) -> str:
        return str(value).strip().lower()

    @field_validator("PUBLIC_BASE_URL")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def _production_hardening(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            problems: list[str] = []
            if not self.DATABASE_URL.startswith("mysql+pymysql://"):
                problems.append("DATABASE_URL must use mysql+pymysql:// in production")
            if self.AUTH_PROVIDER != "password":
                problems.append("AUTH_PROVIDER must be 'password' in production")
            if len(self.JWT_SECRET) < 32 or self.JWT_SECRET == _DEV_JWT_SECRET:
                problems.append("JWT_SECRET must be a strong secret in production")
            if self.STORAGE_BACKEND != "s3":
                problems.append("STORAGE_BACKEND must be 's3' in production")
            if self.PUSH_PROVIDER != "expo":
                problems.append("PUSH_PROVIDER must be 'expo' in production")
            if self.MALWARE_SCANNER != "clamav":
                problems.append("MALWARE_SCANNER must be 'clamav' in production")
            if self.DEBUG:
                problems.append("DEBUG must be false in production")
            if problems:
                raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self

    # ── Derived helpers ────────────────────────────────────
    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def is_test(self) -> bool:
        return self.ENVIRONMENT == "test"

    @property
    def docs_enabled(self) -> bool:
        if self.ENABLE_DOCS is not None:
            return self.ENABLE_DOCS
        return not self.is_production

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.ALLOWED_HOSTS.split(",") if h.strip()] or ["*"]

    @property
    def local_mode(self) -> bool:
        """True when explicitly running with development auth/local push."""
        return self.AUTH_PROVIDER == "local" and not self.is_production

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()

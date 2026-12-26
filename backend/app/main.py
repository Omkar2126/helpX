"""FastAPI application factory for the HelpX backend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.context import get_request_id
from app.core.errors import AppError, RateLimitError
from app.core.logging import configure_logging
from app.core.metrics import render_prometheus
from app.core.middleware import HelpXMiddleware
from app.core.time import utcnow
from app.db.session import dispose_engine, get_session_factory

logger = logging.getLogger("helpx.app")

_HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    406: "NOT_ACCEPTABLE",
    409: "CONFLICT",
    410: "GONE",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or get_request_id() or "unknown"


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
                "request_id": _request_id(request),
            }
        },
        headers=headers,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger.info("HelpX API starting (env=%s, version=%s)", settings.ENVIRONMENT, settings.APP_VERSION)
    yield
    dispose_engine()
    logger.info("HelpX API stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_JSON)

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Community help platform backend. Volunteers are verified community members, "
            "not emergency services; the official emergency number is always surfaced."
        ),
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )

    # ── Exception handlers ─────────────────────────────────────
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        headers = None
        if isinstance(exc, RateLimitError):
            headers = {"Retry-After": str(exc.retry_after)}
        elif exc.status_code == 401:
            headers = {"WWW-Authenticate": "Bearer"}
        return error_response(
            request, exc.status_code, exc.code, exc.message, exc.details, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for err in exc.errors()[:20]:
            loc = ".".join(str(part) for part in err.get("loc", ()) if part != "body")
            errors.append(
                {
                    "field": loc or "body",
                    "message": str(err.get("msg", "Invalid value"))[:300],
                    "type": str(err.get("type", "value_error")),
                }
            )
        return error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "The request data failed validation.",
            {"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        status_code = int(exc.status_code)
        code = _HTTP_CODES.get(status_code, "HTTP_ERROR")
        detail = exc.detail if isinstance(exc.detail, str) and status_code < 500 else None
        default_messages = {
            404: "The requested resource was not found.",
            405: "Method not allowed for this resource.",
            401: "Authentication is required.",
            403: "You do not have permission to perform this action.",
        }
        message = detail or default_messages.get(status_code, "The request could not be processed.")
        headers = dict(getattr(exc, "headers", None) or {}) or None
        return error_response(request, status_code, code, message, headers=headers)

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return error_response(
            request, 500, "INTERNAL_ERROR", "An unexpected error occurred."
        )

    # ── Middleware (last added = outermost) ────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    if settings.allowed_hosts_list != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)
    app.add_middleware(HelpXMiddleware)

    # ── Probes & metrics ───────────────────────────────────────
    @app.get("/health", tags=["health"], summary="Liveness probe")
    def health() -> dict:
        return {
            "status": "ok",
            "service": "helpx-api",
            "version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "time": utcnow().isoformat(),
        }

    @app.get("/health/ready", tags=["health"], summary="Readiness probe (checks database)")
    def health_ready():
        db = get_session_factory()()
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ready", "database": "ok", "time": utcnow().isoformat()}
        except Exception:
            logger.exception("Readiness check failed")
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "database": "unavailable", "time": utcnow().isoformat()},
            )
        finally:
            db.close()

    if settings.METRICS_ENABLED:
        @app.get("/metrics", include_in_schema=False)
        def metrics() -> PlainTextResponse:
            return PlainTextResponse(render_prometheus(), media_type="text/plain; version=0.0.4; charset=utf-8")

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()

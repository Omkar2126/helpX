"""Typed application errors mapped to safe API responses."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for all expected, client-facing failures."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    message: str = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.details = details or {}
        super().__init__(self.message)


class BadRequestError(AppError):
    status_code = 400
    code = "BAD_REQUEST"
    message = "The request could not be processed."


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"
    message = "Authentication is required."


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"
    message = "The requested resource was not found."


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"
    message = "The resource is in a conflicting state."


class GoneError(AppError):
    status_code = 410
    code = "GONE"
    message = "The resource is no longer available."


class UnprocessableError(AppError):
    status_code = 422
    code = "UNPROCESSABLE"
    message = "The request could not be validated."


class RateLimitError(AppError):
    status_code = 429
    code = "RATE_LIMITED"
    message = "Too many requests. Please slow down and try again."
    retry_after: int = 60

    def __init__(self, retry_after: int = 60, message: str | None = None) -> None:
        self.retry_after = retry_after
        super().__init__(message or self.message)


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"
    message = "A required dependency is temporarily unavailable."


class AIClassificationError(AppError):
    status_code = 502
    code = "AI_CLASSIFICATION_FAILED"
    message = "AI classification is currently unavailable."

"""Shared schema primitives: ORM base, pagination envelope, location views."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str
    code: str | None = None


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class LocationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    address_line: str | None = Field(default=None, max_length=300)
    landmark: str | None = Field(default=None, max_length=160)
    area_label: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=80)


class ApproxLocationRead(BaseModel):
    """Coarse location safe for discovery feeds — never the exact coordinates."""

    public_latitude: float
    public_longitude: float
    area_label: str | None = None
    city: str | None = None
    state: str | None = None


class ExactLocationRead(ApproxLocationRead):
    """Exact task location — only for the owner, the assigned volunteer and admins."""

    latitude: float
    longitude: float
    address_line: str | None = None
    landmark: str | None = None


class Coordinates(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

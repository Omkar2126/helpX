"""Geospatial helpers.

Matching uses a conservative SQL bounding box on the plain ``latitude`` /
``longitude`` (or ``current_lat`` / ``current_lng``) columns with normal
composite B-tree indexes, then verifies exact distances in Python with
haversine. No PostGIS/database-specific geo functions are required.
"""

from __future__ import annotations

import math

from app.core.config import get_settings

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    if lat1 == lat2 and lng1 == lng2:
        return 0.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return haversine_km(lat1, lng1, lat2, lng2) * 1000.0


def bounding_box(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """Conservative lat/lng rectangle containing the circle (used pre-filter & SQLite)."""
    if radius_km <= 0:
        return lat, lat, lng, lng
    d_lat = math.degrees(radius_km / EARTH_RADIUS_KM)
    min_lat = max(-90.0, lat - d_lat)
    max_lat = min(90.0, lat + d_lat)
    cos_lat = math.cos(math.radians(lat))
    if abs(cos_lat) < 1e-6 or max_lat >= 90.0 or min_lat <= -90.0:
        return min_lat, max_lat, -180.0, 180.0
    d_lng = math.degrees(radius_km / (EARTH_RADIUS_KM * abs(cos_lat)))
    if d_lng >= 180.0:
        return min_lat, max_lat, -180.0, 180.0
    min_lng = lng - d_lng
    max_lng = lng + d_lng
    if min_lng < -180.0:
        min_lng += 360.0
    if max_lng > 180.0:
        max_lng -= 360.0
    return min_lat, max_lat, min_lng, max_lng


def round_public(lat: float, lng: float, decimals: int | None = None) -> tuple[float, float]:
    """Round coordinates to a coarse grid for discovery feeds (privacy by design)."""
    places = get_settings().PRIVACY_LOCATION_DECIMALS if decimals is None else decimals
    return round(lat, places), round(lng, places)


def is_valid_lat_lng(lat: float, lng: float) -> bool:
    return -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0

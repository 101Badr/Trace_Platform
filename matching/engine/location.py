"""
Location similarity — no paid map APIs. Uses the organization's own location
records (same place / building / floor) and the Haversine great-circle
distance when both locations have coordinates.
"""

import math
from dataclasses import dataclass

from . import config
from .normalization import normalize_text
from .similarity import CONFLICT, MATCH, PARTIAL, FactorScore, missing

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class Place:
    location_id: int | None
    building: str = ""
    floor: str = ""
    latitude: float | None = None
    longitude: float | None = None

    @property
    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres between two (lat, lon) points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def location_similarity(a: Place | None, b: Place | None) -> FactorScore:
    if a is None or b is None or a.location_id is None or b.location_id is None:
        return missing("الموقع غير محدد في أحد البلاغين")
    if a.location_id == b.location_id:
        return FactorScore(config.SAME_LOCATION_SCORE, MATCH, "نفس الموقع")

    same_building = bool(a.building) and normalize_text(a.building) == normalize_text(b.building)
    if same_building and a.floor and normalize_text(a.floor) == normalize_text(b.floor):
        return FactorScore(config.SAME_BUILDING_FLOOR_SCORE, PARTIAL, "نفس المبنى والطابق")

    if a.has_coordinates and b.has_coordinates:
        distance = haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
        for limit_km, band_score in config.DISTANCE_BANDS:
            if distance <= limit_km:
                score = max(band_score, config.SAME_BUILDING_SCORE if same_building else 0)
                return FactorScore(score, PARTIAL, f"المسافة التقريبية {distance * 1000:.0f} م")
        if same_building:
            return FactorScore(config.SAME_BUILDING_SCORE, PARTIAL, "نفس المبنى")
        return FactorScore(config.FAR_LOCATION_SCORE, CONFLICT, f"موقعان متباعدان ({distance:.1f} كم)")

    if same_building:
        return FactorScore(config.SAME_BUILDING_SCORE, PARTIAL, "نفس المبنى")
    return FactorScore(config.DIFFERENT_LOCATION_SCORE, CONFLICT, "موقعان مختلفان")

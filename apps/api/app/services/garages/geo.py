"""Provider-neutral geo helpers. Pure."""

from math import asin, cos, radians, sin, sqrt

from app.core.constants import EARTH_RADIUS_M


def haversine_distance_m(lat: float, lng: float, target_lat: float, target_lng: float) -> float:
    lat_r, target_lat_r = radians(lat), radians(target_lat)
    delta_lat, delta_lng = radians(target_lat - lat), radians(target_lng - lng)
    a = sin(delta_lat / 2) ** 2 + cos(lat_r) * cos(target_lat_r) * sin(delta_lng / 2) ** 2
    # Clamp rounding error at antipodal points before taking the inverse sine.
    return 2 * EARTH_RADIUS_M * asin(sqrt(min(1.0, max(0.0, a))))

import math
import os

from flask import Blueprint, jsonify, request

from auth import ALLOWED_ROLE, require_auth

gps_bp = Blueprint("gps", __name__, url_prefix="/api/gps")

EARTH_RADIUS_METERS = 6_371_000.0
DEFAULT_GPS_RADIUS_METERS = 200.0


def _parse_finite_number(value, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


def _parse_env_float(name: str) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        raise RuntimeError(f"GPS configuration missing: {name} is not set")
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(f"GPS configuration invalid: {name} must be a number") from exc
    if not math.isfinite(value):
        raise RuntimeError(f"GPS configuration invalid: {name} must be finite")
    return value


def get_college_gps_config() -> tuple[float, float, float]:
    college_lat = _parse_env_float("COLLEGE_LAT")
    if not (-90.0 <= college_lat <= 90.0):
        raise RuntimeError("GPS configuration invalid: COLLEGE_LAT out of range")

    college_lng = _parse_env_float("COLLEGE_LNG")
    if not (-180.0 <= college_lng <= 180.0):
        raise RuntimeError("GPS configuration invalid: COLLEGE_LNG out of range")

    raw_radius = os.getenv("GPS_RADIUS_METERS", "").strip()
    if not raw_radius:
        radius_meters = DEFAULT_GPS_RADIUS_METERS
    else:
        try:
            radius_meters = float(raw_radius)
        except ValueError as exc:
            raise RuntimeError(
                "GPS configuration invalid: GPS_RADIUS_METERS must be a number"
            ) from exc
        if not math.isfinite(radius_meters) or radius_meters <= 0:
            raise RuntimeError(
                "GPS configuration invalid: GPS_RADIUS_METERS must be positive"
            )

    return college_lat, college_lng, radius_meters


def haversine_distance_meters(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def verify_gps_payload(data) -> dict:
    if not isinstance(data, dict):
        raise ValueError("JSON body with latitude, longitude, and accuracy is required")

    for field in ("latitude", "longitude", "accuracy"):
        if field not in data:
            raise ValueError(f"{field} is required")

    latitude = _parse_finite_number(data["latitude"], "latitude")
    longitude = _parse_finite_number(data["longitude"], "longitude")
    accuracy = _parse_finite_number(data["accuracy"], "accuracy")

    if not (-90.0 <= latitude <= 90.0):
        raise ValueError("latitude must be between -90 and 90")
    if not (-180.0 <= longitude <= 180.0):
        raise ValueError("longitude must be between -180 and 180")
    if accuracy < 0:
        raise ValueError("accuracy must be non-negative")

    college_lat, college_lng, radius_meters = get_college_gps_config()
    distance_meters = haversine_distance_meters(
        latitude,
        longitude,
        college_lat,
        college_lng,
    )
    inside = distance_meters <= radius_meters

    return {
        "inside": inside,
        "distance_meters": round(distance_meters, 2),
        "radius_meters": radius_meters,
    }


@gps_bp.post("/verify")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def verify_location():
    try:
        result = verify_gps_payload(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 500

    return jsonify(result), 200

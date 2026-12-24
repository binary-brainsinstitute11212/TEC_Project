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


@gps_bp.post("/verify")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def verify_location():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return (
            jsonify({"error": "JSON body with latitude, longitude, and accuracy is required"}),
            400,
        )

    for field in ("latitude", "longitude", "accuracy"):
        if field not in data:
            return jsonify({"error": f"{field} is required"}), 400

    try:
        latitude = _parse_finite_number(data["latitude"], "latitude")
        longitude = _parse_finite_number(data["longitude"], "longitude")
        accuracy = _parse_finite_number(data["accuracy"], "accuracy")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not (-90.0 <= latitude <= 90.0):
        return jsonify({"error": "latitude must be between -90 and 90"}), 400
    if not (-180.0 <= longitude <= 180.0):
        return jsonify({"error": "longitude must be between -180 and 180"}), 400
    if accuracy < 0:
        return jsonify({"error": "accuracy must be non-negative"}), 400

    try:
        college_lat, college_lng, radius_meters = get_college_gps_config()
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 500

    distance_meters = haversine_distance_meters(
        latitude,
        longitude,
        college_lat,
        college_lng,
    )
    inside = distance_meters <= radius_meters

    return (
        jsonify(
            {
                "inside": inside,
                "distance_meters": round(distance_meters, 2),
                "radius_meters": radius_meters,
            }
        ),
        200,
    )

import os
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
import pymysql
from flask import Blueprint, g, jsonify, request

import db

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

JWT_ALGORITHM = "HS256"
ALLOWED_ROLE = "USER"
ALLOWED_LOGIN_ROLES = ("USER", "ADMIN")
INVALID_CREDENTIALS_ERROR = "Invalid email or password"

# Used to run BCrypt work even when an email does not exist.
_DUMMY_HASH = bcrypt.hashpw(b"timing-safe-placeholder", bcrypt.gensalt())


def get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured")
    return secret


def get_jwt_expires_minutes() -> int:
    raw = os.getenv("JWT_EXPIRES_MINUTES", "").strip()
    if not raw:
        return 60
    minutes = int(raw)
    if minutes <= 0:
        raise ValueError("JWT_EXPIRES_MINUTES must be a positive integer")
    return minutes


def _normalize_role(role) -> str:
    if role is None:
        return ""
    return str(role).strip().upper().removeprefix("ROLE_")


def _is_inactive(user: dict) -> bool:
    if "status" not in user or user["status"] is None:
        return False
    return str(user["status"]).strip().upper() != "ACTIVE"


def sanitize_user(user: dict) -> dict:
    status_value = (
        str(user["status"]).strip().upper()
        if "status" in user and user["status"] is not None
        else "ACTIVE"
    )
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": _normalize_role(user.get("role")),
        "status": status_value,
    }


def _verify_password(plain_password: str, password_hash: str) -> bool:
    if not isinstance(password_hash, str) or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(user: dict) -> tuple[str, str]:
    secret = get_jwt_secret()
    expires_minutes = get_jwt_expires_minutes()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_minutes)
    payload = {
        "sub": str(user["id"]),
        "role": _normalize_role(user.get("role")),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)
    return token, expires_at.isoformat()


def decode_access_token(token: str) -> dict:
    secret = get_jwt_secret()
    return jwt.decode(
        token,
        secret,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "role", "exp"]},
    )


def require_auth(allowed_roles=(ALLOWED_ROLE,)):
    normalized_allowed = {_normalize_role(r) for r in allowed_roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            auth_header = request.headers.get("Authorization", "")
            parts = auth_header.split(" ", 1)
            if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
                return jsonify({"error": "Authentication required"}), 401

            token = parts[1].strip()
            try:
                claims = decode_access_token(token)
            except (RuntimeError, ValueError):
                return jsonify({"error": "Authentication service misconfigured"}), 500
            except jwt.ExpiredSignatureError:
                return jsonify({"error": "Token has expired"}), 401
            except jwt.InvalidTokenError:
                return jsonify({"error": "Invalid token"}), 401

            if _normalize_role(claims.get("role")) not in normalized_allowed:
                return jsonify({"error": "Forbidden"}), 403

            g.auth_claims = claims
            return fn(*args, **kwargs)

        return wrapper

    return decorator


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Email and password are required"}), 400

    email = data.get("email")
    password = data.get("password")
    if (
        not isinstance(email, str)
        or not email.strip()
        or not isinstance(password, str)
        or not password
    ):
        return jsonify({"error": "Email and password are required"}), 400

    try:
        user = db.get_user_by_email(email.strip().lower())
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    if user is None:
        bcrypt.checkpw(password.encode("utf-8"), _DUMMY_HASH)
        return jsonify({"error": INVALID_CREDENTIALS_ERROR}), 401

    stored_hash = user.get("password", "")
    if not _verify_password(password, stored_hash):
        return jsonify({"error": INVALID_CREDENTIALS_ERROR}), 401

    if _is_inactive(user):
        return jsonify({"error": "Account is inactive"}), 403

    if _normalize_role(user.get("role")) not in ALLOWED_LOGIN_ROLES:
        return jsonify({"error": "Access denied"}), 403

    try:
        token, expires_at = create_access_token(user)
    except (RuntimeError, ValueError):
        return jsonify({"error": "Authentication service misconfigured"}), 500

    return (
        jsonify(
            {
                "token": token,
                "token_type": "Bearer",
                "expires_at": expires_at,
                "user": sanitize_user(user),
            }
        ),
        200,
    )


@auth_bp.get("/me")
@require_auth(allowed_roles=ALLOWED_LOGIN_ROLES)
def me():
    try:
        user = db.get_user_by_id(g.auth_claims["sub"])
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    if user is None:
        return jsonify({"error": "User not found"}), 401
    if _is_inactive(user):
        return jsonify({"error": "Account is inactive"}), 403
    if _normalize_role(user.get("role")) not in ALLOWED_LOGIN_ROLES:
        return jsonify({"error": "Forbidden"}), 403
    return jsonify({"user": sanitize_user(user)}), 200

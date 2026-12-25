"""Shared JWT authentication and ADMIN role guard for Part 1 integration."""

from __future__ import annotations

import os
from typing import Any

import jwt
from fastapi import Header, HTTPException


def get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 16:
        raise RuntimeError("JWT_SECRET must be configured and at least 16 characters long.")
    return secret


def make_admin_dependency(skip_auth: bool = False):
    def require_admin(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        if skip_auth:
            return {
                "id": 1,
                "name": "System Admin",
                "email": "admin@smartattend.com",
                "role": "ADMIN",
            }

        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Authentication required. Missing Bearer token.",
            )

        token = authorization[7:].strip()
        if not token:
            raise HTTPException(
                status_code=401,
                detail="Authentication required. Empty token.",
            )

        try:
            payload = jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=401, detail="Session expired. Please sign in again."
            )
        except jwt.InvalidTokenError:
            raise HTTPException(status_code=401, detail="Invalid authentication token.")

        role = str(payload.get("role") or "").upper().removeprefix("ROLE_")
        raw_id = payload.get("sub", payload.get("id"))
        try:
            user_id = int(raw_id)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=401, detail="Invalid authentication token payload."
            )

        if user_id <= 0 or not role:
            raise HTTPException(
                status_code=401, detail="Invalid authentication token payload."
            )

        if role != "ADMIN":
            raise HTTPException(
                status_code=403, detail="Access denied. ADMIN role required."
            )

        return {
            "id": user_id,
            "name": payload.get("name"),
            "email": payload.get("email"),
            "role": role,
        }

    return require_admin

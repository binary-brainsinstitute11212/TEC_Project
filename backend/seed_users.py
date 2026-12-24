"""Local development seed store for dummy USER account.

Replace get_user_by_email / get_user_by_id with database queries when
persistence is introduced. Never commit real credentials here.
"""

import bcrypt

# Dev-only dummy credentials for local testing (hashed immediately below).
_SEED_DUMMY_EMAIL = "user@tec.local"
_SEED_DUMMY_PASSWORD = "DevUser@2026!"

_USERS = [
    {
        "id": 1,
        "name": "Demo User",
        "email": _SEED_DUMMY_EMAIL,
        "password_hash": bcrypt.hashpw(
            _SEED_DUMMY_PASSWORD.encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8"),
        "role": "USER",
        "status": "ACTIVE",
    },
]


def get_user_by_email(email: str):
    if not isinstance(email, str):
        return None
    normalized = email.strip().lower()
    for user in _USERS:
        if user["email"].lower() == normalized:
            return dict(user)
    return None


def get_user_by_id(user_id):
    target = str(user_id)
    for user in _USERS:
        if str(user["id"]) == target:
            return dict(user)
    return None

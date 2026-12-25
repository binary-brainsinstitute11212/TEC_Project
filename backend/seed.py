"""Idempotent local development MySQL seed script.

Inserts one dummy Admin and one dummy User if their email does not already
exist. Passwords are stored strictly as BCrypt hashes. Never commit real
credentials here.
"""

import contextlib
from pathlib import Path

import bcrypt
import pymysql
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

import db  # noqa: E402

# Dev-only dummy credentials for local testing (hashed with BCrypt on insert).
_SEED_ACCOUNTS = [
    {
        "name": "Demo Admin",
        "email": "admin@tec.local",
        "password": "DevAdmin@2026!",
        "role": "Admin",
        "status": "ACTIVE",
    },
    {
        "name": "Demo User",
        "email": "user@tec.local",
        "password": "DevUser@2026!",
        "role": "User",
        "status": "ACTIVE",
    },
]


def _hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(
        plain_password.encode("utf-8"),
        bcrypt.gensalt(),
    ).decode("utf-8")


def _is_unknown_column_error(exc: Exception) -> bool:
    return (
        isinstance(exc, pymysql.err.OperationalError)
        and bool(exc.args)
        and exc.args[0] == 1054
    )


def seed_users() -> dict[str, list[dict[str, str]]]:
    inserted = []
    skipped = []

    with contextlib.closing(db.get_connection()) as conn:
        try:
            with conn.cursor() as cur:
                for account in _SEED_ACCOUNTS:
                    email = account["email"].strip().lower()
                    cur.execute(
                        "SELECT id FROM users WHERE LOWER(email) = %s LIMIT 1",
                        (email,),
                    )
                    if cur.fetchone() is not None:
                        skipped.append({"email": email, "role": account["role"]})
                        continue

                    password_hash = _hash_password(account["password"])
                    try:
                        cur.execute(
                            """
                            INSERT INTO users (name, email, password, role, status)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (
                                account["name"],
                                email,
                                password_hash,
                                account["role"],
                                account["status"],
                            ),
                        )
                    except pymysql.err.OperationalError as exc:
                        if not _is_unknown_column_error(exc):
                            raise
                        cur.execute(
                            """
                            INSERT INTO users (name, email, password, role)
                            VALUES (%s, %s, %s, %s)
                            """,
                            (
                                account["name"],
                                email,
                                password_hash,
                                account["role"],
                            ),
                        )
                    inserted.append({"email": email, "role": account["role"]})
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    return {"inserted": inserted, "skipped": skipped}


if __name__ == "__main__":
    result = seed_users()
    for item in result["inserted"]:
        print(f"INSERTED email={item['email']} role={item['role']}")
    for item in result["skipped"]:
        print(f"SKIPPED  email={item['email']} role={item['role']} (already exists)")
    print(
        f"Done: inserted={len(result['inserted'])} skipped={len(result['skipped'])}"
    )

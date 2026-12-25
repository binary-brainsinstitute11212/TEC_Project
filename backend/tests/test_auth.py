import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import bcrypt
import jwt

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app as app_module  # noqa: E402
import auth as auth_module  # noqa: E402
import db as db_module  # noqa: E402

TEST_JWT_SECRET = "unit-test-only-secret-key-do-not-use-in-prod-32bytes"


def _make_mysql_user(user_id, email, password, role="User", status="ACTIVE", include_status=True):
    row = {
        "id": user_id,
        "name": f"Test {role}",
        "email": email,
        "password": bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8"),
        "role": role,
    }
    if include_status:
        row["status"] = status
    return row


class FakeUserDB:
    def __init__(self, users):
        self.users = users

    def get_user_by_email(self, email):
        target = (email or "").strip().lower()
        for user in self.users:
            if user["email"].lower() == target:
                return dict(user)
        return None

    def get_user_by_id(self, user_id):
        target = str(user_id)
        for user in self.users:
            if str(user["id"]) == target:
                return dict(user)
        return None


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.user_pw = "TestUserPass!1"
        self.admin_pw = "TestAdminPass!1"
        self.no_status_pw = "TestNoStatus!1"
        self.fake_db = FakeUserDB(
            [
                _make_mysql_user(1, "user@test.local", self.user_pw, role="User", status="ACTIVE"),
                _make_mysql_user(2, "admin@test.local", self.admin_pw, role="Admin", status="ACTIVE"),
                _make_mysql_user(3, "inactive@test.local", self.user_pw, role="User", status="INACTIVE"),
                _make_mysql_user(4, "guest@test.local", self.user_pw, role="Guest", status="ACTIVE"),
                _make_mysql_user(
                    5,
                    "legacy@test.local",
                    self.no_status_pw,
                    role="User",
                    include_status=False,
                ),
            ]
        )

        self.env_patch = patch.dict(
            os.environ,
            {"JWT_SECRET": TEST_JWT_SECRET, "JWT_EXPIRES_MINUTES": "60"},
            clear=False,
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

        self.by_email_patch = patch.object(
            db_module, "get_user_by_email", side_effect=self.fake_db.get_user_by_email
        )
        self.by_id_patch = patch.object(
            db_module, "get_user_by_id", side_effect=self.fake_db.get_user_by_id
        )
        self.by_email_patch.start()
        self.by_id_patch.start()
        self.addCleanup(self.by_email_patch.stop)
        self.addCleanup(self.by_id_patch.stop)

        self.client = app_module.app.test_client()

    def test_health_still_passes_with_cors(self):
        res = self.client.get("/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"status": "ok"})
        self.assertEqual(
            res.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )

    def test_login_user_success_returns_jwt_and_safe_user(self):
        res = self.client.post(
            "/api/auth/login",
            json={"email": "user@test.local", "password": self.user_pw},
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["token_type"], "Bearer")
        self.assertEqual(body["user"]["role"], "USER")
        self.assertEqual(body["user"]["status"], "ACTIVE")
        self.assertNotIn("password", body["user"])
        self.assertNotIn("password_hash", body["user"])
        self.assertNotIn(self.user_pw, res.get_data(as_text=True))

        claims = jwt.decode(
            body["token"],
            TEST_JWT_SECRET,
            algorithms=[auth_module.JWT_ALGORITHM],
        )
        self.assertEqual(claims["sub"], "1")
        self.assertEqual(claims["role"], "USER")
        self.assertIn("exp", claims)

    def test_login_admin_success_returns_jwt_and_safe_user(self):
        res = self.client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": self.admin_pw},
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["user"]["role"], "ADMIN")
        self.assertNotIn("password", body["user"])

        claims = jwt.decode(
            body["token"],
            TEST_JWT_SECRET,
            algorithms=[auth_module.JWT_ALGORITHM],
        )
        self.assertEqual(claims["sub"], "2")
        self.assertEqual(claims["role"], "ADMIN")

    def test_login_allowed_when_status_column_absent(self):
        res = self.client.post(
            "/api/auth/login",
            json={"email": "legacy@test.local", "password": self.no_status_pw},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["user"]["status"], "ACTIVE")

    def test_login_wrong_password_and_unknown_email_same_error(self):
        wrong_pw = self.client.post(
            "/api/auth/login",
            json={"email": "user@test.local", "password": "WrongPassword123!"},
        )
        unknown_email = self.client.post(
            "/api/auth/login",
            json={"email": "nobody@test.local", "password": "WrongPassword123!"},
        )
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertEqual(unknown_email.status_code, 401)
        self.assertEqual(wrong_pw.get_json(), unknown_email.get_json())

    def test_login_inactive_user_blocked(self):
        res = self.client.post(
            "/api/auth/login",
            json={"email": "inactive@test.local", "password": self.user_pw},
        )
        self.assertEqual(res.status_code, 403)
        self.assertNotIn("token", res.get_json())

    def test_login_disallowed_role_blocked(self):
        res = self.client.post(
            "/api/auth/login",
            json={"email": "guest@test.local", "password": self.user_pw},
        )
        self.assertEqual(res.status_code, 403)
        self.assertNotIn("token", res.get_json())

    def test_login_fails_closed_when_jwt_secret_missing(self):
        with patch.dict(os.environ, {"JWT_SECRET": ""}, clear=False):
            res = self.client.post(
                "/api/auth/login",
                json={"email": "user@test.local", "password": self.user_pw},
            )
        self.assertEqual(res.status_code, 500)
        self.assertNotIn("token", res.get_json())

    def test_login_db_error_returns_500_without_leaking_details(self):
        with patch.object(
            db_module, "get_user_by_email", side_effect=RuntimeError("secret connection info")
        ):
            res = self.client.post(
                "/api/auth/login",
                json={"email": "user@test.local", "password": self.user_pw},
            )
        self.assertEqual(res.status_code, 500)
        self.assertNotIn("secret connection info", res.get_data(as_text=True))

    def test_me_without_token_returns_401(self):
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_me_with_expired_token_returns_401(self):
        expired_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        token = jwt.encode(
            {"sub": "1", "role": "USER", "exp": int(expired_at.timestamp())},
            TEST_JWT_SECRET,
            algorithm=auth_module.JWT_ALGORITHM,
        )
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 401)

    def test_me_with_invalid_token_returns_401(self):
        res = self.client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        )
        self.assertEqual(res.status_code, 401)

    def test_me_with_wrong_role_returns_403(self):
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        token = jwt.encode(
            {"sub": "1", "role": "GUEST", "exp": int(expires_at.timestamp())},
            TEST_JWT_SECRET,
            algorithm=auth_module.JWT_ALGORITHM,
        )
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 403)

    def test_me_with_valid_user_and_admin_tokens(self):
        for email, pw, expected_role in (
            ("user@test.local", self.user_pw, "USER"),
            ("admin@test.local", self.admin_pw, "ADMIN"),
        ):
            with self.subTest(role=expected_role):
                login_res = self.client.post(
                    "/api/auth/login",
                    json={"email": email, "password": pw},
                )
                token = login_res.get_json()["token"]
                me_res = self.client.get(
                    "/api/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                self.assertEqual(me_res.status_code, 200)
                user = me_res.get_json()["user"]
                self.assertEqual(user["role"], expected_role)
                self.assertNotIn("password", user)
                self.assertNotIn("password_hash", user)

    def test_me_fails_closed_when_jwt_secret_missing(self):
        login_res = self.client.post(
            "/api/auth/login",
            json={"email": "user@test.local", "password": self.user_pw},
        )
        token = login_res.get_json()["token"]
        with patch.dict(os.environ, {"JWT_SECRET": ""}, clear=False):
            res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 500)


if __name__ == "__main__":
    unittest.main()

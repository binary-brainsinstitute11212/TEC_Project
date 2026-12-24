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
import seed_users  # noqa: E402

TEST_JWT_SECRET = "unit-test-only-secret-key-do-not-use-in-prod-32bytes"


def _make_user(user_id, email, password, role="USER", status="ACTIVE"):
    return {
        "id": user_id,
        "name": "Test User",
        "email": email,
        "password_hash": bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8"),
        "role": role,
        "status": status,
    }


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(
            os.environ,
            {"JWT_SECRET": TEST_JWT_SECRET, "JWT_EXPIRES_MINUTES": "60"},
            clear=False,
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.client = app_module.app.test_client()

    def test_health_still_passes_with_cors(self):
        res = self.client.get("/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"status": "ok"})
        self.assertEqual(
            res.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )

    def test_login_success_returns_jwt_and_safe_user(self):
        res = self.client.post(
            "/api/auth/login",
            json={
                "email": seed_users._SEED_DUMMY_EMAIL,
                "password": seed_users._SEED_DUMMY_PASSWORD,
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIn("token", body)
        self.assertEqual(body["token_type"], "Bearer")
        self.assertIn("expires_at", body)
        self.assertNotIn("password", body["user"])
        self.assertNotIn("password_hash", body["user"])
        self.assertNotIn("password_hash", res.get_data(as_text=True))
        self.assertNotIn(seed_users._SEED_DUMMY_PASSWORD, res.get_data(as_text=True))
        self.assertEqual(
            set(body["user"].keys()),
            {"id", "name", "email", "role", "status"},
        )

        claims = jwt.decode(
            body["token"],
            TEST_JWT_SECRET,
            algorithms=[auth_module.JWT_ALGORITHM],
        )
        self.assertEqual(claims["sub"], "1")
        self.assertEqual(claims["role"], "USER")
        self.assertIn("exp", claims)

    def test_login_wrong_password_and_unknown_email_same_error(self):
        wrong_pw = self.client.post(
            "/api/auth/login",
            json={
                "email": seed_users._SEED_DUMMY_EMAIL,
                "password": "WrongPassword123!",
            },
        )
        unknown_email = self.client.post(
            "/api/auth/login",
            json={
                "email": "nobody@tec.local",
                "password": "WrongPassword123!",
            },
        )
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertEqual(unknown_email.status_code, 401)
        self.assertEqual(wrong_pw.get_json(), unknown_email.get_json())

    def test_login_inactive_user_blocked(self):
        inactive_user = _make_user(
            user_id=2,
            email="inactive@tec.local",
            password="InactivePassword1!",
            role="USER",
            status="INACTIVE",
        )
        with patch.object(seed_users, "get_user_by_email", return_value=inactive_user) as mock_get:
            res = self.client.post(
                "/api/auth/login",
                json={"email": "inactive@tec.local", "password": "InactivePassword1!"},
            )
            mock_get.assert_called_once_with("inactive@tec.local")
        self.assertEqual(res.status_code, 403)
        self.assertNotIn("token", res.get_json())

    def test_login_non_user_role_blocked(self):
        admin_user = _make_user(
            user_id=3,
            email="admin@tec.local",
            password="AdminPassword1!",
            role="ADMIN",
            status="ACTIVE",
        )
        with patch.object(seed_users, "get_user_by_email", return_value=admin_user):
            res = self.client.post(
                "/api/auth/login",
                json={"email": "admin@tec.local", "password": "AdminPassword1!"},
            )
        self.assertEqual(res.status_code, 403)
        self.assertNotIn("token", res.get_json())

    def test_login_fails_closed_when_jwt_secret_missing(self):
        with patch.dict(os.environ, {"JWT_SECRET": ""}, clear=False):
            res = self.client.post(
                "/api/auth/login",
                json={
                    "email": seed_users._SEED_DUMMY_EMAIL,
                    "password": seed_users._SEED_DUMMY_PASSWORD,
                },
            )
        self.assertEqual(res.status_code, 500)
        self.assertNotIn("token", res.get_json())

    def test_me_without_token_returns_401(self):
        res = self.client.get("/api/auth/me")
        self.assertEqual(res.status_code, 401)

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
            {"sub": "1", "role": "ADMIN", "exp": int(expires_at.timestamp())},
            TEST_JWT_SECRET,
            algorithm=auth_module.JWT_ALGORITHM,
        )
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 403)

    def test_me_with_valid_token_returns_user_without_hash(self):
        login_res = self.client.post(
            "/api/auth/login",
            json={
                "email": seed_users._SEED_DUMMY_EMAIL,
                "password": seed_users._SEED_DUMMY_PASSWORD,
            },
        )
        token = login_res.get_json()["token"]
        me_res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me_res.status_code, 200)
        body = me_res.get_json()
        self.assertIn("user", body)
        self.assertEqual(
            set(body["user"].keys()),
            {"id", "name", "email", "role", "status"},
        )
        self.assertNotIn("password", body["user"])
        self.assertNotIn("password_hash", body["user"])
        self.assertNotIn("password_hash", me_res.get_data(as_text=True))
        self.assertNotIn(seed_users._SEED_DUMMY_PASSWORD, me_res.get_data(as_text=True))

    def test_me_fails_closed_when_jwt_secret_missing(self):
        login_res = self.client.post(
            "/api/auth/login",
            json={
                "email": seed_users._SEED_DUMMY_EMAIL,
                "password": seed_users._SEED_DUMMY_PASSWORD,
            },
        )
        token = login_res.get_json()["token"]
        with patch.dict(os.environ, {"JWT_SECRET": ""}, clear=False):
            res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 500)


if __name__ == "__main__":
    unittest.main()

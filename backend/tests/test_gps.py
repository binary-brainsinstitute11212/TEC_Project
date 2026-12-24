import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app as app_module  # noqa: E402
import auth as auth_module  # noqa: E402

TEST_JWT_SECRET = "unit-test-only-gps-secret-key-do-not-use-in-prod-32"
# Synthetic test-only coordinates (not real college coordinates).
TEST_COLLEGE_LAT = "10.0000"
TEST_COLLEGE_LNG = "20.0000"
TEST_RADIUS_METERS = "200"


def _make_token(role="USER"):
    exp = datetime.now(timezone.utc) + timedelta(minutes=30)
    return jwt.encode(
        {"sub": "1", "role": role, "exp": int(exp.timestamp())},
        TEST_JWT_SECRET,
        algorithm=auth_module.JWT_ALGORITHM,
    )


class GpsVerifyTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(
            os.environ,
            {
                "JWT_SECRET": TEST_JWT_SECRET,
                "COLLEGE_LAT": TEST_COLLEGE_LAT,
                "COLLEGE_LNG": TEST_COLLEGE_LNG,
                "GPS_RADIUS_METERS": TEST_RADIUS_METERS,
            },
            clear=False,
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.client = app_module.app.test_client()
        self.user_headers = {"Authorization": f"Bearer {_make_token('USER')}"}

    def test_verify_inside_point_returns_200_inside_true(self):
        # ~55 meters north of synthetic center point
        res = self.client.post(
            "/api/gps/verify",
            headers=self.user_headers,
            json={"latitude": 10.0005, "longitude": 20.0, "accuracy": 10},
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIs(body["inside"], True)
        self.assertEqual(body["radius_meters"], 200.0)
        self.assertGreater(body["distance_meters"], 0)
        self.assertLessEqual(body["distance_meters"], 200.0)

    def test_verify_outside_point_returns_200_inside_false(self):
        # ~1.1 km north of synthetic center point
        res = self.client.post(
            "/api/gps/verify",
            headers=self.user_headers,
            json={"latitude": 10.01, "longitude": 20.0, "accuracy": 12},
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIs(body["inside"], False)
        self.assertEqual(body["radius_meters"], 200.0)
        self.assertGreater(body["distance_meters"], 200.0)

    def test_verify_default_radius_when_env_unset(self):
        with patch.dict(os.environ, {"GPS_RADIUS_METERS": ""}, clear=False):
            res = self.client.post(
                "/api/gps/verify",
                headers=self.user_headers,
                json={"latitude": 10.0, "longitude": 20.0, "accuracy": 5},
            )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIs(body["inside"], True)
        self.assertEqual(body["distance_meters"], 0.0)
        self.assertEqual(body["radius_meters"], 200.0)

    def test_verify_invalid_coords_return_400(self):
        invalid_payloads = [
            {"latitude": 91, "longitude": 20.0, "accuracy": 5},
            {"latitude": -91, "longitude": 20.0, "accuracy": 5},
            {"latitude": 10.0, "longitude": 181, "accuracy": 5},
            {"latitude": 10.0, "longitude": -181, "accuracy": 5},
            {"latitude": 10.0, "longitude": 20.0, "accuracy": -1},
            {"latitude": "10.0", "longitude": 20.0, "accuracy": 5},
            {"latitude": True, "longitude": 20.0, "accuracy": 5},
            {"latitude": 10.0, "longitude": 20.0},
            {},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                res = self.client.post(
                    "/api/gps/verify",
                    headers=self.user_headers,
                    json=payload,
                )
                self.assertEqual(res.status_code, 400)

    def test_verify_missing_token_returns_401(self):
        res = self.client.post(
            "/api/gps/verify",
            json={"latitude": 10.0, "longitude": 20.0, "accuracy": 5},
        )
        self.assertEqual(res.status_code, 401)

    def test_verify_wrong_role_returns_403(self):
        admin_headers = {"Authorization": f"Bearer {_make_token('ADMIN')}"}
        res = self.client.post(
            "/api/gps/verify",
            headers=admin_headers,
            json={"latitude": 10.0, "longitude": 20.0, "accuracy": 5},
        )
        self.assertEqual(res.status_code, 403)

    def test_verify_missing_college_coords_returns_500(self):
        for key in ("COLLEGE_LAT", "COLLEGE_LNG"):
            with self.subTest(missing=key):
                with patch.dict(os.environ, {key: ""}, clear=False):
                    res = self.client.post(
                        "/api/gps/verify",
                        headers=self.user_headers,
                        json={"latitude": 10.0, "longitude": 20.0, "accuracy": 5},
                    )
                self.assertEqual(res.status_code, 500)
                self.assertIn("GPS configuration missing", res.get_json()["error"])

    def test_verify_invalid_config_returns_500(self):
        with patch.dict(os.environ, {"GPS_RADIUS_METERS": "-50"}, clear=False):
            res = self.client.post(
                "/api/gps/verify",
                headers=self.user_headers,
                json={"latitude": 10.0, "longitude": 20.0, "accuracy": 5},
            )
        self.assertEqual(res.status_code, 500)
        self.assertIn("GPS configuration invalid", res.get_json()["error"])


if __name__ == "__main__":
    unittest.main()

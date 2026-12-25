import csv
import io
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app as app_module  # noqa: E402
import attendance as attendance_module  # noqa: E402
import auth as auth_module  # noqa: E402
import db as db_module  # noqa: E402

TEST_JWT_SECRET = "unit-test-only-attendance-secret-key-32-bytes"
# Synthetic test-only coordinates (not real college coordinates).
TEST_COLLEGE_LAT = "10.0000"
TEST_COLLEGE_LNG = "20.0000"
TEST_RADIUS_METERS = "200"
INSIDE_COORDS = {"latitude": 10.0005, "longitude": 20.0, "accuracy": 10}
OUTSIDE_COORDS = {"latitude": 10.01, "longitude": 20.0, "accuracy": 10}

WEEKDAY_MONDAY = date(2026, 12, 21)
WEEKDAY_TUESDAY = date(2026, 12, 22)
WEEKEND_SATURDAY = date(2026, 12, 26)
WEEKEND_SUNDAY = date(2026, 12, 27)


def _make_headers(user_id="1", role="USER"):
    exp = datetime.now(timezone.utc) + timedelta(minutes=30)
    token = jwt.encode(
        {"sub": str(user_id), "role": role, "exp": int(exp.timestamp())},
        TEST_JWT_SECRET,
        algorithm=auth_module.JWT_ALGORITHM,
    )
    return {"Authorization": f"Bearer {token}"}


class FakeAttendanceDB:
    def __init__(self):
        self.rows = []
        self.next_id = 1

    def insert_attendance(self, user_id, attendance_date, attendance_type, status):
        uid = int(user_id)
        for existing in self.rows:
            if existing["user_id"] == uid and existing["attendance_date"] == attendance_date:
                raise db_module.DuplicateRecordError("Attendance already recorded for today")
        row = {
            "id": self.next_id,
            "user_id": uid,
            "attendance_date": attendance_date,
            "type": attendance_type,
            "status": status,
        }
        self.next_id += 1
        self.rows.append(row)
        return dict(row)

    def get_attendance_by_user_and_date(self, user_id, attendance_date):
        uid = int(user_id)
        for row in self.rows:
            if row["user_id"] == uid and row["attendance_date"] == attendance_date:
                return dict(row)
        return None

    def get_attendance_for_user(self, user_id, month=None, ascending=False):
        uid = int(user_id)
        matches = [
            dict(row)
            for row in self.rows
            if row["user_id"] == uid
            and (month is None or row["attendance_date"].startswith(f"{month}-"))
        ]
        matches.sort(key=lambda r: (r["attendance_date"], r["id"]), reverse=not ascending)
        return matches


class AttendanceTests(unittest.TestCase):
    def setUp(self):
        self.fake_db = FakeAttendanceDB()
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

        p1 = patch.object(db_module, "insert_attendance", side_effect=self.fake_db.insert_attendance)
        p2 = patch.object(
            db_module,
            "get_attendance_by_user_and_date",
            side_effect=self.fake_db.get_attendance_by_user_and_date,
        )
        p3 = patch.object(
            db_module,
            "get_attendance_for_user",
            side_effect=self.fake_db.get_attendance_for_user,
        )
        for p in (p1, p2, p3):
            p.start()
            self.addCleanup(p.stop)

        self.client = app_module.app.test_client()
        self.user1 = _make_headers("1", "USER")
        self.user2 = _make_headers("2", "USER")

    def test_present_inside_saves_type_present_and_pending(self):
        with patch.object(attendance_module, "get_today_date", return_value=WEEKDAY_MONDAY):
            res = self.client.post(
                "/api/attendance/present",
                headers=self.user1,
                json=INSIDE_COORDS,
            )
        self.assertEqual(res.status_code, 201)
        body = res.get_json()
        self.assertEqual(body["record"]["type"], "PRESENT")
        self.assertEqual(body["record"]["status"], "PENDING")
        self.assertEqual(body["record"]["display_status"], "PENDING")
        self.assertEqual(body["record"]["attendance_date"], "2026-12-21")
        self.assertEqual(self.fake_db.rows[0]["type"], "Present")
        self.assertEqual(self.fake_db.rows[0]["status"], "Pending")
        self.assertIs(body["gps"]["inside"], True)

    def test_present_outside_returns_403_and_creates_no_record(self):
        with patch.object(attendance_module, "get_today_date", return_value=WEEKDAY_MONDAY):
            res = self.client.post(
                "/api/attendance/present",
                headers=self.user1,
                json=OUTSIDE_COORDS,
            )
            today_res = self.client.get("/api/attendance/today", headers=self.user1)

        self.assertEqual(res.status_code, 403)
        self.assertIs(res.get_json()["inside"], False)
        self.assertEqual(today_res.status_code, 200)
        self.assertIsNone(today_res.get_json()["record"])
        self.assertEqual(len(self.fake_db.rows), 0)

    def test_present_and_leave_blocked_on_weekend(self):
        for weekend_day in (WEEKEND_SATURDAY, WEEKEND_SUNDAY):
            with self.subTest(day=weekend_day.isoformat()):
                with patch.object(attendance_module, "get_today_date", return_value=weekend_day):
                    p_res = self.client.post(
                        "/api/attendance/present",
                        headers=self.user1,
                        json=INSIDE_COORDS,
                    )
                    l_res = self.client.post("/api/attendance/leave", headers=self.user1)
                    t_res = self.client.get("/api/attendance/today", headers=self.user1)

                self.assertEqual(p_res.status_code, 400)
                self.assertEqual(l_res.status_code, 400)
                self.assertIsNone(t_res.get_json()["record"])

    def test_present_duplicate_same_day_returns_409(self):
        with patch.object(attendance_module, "get_today_date", return_value=WEEKDAY_MONDAY):
            first = self.client.post(
                "/api/attendance/present",
                headers=self.user1,
                json=INSIDE_COORDS,
            )
            second = self.client.post(
                "/api/attendance/present",
                headers=self.user1,
                json=INSIDE_COORDS,
            )
            leave_same_day = self.client.post("/api/attendance/leave", headers=self.user1)

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(leave_same_day.status_code, 409)

    def test_leave_weekday_saves_type_leave_and_pending_without_gps(self):
        with patch.object(attendance_module, "get_today_date", return_value=WEEKDAY_MONDAY):
            first = self.client.post("/api/attendance/leave", headers=self.user1)
            second = self.client.post("/api/attendance/leave", headers=self.user1)

        self.assertEqual(first.status_code, 201)
        record = first.get_json()["record"]
        self.assertEqual(record["type"], "LEAVE")
        self.assertEqual(record["status"], "PENDING")
        self.assertEqual(record["display_status"], "PENDING")
        self.assertEqual(self.fake_db.rows[0]["type"], "Leave")
        self.assertEqual(self.fake_db.rows[0]["status"], "Pending")
        self.assertEqual(second.status_code, 409)

    def test_today_history_percentage_and_csv_own_records_only(self):
        # Seed mixed statuses directly into fake DB to simulate admin decisions too.
        self.fake_db.insert_attendance(1, "2026-11-20", "Present", "Approved")
        self.fake_db.insert_attendance(1, "2026-12-21", "Present", "Pending")
        self.fake_db.insert_attendance(1, "2026-12-22", "Leave", "Pending")
        self.fake_db.insert_attendance(1, "2026-12-23", "Present", "Rejected")
        self.fake_db.insert_attendance(2, "2026-12-21", "Leave", "Approved")

        with patch.object(attendance_module, "get_today_date", return_value=WEEKDAY_TUESDAY):
            today_u1 = self.client.get("/api/attendance/today", headers=self.user1)
            today_u2 = self.client.get("/api/attendance/today", headers=self.user2)

        self.assertEqual(today_u1.status_code, 200)
        self.assertEqual(today_u1.get_json()["record"]["type"], "LEAVE")
        self.assertEqual(today_u1.get_json()["record"]["status"], "PENDING")
        self.assertEqual(today_u1.get_json()["record"]["display_status"], "PENDING")
        self.assertEqual(today_u2.status_code, 200)
        self.assertIsNone(today_u2.get_json()["record"])

        hist_dec = self.client.get("/api/attendance/history?month=2026-12", headers=self.user1)
        self.assertEqual(hist_dec.status_code, 200)
        records = hist_dec.get_json()["records"]
        self.assertEqual(len(records), 3)
        self.assertTrue(all(r["user_id"] == "1" for r in records))
        self.assertEqual(
            [r["attendance_date"] for r in records],
            ["2026-12-23", "2026-12-22", "2026-12-21"],
        )
        self.assertEqual(
            [r["display_status"] for r in records],
            ["REJECTED", "PENDING", "PENDING"],
        )

        self.assertEqual(
            self.client.get("/api/attendance/history?month=2026-13", headers=self.user1).status_code,
            400,
        )

        # User 1 total: 4 rows (1 approved present, 1 pending present, 1 pending leave, 1 rejected)
        pct_all = self.client.get("/api/attendance/percentage", headers=self.user1)
        self.assertEqual(pct_all.status_code, 200)
        pct_body = pct_all.get_json()
        self.assertEqual(pct_body["total_records"], 4)
        self.assertEqual(pct_body["present_count"], 1)
        self.assertEqual(pct_body["present_requested_count"], 1)
        self.assertEqual(pct_body["leave_requested_count"], 1)
        self.assertEqual(pct_body["rejected_count"], 1)
        self.assertAlmostEqual(pct_body["percentage"], 50.0, places=2)

        csv_res = self.client.get("/api/attendance/export.csv?month=2026-12", headers=self.user1)
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.content_type)
        parsed = list(csv.DictReader(io.StringIO(csv_res.get_data(as_text=True))))
        self.assertEqual(len(parsed), 3)
        self.assertTrue(all(row["user_id"] == "1" for row in parsed))
        self.assertEqual(
            [row["attendance_date"] for row in parsed],
            ["2026-12-21", "2026-12-22", "2026-12-23"],
        )

    def test_percentage_empty_returns_zero(self):
        res = self.client.get("/api/attendance/percentage", headers=self.user2)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["total_records"], 0)
        self.assertEqual(res.get_json()["percentage"], 0.0)

    def test_all_endpoints_require_token_401(self):
        checks = [
            ("POST", "/api/attendance/present"),
            ("POST", "/api/attendance/leave"),
            ("GET", "/api/attendance/today"),
            ("GET", "/api/attendance/history"),
            ("GET", "/api/attendance/percentage"),
            ("GET", "/api/attendance/export.csv"),
        ]
        for method, path in checks:
            with self.subTest(method=method, path=path):
                res = self.client.open(path, method=method)
                self.assertEqual(res.status_code, 401)

    def test_wrong_role_returns_403(self):
        admin_headers = _make_headers("9", "ADMIN")
        self.assertEqual(
            self.client.get("/api/attendance/today", headers=admin_headers).status_code,
            403,
        )

    def test_db_error_returns_500(self):
        with patch.object(
            db_module, "get_attendance_for_user", side_effect=RuntimeError("db down")
        ):
            res = self.client.get("/api/attendance/history", headers=self.user1)
        self.assertEqual(res.status_code, 500)
        self.assertNotIn("db down", res.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()

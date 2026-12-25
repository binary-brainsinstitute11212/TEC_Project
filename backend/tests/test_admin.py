import csv
import io
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import bcrypt
import jwt

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import admin as admin_module  # noqa: E402
import app as app_module  # noqa: E402
import auth as auth_module  # noqa: E402
import db as db_module  # noqa: E402

TEST_JWT_SECRET = "unit-test-only-admin-secret-key-32-bytes-long"


def _make_headers(user_id="1", role="ADMIN"):
    exp = datetime.now(timezone.utc) + timedelta(minutes=30)
    token = jwt.encode(
        {"sub": str(user_id), "role": role, "exp": int(exp.timestamp())},
        TEST_JWT_SECRET,
        algorithm=auth_module.JWT_ALGORITHM,
    )
    return {"Authorization": f"Bearer {token}"}


class FakeAdminDB:
    def __init__(self):
        self.users = [
            {
                "id": 1,
                "name": "Admin One",
                "email": "admin1@test.local",
                "password": bcrypt.hashpw(b"AdminPass!1", bcrypt.gensalt()).decode("utf-8"),
                "role": "Admin",
                "status": "ACTIVE",
            },
            {
                "id": 2,
                "name": "Alice Student",
                "email": "alice@test.local",
                "password": bcrypt.hashpw(b"AlicePass!1", bcrypt.gensalt()).decode("utf-8"),
                "role": "User",
                "status": "ACTIVE",
            },
            {
                "id": 3,
                "name": "Bob Student",
                "email": "bob@test.local",
                "password": bcrypt.hashpw(b"BobPass!1", bcrypt.gensalt()).decode("utf-8"),
                "role": "User",
                "status": "ACTIVE",
            },
        ]
        self.attendance = [
            {
                "id": 10,
                "user_id": 2,
                "attendance_date": "2026-12-01",
                "type": "Present",
                "status": "Approved",
            },
            {
                "id": 11,
                "user_id": 2,
                "attendance_date": "2026-12-02",
                "type": "Present",
                "status": "Pending",
            },
            {
                "id": 12,
                "user_id": 3,
                "attendance_date": "2026-12-02",
                "type": "Leave",
                "status": "Pending",
            },
            {
                "id": 13,
                "user_id": 1,
                "attendance_date": "2026-12-02",
                "type": "Present",
                "status": "Pending",
            },
        ]
        self.next_user_id = 4

    def _find_user(self, user_id):
        for u in self.users:
            if int(u["id"]) == int(user_id):
                return u
        return None

    def _safe_user(self, u):
        return {
            "id": u["id"],
            "name": u["name"],
            "email": u["email"],
            "role": u["role"],
            "status": u["status"],
        }

    def list_users(self, search="", role="", status=""):
        search_l = search.strip().lower()
        role_u = role.strip().upper()
        status_u = status.strip().upper()
        out = []
        for u in sorted(self.users, key=lambda x: (x["name"], x["id"])):
            if search_l and search_l not in u["name"].lower() and search_l not in u["email"].lower():
                continue
            if role_u and u["role"].upper() != role_u:
                continue
            if status_u and u["status"].upper() != status_u:
                continue
            out.append(self._safe_user(u))
        return out

    def get_regular_users(self):
        return [
            {"id": u["id"], "name": u["name"], "email": u["email"]}
            for u in sorted(self.users, key=lambda x: x["name"])
            if u["role"].upper() == "USER"
        ]

    def create_user(self, name, email, password_hash, role="User", status="ACTIVE"):
        if any(u["email"].lower() == email.lower() for u in self.users):
            raise db_module.DuplicateRecordError("Email already exists")
        user = {
            "id": self.next_user_id,
            "name": name,
            "email": email,
            "password": password_hash,
            "role": role,
            "status": status,
        }
        self.next_user_id += 1
        self.users.append(user)
        return self._safe_user(user)

    def update_user(self, user_id, name=None, email=None, role=None, password_hash=None):
        user = self._find_user(user_id)
        if not user:
            return None
        if email is not None and any(
            u["email"].lower() == email.lower() and int(u["id"]) != int(user_id)
            for u in self.users
        ):
            raise db_module.DuplicateRecordError("Email already exists")
        if name is not None:
            user["name"] = name
        if email is not None:
            user["email"] = email
        if role is not None:
            user["role"] = role
        if password_hash is not None:
            user["password"] = password_hash
        return self._safe_user(user)

    def update_user_status(self, user_id, status):
        user = self._find_user(user_id)
        if not user:
            return None
        user["status"] = status
        return self._safe_user(user)

    def _join(self, a):
        u = self._find_user(a["user_id"])
        return {
            "id": a["id"],
            "user_id": a["user_id"],
            "user_name": u["name"],
            "email": u["email"],
            "role": u["role"],
            "attendance_date": a["attendance_date"],
            "type": a["type"],
            "status": a["status"],
        }

    def get_pending_requests(self, type_filter=""):
        rows = [
            self._join(a)
            for a in self.attendance
            if a["status"].upper() == "PENDING"
            and (not type_filter or a["type"].upper() == type_filter.upper())
        ]
        rows.sort(key=lambda r: (r["attendance_date"], r["id"]), reverse=True)
        return rows

    def get_attendance_by_id(self, attendance_id):
        for a in self.attendance:
            if int(a["id"]) == int(attendance_id):
                return self._join(a)
        return None

    def update_pending_status(self, attendance_id, target_status):
        for a in self.attendance:
            if int(a["id"]) == int(attendance_id) and a["status"].upper() == "PENDING":
                a["status"] = target_status
                return 1
        return 0

    def get_attendance_in_range(self, start_date, end_date, order_for_report=False):
        rows = [
            self._join(a)
            for a in self.attendance
            if start_date <= a["attendance_date"] <= end_date
        ]
        if order_for_report:
            rows.sort(key=lambda r: (r["user_name"], r["attendance_date"]))
        else:
            rows.sort(key=lambda r: (r["attendance_date"], r["user_name"]), reverse=True)
        return rows


class AdminTests(unittest.TestCase):
    def setUp(self):
        self.fake_db = FakeAdminDB()
        self.env_patch = patch.dict(os.environ, {"JWT_SECRET": TEST_JWT_SECRET}, clear=False)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

        for method_name in (
            "list_users",
            "get_regular_users",
            "create_user",
            "update_user",
            "update_user_status",
            "get_pending_requests",
            "get_attendance_by_id",
            "update_pending_status",
            "get_attendance_in_range",
        ):
            p = patch.object(
                db_module,
                method_name,
                side_effect=getattr(self.fake_db, method_name),
            )
            p.start()
            self.addCleanup(p.stop)

        self.today_patch = patch.object(
            admin_module, "get_today_date", return_value=date(2026, 12, 4)
        )
        self.today_patch.start()
        self.addCleanup(self.today_patch.stop)

        self.client = app_module.app.test_client()
        self.admin_headers = _make_headers("1", "ADMIN")
        self.user_headers = _make_headers("2", "USER")

    def test_user_role_blocked_403_and_missing_token_401(self):
        endpoints = [
            ("GET", "/api/admin/users"),
            ("POST", "/api/admin/users"),
            ("PUT", "/api/admin/users/2"),
            ("PUT", "/api/admin/users/2/status"),
            ("GET", "/api/admin/pending"),
            ("PUT", "/api/admin/attendance/11/approve"),
            ("PUT", "/api/admin/attendance/11/reject"),
            ("GET", "/api/admin/attendance"),
            ("GET", "/api/admin/attendance/download"),
        ]
        for method, path in endpoints:
            with self.subTest(role="none", method=method, path=path):
                self.assertEqual(self.client.open(path, method=method).status_code, 401)
            with self.subTest(role="USER", method=method, path=path):
                res = self.client.open(path, method=method, headers=self.user_headers)
                self.assertEqual(res.status_code, 403)

    def test_users_create_list_edit_status_and_duplicate_409(self):
        # Create
        create_res = self.client.post(
            "/api/admin/users",
            headers=self.admin_headers,
            json={
                "name": "Charlie New",
                "email": "Charlie@Test.Local",
                "password": "TempPassword!123",
                "role": "User",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.get_json()["user"]
        self.assertEqual(created["email"], "charlie@test.local")
        self.assertEqual(created["role"], "USER")
        self.assertEqual(created["status"], "ACTIVE")
        self.assertNotIn("password", created)
        self.assertNotIn("TempPassword!123", create_res.get_data(as_text=True))

        stored = self.fake_db._find_user(created["id"])
        self.assertTrue(bcrypt.checkpw(b"TempPassword!123", stored["password"].encode("utf-8")))

        # Duplicate email -> 409
        dup_res = self.client.post(
            "/api/admin/users",
            headers=self.admin_headers,
            json={
                "name": "Dup",
                "email": "charlie@test.local",
                "password": "AnotherPassword!1",
            },
        )
        self.assertEqual(dup_res.status_code, 409)

        # List with search
        list_res = self.client.get(
            "/api/admin/users?search=charlie&role=USER&status=ACTIVE",
            headers=self.admin_headers,
        )
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.get_json()["count"], 1)
        self.assertEqual(list_res.get_json()["users"][0]["name"], "Charlie New")

        # Edit name & duplicate email check
        edit_res = self.client.put(
            f"/api/admin/users/{created['id']}",
            headers=self.admin_headers,
            json={"name": "Charlie Updated", "role": "Admin"},
        )
        self.assertEqual(edit_res.status_code, 200)
        self.assertEqual(edit_res.get_json()["user"]["name"], "Charlie Updated")
        self.assertEqual(edit_res.get_json()["user"]["role"], "ADMIN")

        dup_edit = self.client.put(
            f"/api/admin/users/{created['id']}",
            headers=self.admin_headers,
            json={"email": "alice@test.local"},
        )
        self.assertEqual(dup_edit.status_code, 409)

        # Deactivate & reactivate
        deact = self.client.put(
            f"/api/admin/users/{created['id']}/status",
            headers=self.admin_headers,
            json={"status": "INACTIVE"},
        )
        self.assertEqual(deact.status_code, 200)
        self.assertEqual(deact.get_json()["user"]["status"], "INACTIVE")

        react = self.client.patch(
            f"/api/admin/users/{created['id']}/status",
            headers=self.admin_headers,
            json={"status": "ACTIVE"},
        )
        self.assertEqual(react.status_code, 200)
        self.assertEqual(react.get_json()["user"]["status"], "ACTIVE")

        # Self-deactivate blocked
        self_deact = self.client.put(
            "/api/admin/users/1/status",
            headers=self.admin_headers,
            json={"status": "INACTIVE"},
        )
        self.assertEqual(self_deact.status_code, 403)

    def test_pending_approve_reject_and_guards(self):
        pending_all = self.client.get("/api/admin/pending", headers=self.admin_headers)
        self.assertEqual(pending_all.status_code, 200)
        body = pending_all.get_json()
        self.assertEqual(body["count"], 3)
        self.assertEqual(
            set(body["requests"][0].keys()),
            {"id", "userId", "userName", "email", "attendanceDate", "type", "status"},
        )

        pending_leave = self.client.get(
            "/api/admin/pending?type=LEAVE", headers=self.admin_headers
        )
        self.assertEqual(pending_leave.status_code, 200)
        self.assertEqual(pending_leave.get_json()["count"], 1)

        # Approve present request -> APPROVED / PRESENT
        approve_res = self.client.put(
            "/api/admin/attendance/11/approve", headers=self.admin_headers
        )
        self.assertEqual(approve_res.status_code, 200)
        rec = approve_res.get_json()["record"]
        self.assertEqual(rec["status"], "APPROVED")
        self.assertEqual(rec["userDisplayStatus"], "PRESENT")

        # Already processed -> 409
        repeat_res = self.client.put(
            "/api/admin/attendance/11/approve", headers=self.admin_headers
        )
        self.assertEqual(repeat_res.status_code, 409)

        # Reject leave request -> REJECTED
        reject_res = self.client.put(
            "/api/admin/attendance/12/reject", headers=self.admin_headers
        )
        self.assertEqual(reject_res.status_code, 200)
        self.assertEqual(reject_res.get_json()["record"]["status"], "REJECTED")
        self.assertEqual(reject_res.get_json()["record"]["userDisplayStatus"], "REJECTED")

        # Self-approve blocked -> 403
        self_res = self.client.put(
            "/api/admin/attendance/13/approve", headers=self.admin_headers
        )
        self.assertEqual(self_res.status_code, 403)

        # Missing -> 404
        missing_res = self.client.put(
            "/api/admin/attendance/999/approve", headers=self.admin_headers
        )
        self.assertEqual(missing_res.status_code, 404)

    def test_all_attendance_filter_and_sheik_stats_shape(self):
        # Reference date 2026-12-04 (Fri): 4 working days (Dec 1, 2, 3, 4)
        res = self.client.get(
            "/api/admin/attendance?month=12&year=2026&search=alice",
            headers=self.admin_headers,
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["period"], "2026-12")
        self.assertEqual(body["workingDays"], 4)
        self.assertEqual(body["count"], 2)
        self.assertIn("usersSummary", body)
        alice_summary = next(u for u in body["usersSummary"] if u["userId"] == 2)
        self.assertEqual(alice_summary["approvedPresentDays"], 1)
        self.assertAlmostEqual(alice_summary["attendancePercentage"], 25.0, places=2)
        self.assertIs(alice_summary["belowThreshold"], True)

        only_leave = self.client.get(
            "/api/admin/attendance?month=2026-12&type=LEAVE&status=PENDING",
            headers=self.admin_headers,
        )
        self.assertEqual(only_leave.status_code, 200)
        self.assertEqual(only_leave.get_json()["count"], 1)
        self.assertEqual(only_leave.get_json()["records"][0]["userName"], "Bob Student")

    def test_monthly_csv_download_and_formula_escape(self):
        self.fake_db.users[1]["name"] = "=SUM(A1)"
        res = self.client.get(
            "/api/admin/attendance/download?month=12&year=2026",
            headers=self.admin_headers,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/csv", res.content_type)
        self.assertIn(
            "smartattend-report-2026-12.csv",
            res.headers.get("Content-Disposition", ""),
        )
        rows = list(csv.DictReader(io.StringIO(res.get_data(as_text=True))))
        self.assertEqual(
            list(rows[0].keys()),
            ["User Name", "Email", "Attendance Date", "Type", "Status"],
        )
        self.assertEqual(len(rows), 4)
        self.assertTrue(any(r["User Name"] == "'=SUM(A1)" for r in rows))


if __name__ == "__main__":
    unittest.main()

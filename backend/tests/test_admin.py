"""Pytest suite for SmartAttend Python FastAPI backend."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

os.environ["JWT_SECRET"] = "test_secret_key_for_smartattend_admin_123456"

from app.attendance_stats import (
    build_monthly_csv,
    calculate_attendance_stats,
    escape_csv_cell,
    get_working_day_bounds,
)
from app.demo_db import InMemoryDatabase
from app.main import create_app

FIXED_TODAY = date(2026, 4, 15)  # Wednesday; 11 Mon-Fri working days elapsed


def _make_token(user: dict) -> str:
    return jwt.encode(
        {
            "sub": str(user["id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


@pytest.fixture()
def ctx():
    admin = {"id": 1, "name": "System Admin", "email": "admin@smartattend.com", "role": "ADMIN"}
    aarav = {"id": 2, "name": "Aarav Sharma", "email": "aarav@smartattend.com", "role": "USER"}
    rohan = {"id": 3, "name": "Rohan Verma", "email": "rohan@smartattend.com", "role": "USER"}

    attendance = [
        {"id": 101, "user_id": 2, "attendance_date": "2026-04-01", "type": "PRESENT", "status": "APPROVED"},
        {"id": 102, "user_id": 2, "attendance_date": "2026-04-02", "type": "PRESENT", "status": "APPROVED"},
        {"id": 103, "user_id": 2, "attendance_date": "2026-04-03", "type": "PRESENT", "status": "APPROVED"},
        {"id": 104, "user_id": 2, "attendance_date": "2026-04-06", "type": "PRESENT", "status": "APPROVED"},
        {"id": 105, "user_id": 2, "attendance_date": "2026-04-07", "type": "PRESENT", "status": "APPROVED"},
        {"id": 106, "user_id": 2, "attendance_date": "2026-04-08", "type": "PRESENT", "status": "APPROVED"},
        {"id": 107, "user_id": 2, "attendance_date": "2026-04-09", "type": "PRESENT", "status": "APPROVED"},
        {"id": 108, "user_id": 2, "attendance_date": "2026-04-10", "type": "PRESENT", "status": "APPROVED"},
        {"id": 109, "user_id": 2, "attendance_date": "2026-04-13", "type": "PRESENT", "status": "APPROVED"},
        {"id": 110, "user_id": 2, "attendance_date": "2026-04-14", "type": "LEAVE", "status": "PENDING"},
        {"id": 111, "user_id": 2, "attendance_date": "2026-04-15", "type": "PRESENT", "status": "PENDING"},
        {"id": 201, "user_id": 3, "attendance_date": "2026-04-01", "type": "PRESENT", "status": "APPROVED"},
        {"id": 202, "user_id": 3, "attendance_date": "2026-04-02", "type": "PRESENT", "status": "APPROVED"},
        {"id": 203, "user_id": 3, "attendance_date": "2026-04-03", "type": "PRESENT", "status": "APPROVED"},
        {"id": 204, "user_id": 3, "attendance_date": "2026-04-06", "type": "PRESENT", "status": "APPROVED"},
        {"id": 205, "user_id": 3, "attendance_date": "2026-04-07", "type": "LEAVE", "status": "APPROVED"},
        {"id": 206, "user_id": 3, "attendance_date": "2026-04-08", "type": "PRESENT", "status": "REJECTED"},
        {"id": 207, "user_id": 3, "attendance_date": "2026-04-15", "type": "LEAVE", "status": "PENDING"},
        {"id": 208, "user_id": 3, "attendance_date": "2026-04-14", "type": "PRESENT", "status": "PENDING"},
        {"id": 301, "user_id": 1, "attendance_date": "2026-04-15", "type": "PRESENT", "status": "PENDING"},
    ]

    db = InMemoryDatabase([admin, aarav, rohan], attendance)
    app = create_app(db, skip_auth=False, get_today=lambda: FIXED_TODAY)
    client = TestClient(app)
    return {
        "client": client,
        "admin_headers": {"Authorization": f"Bearer {_make_token(admin)}"},
        "user_headers": {"Authorization": f"Bearer {_make_token(aarav)}"},
    }


def test_working_day_bounds():
    bounds = get_working_day_bounds(2026, 4, FIXED_TODAY)
    assert bounds == {"start_date": "2026-04-01", "end_date": "2026-04-15", "working_days": 11}


def test_excludes_weekends_and_approved_leave():
    records = [
        {"attendance_date": "2026-04-01", "type": "PRESENT", "status": "APPROVED"},
        {"attendance_date": "2026-04-02", "type": "PRESENT", "status": "APPROVED"},
        {"attendance_date": "2026-04-03", "type": "LEAVE", "status": "APPROVED"},
        {"attendance_date": "2026-04-04", "type": "PRESENT", "status": "APPROVED"},  # Sat
        {"attendance_date": "2026-04-05", "type": "PRESENT", "status": "APPROVED"},  # Sun
        {"attendance_date": "2026-04-06", "type": "PRESENT", "status": "PENDING"},
        {"attendance_date": "2026-04-07", "type": "PRESENT", "status": "REJECTED"},
    ]
    stats = calculate_attendance_stats(records, 2026, 4, FIXED_TODAY)
    assert stats["workingDays"] == 11
    assert stats["approvedPresentDays"] == 2
    assert stats["approvedLeaveDays"] == 1
    assert stats["attendancePercentage"] == 18.18
    assert stats["belowThreshold"] is True


def test_csv_escaping_and_formula_safety():
    assert escape_csv_cell('=CMD("calc")') == '"\'=CMD(""calc"")"'
    assert escape_csv_cell("Doe, John") == '"Doe, John"'
    csv_text = build_monthly_csv(
        [
            {
                "user_name": "Alice",
                "email": "alice@smartattend.com",
                "attendance_date": "2026-04-15",
                "type": "PRESENT",
                "status": "APPROVED",
            }
        ]
    )
    assert csv_text.startswith("User Name,Email,Attendance Date,Type,Status\r\n")
    assert "Alice,alice@smartattend.com,2026-04-15,PRESENT,APPROVED" in csv_text


def test_auth_and_role_guards(ctx):
    c = ctx["client"]
    assert c.get("/api/admin/pending").status_code == 401
    assert c.get("/api/admin/pending", headers=ctx["user_headers"]).status_code == 403
    assert c.put("/api/admin/attendance/111/approve", headers=ctx["user_headers"]).status_code == 403
    assert c.get("/api/admin/attendance", headers=ctx["user_headers"]).status_code == 403
    assert c.get("/api/admin/attendance/download", headers=ctx["user_headers"]).status_code == 403


def test_pending_and_type_filter(ctx):
    c = ctx["client"]
    all_res = c.get("/api/admin/pending", headers=ctx["admin_headers"])
    assert all_res.status_code == 200
    assert all_res.json()["count"] == 5

    leave_res = c.get("/api/admin/pending?type=LEAVE", headers=ctx["admin_headers"])
    assert leave_res.status_code == 200
    assert leave_res.json()["count"] == 2
    assert all(r["type"] == "LEAVE" for r in leave_res.json()["requests"])


def test_approve_and_reject_present_and_leave(ctx):
    c = ctx["client"]
    h = ctx["admin_headers"]

    r1 = c.put("/api/admin/attendance/111/approve", headers=h)
    assert r1.status_code == 200
    assert r1.json()["record"]["status"] == "APPROVED"

    r2 = c.put("/api/admin/attendance/208/reject", headers=h)
    assert r2.status_code == 200
    assert r2.json()["record"]["status"] == "REJECTED"

    r3 = c.put("/api/admin/attendance/110/approve", headers=h)
    assert r3.status_code == 200
    assert r3.json()["record"]["userDisplayStatus"] == "LEAVE"

    r4 = c.put("/api/admin/attendance/207/reject", headers=h)
    assert r4.status_code == 200
    assert r4.json()["record"]["userDisplayStatus"] == "REJECTED"


def test_guards_double_processing_self_approval_invalid_id(ctx):
    c = ctx["client"]
    h = ctx["admin_headers"]

    assert c.put("/api/admin/attendance/101/approve", headers=h).status_code == 409
    assert c.put("/api/admin/attendance/206/reject", headers=h).status_code == 409
    assert c.put("/api/admin/attendance/301/approve", headers=h).status_code == 403
    assert c.put("/api/admin/attendance/abc/approve", headers=h).status_code == 400
    assert c.put("/api/admin/attendance/99999/approve", headers=h).status_code == 404


def test_filter_attendance_and_75_warning(ctx):
    c = ctx["client"]
    h = ctx["admin_headers"]

    by_name = c.get("/api/admin/attendance?month=4&year=2026&search=rohan", headers=h)
    assert by_name.status_code == 200
    records = by_name.json()["records"]
    assert len(records) > 0
    assert all(r["userName"] == "Rohan Verma" and r["belowThreshold"] is True for r in records)

    leave_approved = c.get(
        "/api/admin/attendance?month=4&year=2026&type=LEAVE&status=APPROVED", headers=h
    )
    assert leave_approved.status_code == 200
    assert leave_approved.json()["count"] == 1


def test_monthly_csv_download(ctx):
    c = ctx["client"]
    res = c.get("/api/admin/attendance/download?month=4&year=2026", headers=ctx["admin_headers"])
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "smartattend-report-2026-04.csv" in res.headers["content-disposition"]
    lines = res.text.strip().split("\r\n")
    assert lines[0] == "User Name,Email,Attendance Date,Type,Status"
    assert len(lines) >= 10

"""In-memory database adapter matching the exact MySQL `users` & `attendance` schema.

Used ONLY by `python demo_server.py` (and pytest) when local MySQL is not running.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any

from .attendance_stats import normalize_date_string, to_date_string


def _weekdays_up_to_today(ref: date) -> list[str]:
    return [
        f"{ref.year:04d}-{ref.month:02d}-{d:02d}"
        for d in range(1, ref.day + 1)
        if date(ref.year, ref.month, d).weekday() < 5
    ]


def _all_weekdays_in_month(year: int, month: int) -> list[str]:
    last_day = calendar.monthrange(year, month)[1]
    return [
        f"{year:04d}-{month:02d}-{d:02d}"
        for d in range(1, last_day + 1)
        if date(year, month, d).weekday() < 5
    ]


class InMemoryDatabase:
    def __init__(
        self,
        users: list[dict[str, Any]],
        attendance: list[dict[str, Any]],
    ) -> None:
        self.users = [dict(u) for u in users]
        self.attendance = [dict(a) for a in attendance]

    def _user_map(self) -> dict[int, dict[str, Any]]:
        return {int(u["id"]): u for u in self.users}

    def get_regular_users(self) -> list[dict[str, Any]]:
        return sorted(
            [
                {"id": u["id"], "name": u["name"], "email": u["email"]}
                for u in self.users
                if str(u["role"]).upper() == "USER"
            ],
            key=lambda x: x["name"],
        )

    def get_pending_requests(self, type_filter: str = "") -> list[dict[str, Any]]:
        umap = self._user_map()
        rows = []
        for a in self.attendance:
            if str(a["status"]).upper() != "PENDING":
                continue
            if type_filter and str(a["type"]).upper() != type_filter:
                continue
            u = umap[int(a["user_id"])]
            rows.append(
                {
                    "id": a["id"],
                    "user_id": a["user_id"],
                    "user_name": u["name"],
                    "email": u["email"],
                    "attendance_date": normalize_date_string(a["attendance_date"]),
                    "type": a["type"],
                    "status": a["status"],
                }
            )
        rows.sort(key=lambda r: (r["attendance_date"], r["id"]), reverse=True)
        return rows

    def get_attendance_by_id(self, attendance_id: int) -> dict[str, Any] | None:
        umap = self._user_map()
        for a in self.attendance:
            if int(a["id"]) == attendance_id:
                u = umap[int(a["user_id"])]
                return {
                    "id": a["id"],
                    "user_id": a["user_id"],
                    "attendance_date": normalize_date_string(a["attendance_date"]),
                    "type": a["type"],
                    "status": a["status"],
                    "user_name": u["name"],
                    "email": u["email"],
                }
        return None

    def update_pending_status(self, attendance_id: int, target_status: str) -> int:
        for a in self.attendance:
            if int(a["id"]) == attendance_id and str(a["status"]).upper() == "PENDING":
                a["status"] = target_status
                return 1
        return 0

    def get_attendance_in_range(
        self, start_date: str, end_date: str, order_for_report: bool = False
    ) -> list[dict[str, Any]]:
        umap = self._user_map()
        rows = []
        for a in self.attendance:
            d = normalize_date_string(a["attendance_date"])
            if start_date <= d <= end_date:
                u = umap[int(a["user_id"])]
                rows.append(
                    {
                        "id": a["id"],
                        "user_id": a["user_id"],
                        "user_name": u["name"],
                        "email": u["email"],
                        "role": u["role"],
                        "attendance_date": d,
                        "type": a["type"],
                        "status": a["status"],
                    }
                )
        if order_for_report:
            rows.sort(key=lambda r: (r["user_name"], r["attendance_date"]))
        else:
            rows.sort(key=lambda r: (r["attendance_date"], r["user_name"]), reverse=False)
            rows.sort(key=lambda r: r["attendance_date"], reverse=True)
        return rows


def create_seeded_demo_db(reference_date: date | None = None) -> InMemoryDatabase:
    now = reference_date or date.today()
    users = [
        {"id": 1, "name": "System Admin", "email": "admin@smartattend.com", "role": "ADMIN"},
        {"id": 2, "name": "Aarav Sharma", "email": "aarav@smartattend.com", "role": "USER"},
        {"id": 3, "name": "Priya Nair", "email": "priya@smartattend.com", "role": "USER"},
        {"id": 4, "name": "Rohan Verma", "email": "rohan@smartattend.com", "role": "USER"},
        {"id": 5, "name": "Meera Krishnan", "email": "meera@smartattend.com", "role": "USER"},
        {"id": 6, "name": "Kabir Patel", "email": "kabir@smartattend.com", "role": "USER"},
    ]

    attendance: list[dict[str, Any]] = []
    index: dict[tuple[int, str], dict[str, Any]] = {}
    next_id = 1

    def upsert(user_id: int, date_str: str, req_type: str, status: str) -> None:
        nonlocal next_id
        key = (user_id, date_str)
        if key in index:
            index[key]["type"] = req_type
            index[key]["status"] = status
        else:
            rec = {
                "id": next_id,
                "user_id": user_id,
                "attendance_date": date_str,
                "type": req_type,
                "status": status,
            }
            next_id += 1
            attendance.append(rec)
            index[key] = rec

    weekdays = _weekdays_up_to_today(now)
    for i, date_str in enumerate(weekdays):
        is_last = i == len(weekdays) - 1
        is_second_last = i == len(weekdays) - 2

        # Aarav (>85%)
        upsert(2, date_str, "PRESENT", "PENDING" if is_last else "APPROVED")

        # Priya (~80%)
        if is_second_last:
            upsert(3, date_str, "LEAVE", "APPROVED")
        elif is_last:
            upsert(3, date_str, "LEAVE", "PENDING")
        else:
            upsert(3, date_str, "PRESENT", "APPROVED")

        # Rohan (<75% warning)
        if is_last:
            upsert(4, date_str, "LEAVE", "PENDING")
        elif i % 2 == 0:
            upsert(4, date_str, "PRESENT", "APPROVED")
        elif i % 4 == 1:
            upsert(4, date_str, "LEAVE", "APPROVED")
        else:
            upsert(4, date_str, "PRESENT", "REJECTED")

        # Meera (<75% warning)
        if is_last:
            upsert(5, date_str, "PRESENT", "PENDING")
        elif i % 3 == 0:
            upsert(5, date_str, "PRESENT", "APPROVED")
        elif i % 3 == 1:
            upsert(5, date_str, "LEAVE", "REJECTED")
        else:
            upsert(5, date_str, "LEAVE", "APPROVED")

        # Kabir (>90%)
        upsert(6, date_str, "PRESENT", "REJECTED" if is_second_last else "APPROVED")

    today_str = to_date_string(now)
    upsert(2, today_str, "PRESENT", "PENDING")
    upsert(4, today_str, "LEAVE", "PENDING")

    prev_year = now.year - 1 if now.month == 1 else now.year
    prev_month = 12 if now.month == 1 else now.month - 1
    for i, date_str in enumerate(_all_weekdays_in_month(prev_year, prev_month)):
        upsert(2, date_str, "PRESENT", "APPROVED")
        upsert(3, date_str, "LEAVE" if i % 7 == 0 else "PRESENT", "APPROVED")
        upsert(4, date_str, "PRESENT" if i % 2 == 0 else "LEAVE", "APPROVED")
        upsert(5, date_str, "PRESENT", "APPROVED" if i % 3 == 0 else "REJECTED")
        upsert(6, date_str, "PRESENT", "APPROVED")

    return InMemoryDatabase(users, attendance)

"""Pure attendance calculation, validation, and CSV export helpers."""

from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any


def to_date_string(value: date | None = None) -> str:
    dt = value or date.today()
    return dt.strftime("%Y-%m-%d")


def normalize_date_string(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return str(value)[:10]


def is_weekday(date_str: str) -> bool:
    try:
        dt = date.fromisoformat(normalize_date_string(date_str))
    except ValueError:
        return False
    return dt.weekday() < 5  # Monday=0 .. Friday=4


def get_working_day_bounds(
    year: int, month: int, reference_date: date | None = None
) -> dict[str, Any]:
    ref = reference_date or date.today()
    last_day = calendar.monthrange(year, month)[1]

    if (year, month) > (ref.year, ref.month):
        return {"start_date": None, "end_date": None, "working_days": 0}

    end_day = min(ref.day, last_day) if (year, month) == (ref.year, ref.month) else last_day
    working_days = sum(
        1 for day in range(1, end_day + 1) if date(year, month, day).weekday() < 5
    )

    return {
        "start_date": f"{year:04d}-{month:02d}-01",
        "end_date": f"{year:04d}-{month:02d}-{end_day:02d}",
        "working_days": working_days,
    }


def calculate_attendance_stats(
    records: list[dict[str, Any]],
    year: int,
    month: int,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Calculates attendance % using APPROVED PRESENT records on Mon-Fri only.

    Approved LEAVE does NOT count as present.
    """
    bounds = get_working_day_bounds(year, month, reference_date)
    working_days = bounds["working_days"]
    if working_days == 0:
        return {
            "workingDays": 0,
            "approvedPresentDays": 0,
            "approvedLeaveDays": 0,
            "attendancePercentage": 0.0,
            "belowThreshold": False,
        }

    start_date = bounds["start_date"]
    end_date = bounds["end_date"]
    present_dates: set[str] = set()
    leave_dates: set[str] = set()

    for row in records:
        date_str = normalize_date_string(row.get("attendance_date"))
        if not date_str or date_str < start_date or date_str > end_date:
            continue
        if not is_weekday(date_str):
            continue

        req_type = str(row.get("type") or "").upper()
        status = str(row.get("status") or "").upper()

        if status == "APPROVED" and req_type == "PRESENT":
            present_dates.add(date_str)
        elif status == "APPROVED" and req_type == "LEAVE":
            leave_dates.add(date_str)

    approved_present = len(present_dates)
    approved_leave = len(leave_dates)
    pct = min(100.0, round((approved_present / working_days) * 100.0, 2))

    return {
        "workingDays": working_days,
        "approvedPresentDays": approved_present,
        "approvedLeaveDays": approved_leave,
        "attendancePercentage": pct,
        "belowThreshold": pct < 75.0,
    }


def parse_positive_int_id(raw_id: Any) -> int | None:
    if raw_id is None:
        return None
    s = str(raw_id).strip()
    if not re.fullmatch(r"\d+", s):
        return None
    num = int(s)
    return num if num > 0 else None


def parse_month_year(
    month_param: str | None,
    year_param: str | None,
    reference_date: date | None = None,
) -> tuple[int, int] | str:
    ref = reference_date or date.today()
    month: int | None = None
    year: int | None = None

    if month_param is not None and str(month_param).strip() != "":
        raw = str(month_param).strip()
        ym = re.fullmatch(r"(\d{4})-(\d{2})", raw)
        if ym:
            year = int(ym.group(1))
            month = int(ym.group(2))
        elif re.fullmatch(r"\d{1,2}", raw):
            month = int(raw)
        else:
            return "Invalid month parameter. Use 1-12 or YYYY-MM."

    if year_param is not None and str(year_param).strip() != "":
        raw_year = str(year_param).strip()
        if not re.fullmatch(r"\d{4}", raw_year):
            return "Invalid year parameter. Use a 4-digit year (e.g. 2026)."
        year = int(raw_year)

    if month is None:
        month = ref.month
    if year is None:
        year = ref.year

    if month < 1 or month > 12:
        return "Month must be between 1 and 12."
    if year < 2000 or year > 2100:
        return "Year must be between 2000 and 2100."

    return month, year


def get_month_date_range(year: int, month: int) -> dict[str, str]:
    last_day = calendar.monthrange(year, month)[1]
    return {
        "start_date": f"{year:04d}-{month:02d}-01",
        "end_date": f"{year:04d}-{month:02d}-{last_day:02d}",
        "label": f"{year:04d}-{month:02d}",
    }


def escape_csv_cell(value: Any) -> str:
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        s = f"'{s}"
    if any(ch in s for ch in (",", '"', "\r", "\n")):
        s = '"' + s.replace('"', '""') + '"'
    return s


def build_monthly_csv(rows: list[dict[str, Any]]) -> str:
    header = "User Name,Email,Attendance Date,Type,Status"
    lines = [
        ",".join(
            [
                escape_csv_cell(row.get("user_name") or row.get("name")),
                escape_csv_cell(row.get("email")),
                escape_csv_cell(normalize_date_string(row.get("attendance_date"))),
                escape_csv_cell(row.get("type")),
                escape_csv_cell(row.get("status")),
            ]
        )
        for row in rows
    ]
    return "\r\n".join([header, *lines]) + "\r\n"


def format_user_display_status(req_type: str, status: str) -> str:
    t = str(req_type or "").upper()
    s = str(status or "").upper()
    if s == "PENDING":
        return "PENDING"
    if s == "REJECTED":
        return "REJECTED"
    if s == "APPROVED" and t == "LEAVE":
        return "LEAVE"
    if s == "APPROVED" and t == "PRESENT":
        return "PRESENT"
    return s

"""Safe idempotent MySQL seed script using PyMySQL and bcrypt.

Populates:
  users      -> role: 'Admin' / 'User'
  attendance -> type: 'Present' / 'Leave', status: 'Pending' / 'Approved' / 'Rejected'
"""

from __future__ import annotations

import calendar
from datetime import date

import bcrypt
import pymysql

from app.config import settings


def weekdays_up_to_today(ref: date) -> list[str]:
    return [
        f"{ref.year:04d}-{ref.month:02d}-{d:02d}"
        for d in range(1, ref.day + 1)
        if date(ref.year, ref.month, d).weekday() < 5
    ]


def all_weekdays_in_month(year: int, month: int) -> list[str]:
    last_day = calendar.monthrange(year, month)[1]
    return [
        f"{year:04d}-{month:02d}-{d:02d}"
        for d in range(1, last_day + 1)
        if date(year, month, d).weekday() < 5
    ]


def upsert_user(cur, name: str, email: str, plain_password: str, role: str) -> int:
    pw_hash = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode(
        "utf-8"
    )
    cur.execute(
        """
        INSERT INTO users (name, email, password, role)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE name = VALUES(name), role = VALUES(role)
        """,
        (name, email, pw_hash, role),
    )
    cur.execute("SELECT id FROM users WHERE email = %s LIMIT 1", (email,))
    return int(cur.fetchone()[0])


def upsert_attendance(cur, user_id: int, date_str: str, req_type: str, status: str) -> None:
    cur.execute(
        """
        INSERT INTO attendance (user_id, attendance_date, type, status)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE type = VALUES(type), status = VALUES(status)
        """,
        (user_id, date_str, req_type, status),
    )


def seed() -> None:
    conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset="utf8mb4",
        autocommit=True,
    )
    now = date.today()
    today_str = now.strftime("%Y-%m-%d")

    with conn:
        with conn.cursor() as cur:
            upsert_user(cur, "System Admin", "admin@smartattend.com", "Admin@123", "Admin")
            aarav_id = upsert_user(cur, "Aarav Sharma", "aarav@smartattend.com", "User@123", "User")
            priya_id = upsert_user(cur, "Priya Nair", "priya@smartattend.com", "User@123", "User")
            rohan_id = upsert_user(cur, "Rohan Verma", "rohan@smartattend.com", "User@123", "User")
            meera_id = upsert_user(cur, "Meera Krishnan", "meera@smartattend.com", "User@123", "User")
            kabir_id = upsert_user(cur, "Kabir Patel", "kabir@smartattend.com", "User@123", "User")

            weekdays = weekdays_up_to_today(now)
            for i, d in enumerate(weekdays):
                is_last = i == len(weekdays) - 1
                is_second_last = i == len(weekdays) - 2

                # Aarav (>85%)
                upsert_attendance(cur, aarav_id, d, "Present", "Pending" if is_last else "Approved")

                # Priya (~80%)
                if is_second_last:
                    upsert_attendance(cur, priya_id, d, "Leave", "Approved")
                elif is_last:
                    upsert_attendance(cur, priya_id, d, "Leave", "Pending")
                else:
                    upsert_attendance(cur, priya_id, d, "Present", "Approved")

                # Rohan (<75% warning)
                if is_last:
                    upsert_attendance(cur, rohan_id, d, "Leave", "Pending")
                elif i % 2 == 0:
                    upsert_attendance(cur, rohan_id, d, "Present", "Approved")
                elif i % 4 == 1:
                    upsert_attendance(cur, rohan_id, d, "Leave", "Approved")
                else:
                    upsert_attendance(cur, rohan_id, d, "Present", "Rejected")

                # Meera (<75% warning)
                if is_last:
                    upsert_attendance(cur, meera_id, d, "Present", "Pending")
                elif i % 3 == 0:
                    upsert_attendance(cur, meera_id, d, "Present", "Approved")
                elif i % 3 == 1:
                    upsert_attendance(cur, meera_id, d, "Leave", "Rejected")
                else:
                    upsert_attendance(cur, meera_id, d, "Leave", "Approved")

                # Kabir (>90%)
                upsert_attendance(
                    cur, kabir_id, d, "Present", "Rejected" if is_second_last else "Approved"
                )

            upsert_attendance(cur, aarav_id, today_str, "Present", "Pending")
            upsert_attendance(cur, rohan_id, today_str, "Leave", "Pending")

            prev_year = now.year - 1 if now.month == 1 else now.year
            prev_month = 12 if now.month == 1 else now.month - 1
            for i, d in enumerate(all_weekdays_in_month(prev_year, prev_month)):
                upsert_attendance(cur, aarav_id, d, "Present", "Approved")
                upsert_attendance(cur, priya_id, d, "Leave" if i % 7 == 0 else "Present", "Approved")
                upsert_attendance(cur, rohan_id, d, "Present" if i % 2 == 0 else "Leave", "Approved")
                upsert_attendance(
                    cur, meera_id, d, "Present", "Approved" if i % 3 == 0 else "Rejected"
                )
                upsert_attendance(cur, kabir_id, d, "Present", "Approved")

    print("[Seed] Completed successfully!")
    print("  Demo Admin: admin@smartattend.com / Admin@123 (role=Admin)")
    print("  Demo Users: aarav, priya, rohan, meera, kabir @smartattend.com / User@123 (role=User)")


if __name__ == "__main__":
    seed()

"""Safe idempotent MySQL seed script using PyMySQL and bcrypt."""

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
            upsert_user(cur, "System Admin", "admin@smartattend.com", "Admin@123", "ADMIN")
            aarav_id = upsert_user(cur, "Aarav Sharma", "aarav@smartattend.com", "User@123", "USER")
            priya_id = upsert_user(cur, "Priya Nair", "priya@smartattend.com", "User@123", "USER")
            rohan_id = upsert_user(cur, "Rohan Verma", "rohan@smartattend.com", "User@123", "USER")
            meera_id = upsert_user(cur, "Meera Krishnan", "meera@smartattend.com", "User@123", "USER")
            kabir_id = upsert_user(cur, "Kabir Patel", "kabir@smartattend.com", "User@123", "USER")

            weekdays = weekdays_up_to_today(now)
            for i, d in enumerate(weekdays):
                is_last = i == len(weekdays) - 1
                is_second_last = i == len(weekdays) - 2

                upsert_attendance(cur, aarav_id, d, "PRESENT", "PENDING" if is_last else "APPROVED")

                if is_second_last:
                    upsert_attendance(cur, priya_id, d, "LEAVE", "APPROVED")
                elif is_last:
                    upsert_attendance(cur, priya_id, d, "LEAVE", "PENDING")
                else:
                    upsert_attendance(cur, priya_id, d, "PRESENT", "APPROVED")

                if is_last:
                    upsert_attendance(cur, rohan_id, d, "LEAVE", "PENDING")
                elif i % 2 == 0:
                    upsert_attendance(cur, rohan_id, d, "PRESENT", "APPROVED")
                elif i % 4 == 1:
                    upsert_attendance(cur, rohan_id, d, "LEAVE", "APPROVED")
                else:
                    upsert_attendance(cur, rohan_id, d, "PRESENT", "REJECTED")

                if is_last:
                    upsert_attendance(cur, meera_id, d, "PRESENT", "PENDING")
                elif i % 3 == 0:
                    upsert_attendance(cur, meera_id, d, "PRESENT", "APPROVED")
                elif i % 3 == 1:
                    upsert_attendance(cur, meera_id, d, "LEAVE", "REJECTED")
                else:
                    upsert_attendance(cur, meera_id, d, "LEAVE", "APPROVED")

                upsert_attendance(
                    cur, kabir_id, d, "PRESENT", "REJECTED" if is_second_last else "APPROVED"
                )

            upsert_attendance(cur, aarav_id, today_str, "PRESENT", "PENDING")
            upsert_attendance(cur, rohan_id, today_str, "LEAVE", "PENDING")

            prev_year = now.year - 1 if now.month == 1 else now.year
            prev_month = 12 if now.month == 1 else now.month - 1
            for i, d in enumerate(all_weekdays_in_month(prev_year, prev_month)):
                upsert_attendance(cur, aarav_id, d, "PRESENT", "APPROVED")
                upsert_attendance(cur, priya_id, d, "LEAVE" if i % 7 == 0 else "PRESENT", "APPROVED")
                upsert_attendance(cur, rohan_id, d, "PRESENT" if i % 2 == 0 else "LEAVE", "APPROVED")
                upsert_attendance(
                    cur, meera_id, d, "PRESENT", "APPROVED" if i % 3 == 0 else "REJECTED"
                )
                upsert_attendance(cur, kabir_id, d, "PRESENT", "APPROVED")

    print("[Seed] Completed successfully!")


if __name__ == "__main__":
    seed()

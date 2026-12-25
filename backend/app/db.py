"""MySQL database adapter using PyMySQL (shared `users` and `attendance` tables)."""

from __future__ import annotations

from typing import Any

import pymysql
from pymysql.cursors import DictCursor

from .config import settings


class MySQLDatabase:
    def _connect(self):
        return pymysql.connect(
            host=settings.db_host,
            port=settings.db_port,
            user=settings.db_user,
            password=settings.db_password,
            database=settings.db_name,
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=True,
        )

    def ping(self) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")

    def get_regular_users(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, name, email FROM users WHERE UPPER(role) = 'USER' ORDER BY name ASC"
                )
                return list(cur.fetchall())

    def get_pending_requests(self, type_filter: str = "") -> list[dict[str, Any]]:
        params: list[Any] = ["PENDING"]
        sql = """
            SELECT
                a.id,
                a.user_id,
                u.name AS user_name,
                u.email,
                a.attendance_date,
                a.type,
                a.status
            FROM attendance a
            INNER JOIN users u ON u.id = a.user_id
            WHERE UPPER(a.status) = %s
        """
        if type_filter:
            sql += " AND UPPER(a.type) = %s"
            params.append(type_filter)
        sql += " ORDER BY a.attendance_date DESC, a.id DESC"

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return list(cur.fetchall())

    def get_attendance_by_id(self, attendance_id: int) -> dict[str, Any] | None:
        sql = """
            SELECT
                a.id,
                a.user_id,
                a.attendance_date,
                a.type,
                a.status,
                u.name AS user_name,
                u.email
            FROM attendance a
            INNER JOIN users u ON u.id = a.user_id
            WHERE a.id = %s
            LIMIT 1
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (attendance_id,))
                return cur.fetchone()

    def update_pending_status(self, attendance_id: int, target_status: str) -> int:
        sql = "UPDATE attendance SET status = %s WHERE id = %s AND UPPER(status) = 'PENDING'"
        with self._connect() as conn:
            with conn.cursor() as cur:
                return cur.execute(sql, (target_status, attendance_id))

    def get_attendance_in_range(
        self, start_date: str, end_date: str, order_for_report: bool = False
    ) -> list[dict[str, Any]]:
        order_clause = (
            "ORDER BY u.name ASC, a.attendance_date ASC"
            if order_for_report
            else "ORDER BY a.attendance_date DESC, u.name ASC"
        )
        sql = f"""
            SELECT
                a.id,
                a.user_id,
                u.name AS user_name,
                u.email,
                u.role,
                a.attendance_date,
                a.type,
                a.status
            FROM attendance a
            INNER JOIN users u ON u.id = a.user_id
            WHERE a.attendance_date BETWEEN %s AND %s
            {order_clause}
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (start_date, end_date))
                return list(cur.fetchall())

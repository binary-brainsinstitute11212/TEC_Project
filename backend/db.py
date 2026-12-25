"""MySQL database helper using PyMySQL (DictCursor, utf8mb4)."""

import calendar
import contextlib
import os

import pymysql
from pymysql.cursors import DictCursor


class DuplicateRecordError(Exception):
    """Raised when a UNIQUE constraint is violated (e.g., duplicate attendance day)."""


def get_db_config() -> dict:
    host = os.getenv("DB_HOST", "localhost").strip() or "localhost"
    raw_port = os.getenv("DB_PORT", "3306").strip() or "3306"
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise RuntimeError("Database configuration invalid: DB_PORT must be an integer") from exc

    user = os.getenv("DB_USER", "").strip()
    if not user:
        raise RuntimeError("Database configuration missing: DB_USER is not set")

    password = os.getenv("DB_PASSWORD", "")

    database = os.getenv("DB_NAME", "").strip()
    if not database:
        raise RuntimeError("Database configuration missing: DB_NAME is not set")

    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
    }


def get_connection():
    return pymysql.connect(**get_db_config())


def _is_unknown_column_error(exc: Exception) -> bool:
    return (
        isinstance(exc, pymysql.err.OperationalError)
        and bool(exc.args)
        and exc.args[0] == 1054
    )


def _is_duplicate_key_error(exc: Exception) -> bool:
    return (
        isinstance(exc, pymysql.err.IntegrityError)
        and bool(exc.args)
        and exc.args[0] == 1062
    )


def _month_bounds(month: str) -> tuple[str, str]:
    year_str, month_str = month.split("-")
    year = int(year_str)
    month_num = int(month_str)
    last_day = calendar.monthrange(year, month_num)[1]
    return f"{year:04d}-{month_num:02d}-01", f"{year:04d}-{month_num:02d}-{last_day:02d}"


def get_user_by_email(email: str) -> dict | None:
    if not isinstance(email, str):
        return None
    normalized = email.strip().lower()
    if not normalized:
        return None

    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    SELECT id, name, email, password, role, status
                    FROM users
                    WHERE LOWER(email) = %s
                    LIMIT 1
                    """,
                    (normalized,),
                )
            except pymysql.err.OperationalError as exc:
                if not _is_unknown_column_error(exc):
                    raise
                cur.execute(
                    """
                    SELECT id, name, email, password, role
                    FROM users
                    WHERE LOWER(email) = %s
                    LIMIT 1
                    """,
                    (normalized,),
                )
            return cur.fetchone()


def get_user_by_id(user_id) -> dict | None:
    try:
        numeric_id = int(user_id)
    except (TypeError, ValueError):
        return None

    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    SELECT id, name, email, password, role, status
                    FROM users
                    WHERE id = %s
                    LIMIT 1
                    """,
                    (numeric_id,),
                )
            except pymysql.err.OperationalError as exc:
                if not _is_unknown_column_error(exc):
                    raise
                cur.execute(
                    """
                    SELECT id, name, email, password, role
                    FROM users
                    WHERE id = %s
                    LIMIT 1
                    """,
                    (numeric_id,),
                )
            return cur.fetchone()


def insert_attendance(
    user_id,
    attendance_date: str,
    attendance_type: str,
    status: str,
) -> dict:
    numeric_user_id = int(user_id)
    with contextlib.closing(get_connection()) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO attendance (user_id, attendance_date, type, status)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (numeric_user_id, attendance_date, attendance_type, status),
                )
                record_id = cur.lastrowid
                cur.execute(
                    """
                    SELECT id, user_id, attendance_date, type, status
                    FROM attendance
                    WHERE id = %s
                    LIMIT 1
                    """,
                    (record_id,),
                )
                row = cur.fetchone()
            conn.commit()
            return row
        except pymysql.err.IntegrityError as exc:
            conn.rollback()
            if _is_duplicate_key_error(exc):
                raise DuplicateRecordError("Attendance already recorded for today") from exc
            raise


def get_attendance_by_user_and_date(user_id, attendance_date: str) -> dict | None:
    numeric_user_id = int(user_id)
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, attendance_date, type, status
                FROM attendance
                WHERE user_id = %s AND attendance_date = %s
                LIMIT 1
                """,
                (numeric_user_id, attendance_date),
            )
            return cur.fetchone()


def get_attendance_for_user(
    user_id,
    month: str | None = None,
    ascending: bool = False,
) -> list[dict]:
    numeric_user_id = int(user_id)
    order = "ASC" if ascending else "DESC"
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            if month:
                start_date, end_date = _month_bounds(month)
                cur.execute(
                    f"""
                    SELECT id, user_id, attendance_date, type, status
                    FROM attendance
                    WHERE user_id = %s AND attendance_date BETWEEN %s AND %s
                    ORDER BY attendance_date {order}, id {order}
                    """,
                    (numeric_user_id, start_date, end_date),
                )
            else:
                cur.execute(
                    f"""
                    SELECT id, user_id, attendance_date, type, status
                    FROM attendance
                    WHERE user_id = %s
                    ORDER BY attendance_date {order}, id {order}
                    """,
                    (numeric_user_id,),
                )
            return list(cur.fetchall())


def list_users(search: str = "", role: str = "", status: str = "") -> list[dict]:
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    SELECT id, name, email, role, status
                    FROM users
                    ORDER BY name ASC, id ASC
                    """
                )
            except pymysql.err.OperationalError as exc:
                if not _is_unknown_column_error(exc):
                    raise
                cur.execute(
                    """
                    SELECT id, name, email, role
                    FROM users
                    ORDER BY name ASC, id ASC
                    """
                )
            rows = list(cur.fetchall())

    search_lower = search.strip().lower()
    role_upper = role.strip().upper()
    status_upper = status.strip().upper()

    filtered = []
    for row in rows:
        if search_lower:
            name_val = str(row.get("name") or "").lower()
            email_val = str(row.get("email") or "").lower()
            if search_lower not in name_val and search_lower not in email_val:
                continue
        if role_upper and str(row.get("role") or "").strip().upper() != role_upper:
            continue
        if status_upper:
            row_status = str(row.get("status") or "ACTIVE").strip().upper()
            if row_status != status_upper:
                continue
        filtered.append(row)
    return filtered


def get_regular_users() -> list[dict]:
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, email FROM users WHERE UPPER(role) = 'USER' ORDER BY name ASC"
            )
            return list(cur.fetchall())


def create_user(
    name: str,
    email: str,
    password_hash: str,
    role: str = "User",
    status: str = "ACTIVE",
) -> dict:
    with contextlib.closing(get_connection()) as conn:
        try:
            with conn.cursor() as cur:
                try:
                    cur.execute(
                        """
                        INSERT INTO users (name, email, password, role, status)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (name, email, password_hash, role, status),
                    )
                    user_id = cur.lastrowid
                    cur.execute(
                        "SELECT id, name, email, role, status FROM users WHERE id = %s LIMIT 1",
                        (user_id,),
                    )
                except pymysql.err.OperationalError as exc:
                    if not _is_unknown_column_error(exc):
                        raise
                    cur.execute(
                        """
                        INSERT INTO users (name, email, password, role)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (name, email, password_hash, role),
                    )
                    user_id = cur.lastrowid
                    cur.execute(
                        "SELECT id, name, email, role FROM users WHERE id = %s LIMIT 1",
                        (user_id,),
                    )
                row = cur.fetchone()
            conn.commit()
            return row
        except pymysql.err.IntegrityError as exc:
            conn.rollback()
            if _is_duplicate_key_error(exc):
                raise DuplicateRecordError("Email already exists") from exc
            raise


def update_user(
    user_id: int,
    name: str | None = None,
    email: str | None = None,
    role: str | None = None,
    password_hash: str | None = None,
) -> dict | None:
    fields = []
    params = []
    if name is not None:
        fields.append("name = %s")
        params.append(name)
    if email is not None:
        fields.append("email = %s")
        params.append(email)
    if role is not None:
        fields.append("role = %s")
        params.append(role)
    if password_hash is not None:
        fields.append("password = %s")
        params.append(password_hash)

    if not fields:
        return get_user_by_id(user_id)

    params.append(int(user_id))
    sql = f"UPDATE users SET {', '.join(fields)} WHERE id = %s"

    with contextlib.closing(get_connection()) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                try:
                    cur.execute(
                        "SELECT id, name, email, role, status FROM users WHERE id = %s LIMIT 1",
                        (int(user_id),),
                    )
                except pymysql.err.OperationalError as exc:
                    if not _is_unknown_column_error(exc):
                        raise
                    cur.execute(
                        "SELECT id, name, email, role FROM users WHERE id = %s LIMIT 1",
                        (int(user_id),),
                    )
                row = cur.fetchone()
            conn.commit()
            return row
        except pymysql.err.IntegrityError as exc:
            conn.rollback()
            if _is_duplicate_key_error(exc):
                raise DuplicateRecordError("Email already exists") from exc
            raise


def update_user_status(user_id: int, status: str) -> dict | None:
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET status = %s WHERE id = %s",
                (status, int(user_id)),
            )
            cur.execute(
                "SELECT id, name, email, role, status FROM users WHERE id = %s LIMIT 1",
                (int(user_id),),
            )
            row = cur.fetchone()
        conn.commit()
        return row


def get_pending_requests(type_filter: str = "") -> list[dict]:
    params = ["PENDING"]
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

    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())


def get_attendance_by_id(attendance_id: int) -> dict | None:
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
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (int(attendance_id),))
            return cur.fetchone()


def update_pending_status(attendance_id: int, target_status: str) -> int:
    sql = "UPDATE attendance SET status = %s WHERE id = %s AND UPPER(status) = 'PENDING'"
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            affected = cur.execute(sql, (target_status, int(attendance_id)))
        conn.commit()
        return affected


def get_attendance_in_range(
    start_date: str,
    end_date: str,
    order_for_report: bool = False,
) -> list[dict]:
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
    with contextlib.closing(get_connection()) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (start_date, end_date))
            return list(cur.fetchall())

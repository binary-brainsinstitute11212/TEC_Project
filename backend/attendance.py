import contextlib
import csv
import io
import os
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from flask import Blueprint, Response, g, jsonify, request

from auth import ALLOWED_ROLE, require_auth
from gps import verify_gps_payload

attendance_bp = Blueprint("attendance", __name__, url_prefix="/api/attendance")

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "attendance.db"
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def get_db_path() -> Path:
    configured = os.getenv("ATTENDANCE_DB_PATH", "").strip()
    if configured:
        return Path(configured)
    return DEFAULT_DB_PATH


def get_today_date() -> date:
    return date.today()


def is_weekend(target_date: date) -> bool:
    return target_date.weekday() >= 5


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _open_db() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            date TEXT NOT NULL,
            status TEXT NOT NULL CHECK (
                status IN ('PRESENT_REQUESTED', 'LEAVE_REQUESTED', 'PRESENT', 'LEAVE')
            ),
            created_at TEXT NOT NULL,
            UNIQUE(user_id, date)
        )
        """
    )
    conn.commit()
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "date": row["date"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def _parse_month_param():
    raw = request.args.get("month")
    if raw is None or raw.strip() == "":
        return None
    month = raw.strip()
    if not MONTH_PATTERN.match(month):
        raise ValueError("month must be in YYYY-MM format")
    return month


def _insert_record(user_id: str, record_date: str, status: str) -> dict:
    created_at = _now_iso()
    with contextlib.closing(_open_db()) as conn:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO attendance (user_id, date, status, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, record_date, status, created_at),
            )
            record_id = cursor.lastrowid
        row = conn.execute(
            "SELECT id, user_id, date, status, created_at FROM attendance WHERE id = ?",
            (record_id,),
        ).fetchone()
    return _row_to_dict(row)


def _fetch_user_records(user_id: str, month: str | None = None, ascending: bool = False) -> list[dict]:
    order = "ASC" if ascending else "DESC"
    with contextlib.closing(_open_db()) as conn:
        if month:
            rows = conn.execute(
                f"""
                SELECT id, user_id, date, status, created_at
                FROM attendance
                WHERE user_id = ? AND date LIKE ?
                ORDER BY date {order}, id {order}
                """,
                (user_id, f"{month}-%"),
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT id, user_id, date, status, created_at
                FROM attendance
                WHERE user_id = ?
                ORDER BY date {order}, id {order}
                """,
                (user_id,),
            ).fetchall()
    return [_row_to_dict(row) for row in rows]


@attendance_bp.post("/present")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def mark_present():
    today = get_today_date()
    if is_weekend(today):
        return jsonify({"error": "Weekend — attendance closed"}), 400

    try:
        gps_result = verify_gps_payload(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 500

    if not gps_result["inside"]:
        return (
            jsonify(
                {
                    "error": "Outside college radius",
                    "inside": False,
                    "distance_meters": gps_result["distance_meters"],
                    "radius_meters": gps_result["radius_meters"],
                }
            ),
            403,
        )

    user_id = str(g.auth_claims["sub"])
    try:
        record = _insert_record(user_id, today.isoformat(), "PRESENT_REQUESTED")
    except sqlite3.IntegrityError:
        return jsonify({"error": "Attendance already recorded for today"}), 409

    return jsonify({"record": record, "gps": gps_result}), 201


@attendance_bp.post("/leave")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def mark_leave():
    today = get_today_date()
    if is_weekend(today):
        return jsonify({"error": "Weekend — attendance closed"}), 400

    user_id = str(g.auth_claims["sub"])
    try:
        record = _insert_record(user_id, today.isoformat(), "LEAVE_REQUESTED")
    except sqlite3.IntegrityError:
        return jsonify({"error": "Attendance already recorded for today"}), 409

    return jsonify({"record": record}), 201


@attendance_bp.get("/today")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def get_today():
    today_iso = get_today_date().isoformat()
    user_id = str(g.auth_claims["sub"])
    with contextlib.closing(_open_db()) as conn:
        row = conn.execute(
            """
            SELECT id, user_id, date, status, created_at
            FROM attendance
            WHERE user_id = ? AND date = ?
            """,
            (user_id, today_iso),
        ).fetchone()
    return (
        jsonify({"date": today_iso, "record": _row_to_dict(row) if row else None}),
        200,
    )


@attendance_bp.get("/history")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def get_history():
    try:
        month = _parse_month_param()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user_id = str(g.auth_claims["sub"])
    records = _fetch_user_records(user_id, month=month, ascending=False)
    return jsonify({"month": month, "records": records}), 200


@attendance_bp.get("/percentage")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def get_percentage():
    try:
        month = _parse_month_param()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user_id = str(g.auth_claims["sub"])
    records = _fetch_user_records(user_id, month=month)

    counts = {
        "PRESENT": 0,
        "PRESENT_REQUESTED": 0,
        "LEAVE": 0,
        "LEAVE_REQUESTED": 0,
    }
    for record in records:
        if record["status"] in counts:
            counts[record["status"]] += 1

    total_records = len(records)
    present_total = counts["PRESENT"] + counts["PRESENT_REQUESTED"]
    leave_total = counts["LEAVE"] + counts["LEAVE_REQUESTED"]
    percentage = round((present_total / total_records) * 100.0, 2) if total_records > 0 else 0.0

    return (
        jsonify(
            {
                "month": month,
                "total_records": total_records,
                "present_count": counts["PRESENT"],
                "present_requested_count": counts["PRESENT_REQUESTED"],
                "leave_count": counts["LEAVE"],
                "leave_requested_count": counts["LEAVE_REQUESTED"],
                "present_total": present_total,
                "leave_total": leave_total,
                "percentage": percentage,
            }
        ),
        200,
    )


@attendance_bp.get("/export.csv")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def export_csv():
    try:
        month = _parse_month_param()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user_id = str(g.auth_claims["sub"])
    records = _fetch_user_records(user_id, month=month, ascending=True)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "user_id", "date", "status", "created_at"])
    for record in records:
        writer.writerow(
            [
                record["id"],
                record["user_id"],
                record["date"],
                record["status"],
                record["created_at"],
            ]
        )

    filename = f"attendance-{month}.csv" if month else "attendance.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

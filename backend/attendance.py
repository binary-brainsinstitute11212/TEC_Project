import csv
import io
import re
from datetime import date

import pymysql
from flask import Blueprint, Response, g, jsonify, request

import db
from auth import ALLOWED_ROLE, require_auth
from gps import verify_gps_payload

attendance_bp = Blueprint("attendance", __name__, url_prefix="/api/attendance")

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def get_today_date() -> date:
    return date.today()


def is_weekend(target_date: date) -> bool:
    return target_date.weekday() >= 5


def _normalize_date(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _format_display_status(attendance_type: str, status: str) -> str:
    t = attendance_type.upper()
    s = status.upper()
    if s == "PENDING":
        return "PENDING"
    if s == "APPROVED":
        return "PRESENT" if t == "PRESENT" else "LEAVE"
    return s


def _row_to_dict(row: dict) -> dict:
    date_str = _normalize_date(row["attendance_date"])
    rec_type = str(row["type"]).strip().upper()
    rec_status = str(row["status"]).strip().upper()
    return {
        "id": row["id"],
        "user_id": str(row["user_id"]),
        "date": date_str,
        "attendance_date": date_str,
        "type": rec_type,
        "status": rec_status,
        "display_status": _format_display_status(rec_type, rec_status),
    }


def _parse_month_param():
    raw = request.args.get("month")
    if raw is None or raw.strip() == "":
        return None
    month = raw.strip()
    if not MONTH_PATTERN.match(month):
        raise ValueError("month must be in YYYY-MM format")
    return month


def _escape_csv_cell(value) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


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
        row = db.insert_attendance(user_id, today.isoformat(), "Present", "Pending")
    except db.DuplicateRecordError:
        return jsonify({"error": "Attendance already recorded for today"}), 409
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    return jsonify({"record": _row_to_dict(row), "gps": gps_result}), 201


@attendance_bp.post("/leave")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def mark_leave():
    today = get_today_date()
    if is_weekend(today):
        return jsonify({"error": "Weekend — attendance closed"}), 400

    user_id = str(g.auth_claims["sub"])
    try:
        row = db.insert_attendance(user_id, today.isoformat(), "Leave", "Pending")
    except db.DuplicateRecordError:
        return jsonify({"error": "Attendance already recorded for today"}), 409
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    return jsonify({"record": _row_to_dict(row)}), 201


@attendance_bp.get("/today")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def get_today():
    today_iso = get_today_date().isoformat()
    user_id = str(g.auth_claims["sub"])
    try:
        row = db.get_attendance_by_user_and_date(user_id, today_iso)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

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
    try:
        rows = db.get_attendance_for_user(user_id, month=month, ascending=False)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    records = [_row_to_dict(row) for row in rows]
    return jsonify({"month": month, "records": records}), 200


@attendance_bp.get("/percentage")
@require_auth(allowed_roles=(ALLOWED_ROLE,))
def get_percentage():
    try:
        month = _parse_month_param()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user_id = str(g.auth_claims["sub"])
    try:
        rows = db.get_attendance_for_user(user_id, month=month)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    records = [_row_to_dict(row) for row in rows]
    present_count = 0
    present_requested_count = 0
    leave_count = 0
    leave_requested_count = 0
    rejected_count = 0

    for record in records:
        rec_type = record["type"]
        rec_status = record["status"]
        if rec_status == "REJECTED":
            rejected_count += 1
        elif rec_type == "PRESENT" and rec_status == "APPROVED":
            present_count += 1
        elif rec_type == "PRESENT" and rec_status == "PENDING":
            present_requested_count += 1
        elif rec_type == "LEAVE" and rec_status == "APPROVED":
            leave_count += 1
        elif rec_type == "LEAVE" and rec_status == "PENDING":
            leave_requested_count += 1

    total_records = len(records)
    present_total = present_count + present_requested_count
    leave_total = leave_count + leave_requested_count
    percentage = round((present_total / total_records) * 100.0, 2) if total_records > 0 else 0.0

    return (
        jsonify(
            {
                "month": month,
                "total_records": total_records,
                "present_count": present_count,
                "present_requested_count": present_requested_count,
                "leave_count": leave_count,
                "leave_requested_count": leave_requested_count,
                "rejected_count": rejected_count,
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
    try:
        rows = db.get_attendance_for_user(user_id, month=month, ascending=True)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "user_id", "attendance_date", "type", "status"])
    for row in rows:
        record = _row_to_dict(row)
        writer.writerow(
            [
                _escape_csv_cell(record["id"]),
                _escape_csv_cell(record["user_id"]),
                _escape_csv_cell(record["attendance_date"]),
                _escape_csv_cell(record["type"]),
                _escape_csv_cell(record["status"]),
            ]
        )

    filename = f"attendance-{month}.csv" if month else "attendance.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

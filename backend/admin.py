import calendar
import re
from datetime import date

import bcrypt
import pymysql
from flask import Blueprint, Response, g, jsonify, request

import db
from auth import require_auth, sanitize_user

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

ADMIN_ROLE = "ADMIN"
VALID_TYPES = {"PRESENT", "LEAVE"}
VALID_STATUSES = {"PENDING", "APPROVED", "REJECTED"}
VALID_USER_ROLES = {"USER": "User", "ADMIN": "Admin"}
VALID_USER_STATUSES = {"ACTIVE": "ACTIVE", "INACTIVE": "INACTIVE"}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_today_date() -> date:
    return date.today()


def _normalize_date(value) -> str:
    if not value:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _is_weekday(date_str: str) -> bool:
    try:
        dt = date.fromisoformat(_normalize_date(date_str))
    except ValueError:
        return False
    return dt.weekday() < 5


def _parse_positive_int_id(raw_id) -> int | None:
    if raw_id is None:
        return None
    text = str(raw_id).strip()
    if not re.fullmatch(r"\d+", text):
        return None
    num = int(text)
    return num if num > 0 else None


def _hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(
        plain_password.encode("utf-8"),
        bcrypt.gensalt(),
    ).decode("utf-8")


def _parse_month_year(
    month_param: str | None,
    year_param: str | None,
    reference_date: date | None = None,
) -> tuple[int, int] | str:
    ref = reference_date or get_today_date()
    month = None
    year = None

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


def _get_month_date_range(year: int, month: int) -> dict[str, str]:
    last_day = calendar.monthrange(year, month)[1]
    return {
        "start_date": f"{year:04d}-{month:02d}-01",
        "end_date": f"{year:04d}-{month:02d}-{last_day:02d}",
        "label": f"{year:04d}-{month:02d}",
    }


def _get_working_day_bounds(
    year: int,
    month: int,
    reference_date: date | None = None,
) -> dict:
    ref = reference_date or get_today_date()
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


def _calculate_attendance_stats(
    records: list[dict],
    year: int,
    month: int,
    reference_date: date | None = None,
) -> dict:
    bounds = _get_working_day_bounds(year, month, reference_date)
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
    present_dates = set()
    leave_dates = set()

    for row in records:
        date_str = _normalize_date(row.get("attendance_date"))
        if not date_str or date_str < start_date or date_str > end_date:
            continue
        if not _is_weekday(date_str):
            continue

        req_type = str(row.get("type") or "").strip().upper()
        status = str(row.get("status") or "").strip().upper()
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


def _format_user_display_status(req_type: str, status: str) -> str:
    t = str(req_type or "").strip().upper()
    s = str(status or "").strip().upper()
    if s == "PENDING":
        return "PENDING"
    if s == "REJECTED":
        return "REJECTED"
    if s == "APPROVED" and t == "LEAVE":
        return "LEAVE"
    if s == "APPROVED" and t == "PRESENT":
        return "PRESENT"
    return s


def _escape_csv_cell(value) -> str:
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        s = f"'{s}"
    if any(ch in s for ch in (",", '"', "\r", "\n")):
        s = '"' + s.replace('"', '""') + '"'
    return s


def _build_monthly_csv(rows: list[dict]) -> str:
    header = "User Name,Email,Attendance Date,Type,Status"
    lines = [
        ",".join(
            [
                _escape_csv_cell(row.get("user_name") or row.get("name")),
                _escape_csv_cell(row.get("email")),
                _escape_csv_cell(_normalize_date(row.get("attendance_date"))),
                _escape_csv_cell(str(row.get("type") or "").strip().upper()),
                _escape_csv_cell(str(row.get("status") or "").strip().upper()),
            ]
        )
        for row in rows
    ]
    return "\r\n".join([header, *lines]) + "\r\n"


# --- User Management (ADMIN only) ---


@admin_bp.get("/users")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def list_users_endpoint():
    search = request.args.get("search", "")
    role_filter = request.args.get("role", "").strip().upper()
    status_filter = request.args.get("status", "").strip().upper()

    if role_filter and role_filter not in VALID_USER_ROLES:
        return jsonify({"error": "Invalid role filter. Use USER or ADMIN."}), 400
    if status_filter and status_filter not in VALID_USER_STATUSES:
        return jsonify({"error": "Invalid status filter. Use ACTIVE or INACTIVE."}), 400

    try:
        rows = db.list_users(search=search, role=role_filter, status=status_filter)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    users = [sanitize_user(row) for row in rows]
    return jsonify({"count": len(users), "users": users}), 200


@admin_bp.post("/users")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def create_user_endpoint():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "JSON body with name, email, and password is required."}), 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    raw_role = data.get("role", "User")
    raw_status = data.get("status", "ACTIVE")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Name is required."}), 400
    if not isinstance(email, str) or not EMAIL_PATTERN.match(email.strip()):
        return jsonify({"error": "Valid email is required."}), 400
    if not isinstance(password, str) or not password:
        return jsonify({"error": "Password is required."}), 400
    if not isinstance(raw_role, str) or raw_role.strip().upper() not in VALID_USER_ROLES:
        return jsonify({"error": "Invalid role. Use USER or ADMIN."}), 400
    if not isinstance(raw_status, str) or raw_status.strip().upper() not in VALID_USER_STATUSES:
        return jsonify({"error": "Invalid status. Use ACTIVE or INACTIVE."}), 400

    db_role = VALID_USER_ROLES[raw_role.strip().upper()]
    db_status = VALID_USER_STATUSES[raw_status.strip().upper()]
    password_hash = _hash_password(password)

    try:
        row = db.create_user(
            name=name.strip(),
            email=email.strip().lower(),
            password_hash=password_hash,
            role=db_role,
            status=db_status,
        )
    except db.DuplicateRecordError:
        return jsonify({"error": "Email already exists."}), 409
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    return (
        jsonify({"message": "User created successfully.", "user": sanitize_user(row)}),
        201,
    )


@admin_bp.route("/users/<user_id>", methods=["PUT", "PATCH"])
@require_auth(allowed_roles=(ADMIN_ROLE,))
def update_user_endpoint(user_id):
    parsed_id = _parse_positive_int_id(user_id)
    if parsed_id is None:
        return jsonify({"error": "Invalid user ID."}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({"error": "At least one field to update is required."}), 400

    name = None
    email = None
    db_role = None
    password_hash = None

    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            return jsonify({"error": "Name cannot be empty."}), 400
        name = data["name"].strip()

    if "email" in data:
        if not isinstance(data["email"], str) or not EMAIL_PATTERN.match(data["email"].strip()):
            return jsonify({"error": "Valid email is required."}), 400
        email = data["email"].strip().lower()

    if "role" in data:
        if (
            not isinstance(data["role"], str)
            or data["role"].strip().upper() not in VALID_USER_ROLES
        ):
            return jsonify({"error": "Invalid role. Use USER or ADMIN."}), 400
        db_role = VALID_USER_ROLES[data["role"].strip().upper()]

    if "password" in data and data["password"] is not None:
        if not isinstance(data["password"], str) or not data["password"]:
            return jsonify({"error": "Password cannot be empty."}), 400
        password_hash = _hash_password(data["password"])

    if name is None and email is None and db_role is None and password_hash is None:
        return jsonify({"error": "No valid fields provided for update."}), 400

    try:
        updated = db.update_user(
            parsed_id,
            name=name,
            email=email,
            role=db_role,
            password_hash=password_hash,
        )
    except db.DuplicateRecordError:
        return jsonify({"error": "Email already exists."}), 409
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    if updated is None:
        return jsonify({"error": "User not found."}), 404

    return (
        jsonify({"message": "User updated successfully.", "user": sanitize_user(updated)}),
        200,
    )


@admin_bp.route("/users/<user_id>/status", methods=["PUT", "PATCH"])
@require_auth(allowed_roles=(ADMIN_ROLE,))
def update_user_status_endpoint(user_id):
    parsed_id = _parse_positive_int_id(user_id)
    if parsed_id is None:
        return jsonify({"error": "Invalid user ID."}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("status"), str):
        return jsonify({"error": "status must be ACTIVE or INACTIVE."}), 400

    status_key = data["status"].strip().upper()
    if status_key not in VALID_USER_STATUSES:
        return jsonify({"error": "status must be ACTIVE or INACTIVE."}), 400

    if str(parsed_id) == str(g.auth_claims["sub"]) and status_key == "INACTIVE":
        return jsonify({"error": "You cannot deactivate your own account."}), 403

    try:
        updated = db.update_user_status(parsed_id, VALID_USER_STATUSES[status_key])
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    if updated is None:
        return jsonify({"error": "User not found."}), 404

    return (
        jsonify(
            {"message": "User status updated successfully.", "user": sanitize_user(updated)}
        ),
        200,
    )


# --- Attendance Approval & Reports (matching sheik response shapes) ---


@admin_bp.get("/pending")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def get_pending():
    type_filter = (request.args.get("type") or "").strip().upper()
    if type_filter and type_filter not in VALID_TYPES:
        return jsonify({"error": "Invalid type filter. Use PRESENT or LEAVE."}), 400

    try:
        rows = db.get_pending_requests(type_filter)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    requests_list = [
        {
            "id": int(row["id"]),
            "userId": int(row["user_id"]),
            "userName": row["user_name"],
            "email": row["email"],
            "attendanceDate": _normalize_date(row["attendance_date"]),
            "type": str(row["type"] or "").strip().upper(),
            "status": str(row["status"] or "").strip().upper(),
        }
        for row in rows
    ]
    return jsonify({"count": len(requests_list), "requests": requests_list}), 200


def _update_attendance_status(attendance_id_raw, target_status_db: str):
    attendance_id = _parse_positive_int_id(attendance_id_raw)
    if attendance_id is None:
        return jsonify({"error": "Invalid attendance request ID."}), 400

    try:
        existing = db.get_attendance_by_id(attendance_id)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    if not existing:
        return jsonify({"error": "Attendance request not found."}), 404

    if str(existing["user_id"]) == str(g.auth_claims["sub"]):
        return (
            jsonify({"error": "You cannot approve or reject your own attendance request."}),
            403,
        )

    current_status = str(existing["status"] or "").strip().upper()
    if current_status != "PENDING":
        return (
            jsonify(
                {
                    "error": (
                        f"Request #{attendance_id} has already been processed "
                        f"(current status: {current_status})."
                    )
                }
            ),
            409,
        )

    try:
        affected = db.update_pending_status(attendance_id, target_status_db)
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    if affected != 1:
        return (
            jsonify(
                {
                    "error": (
                        f"Request #{attendance_id} could not be updated because "
                        "it is no longer PENDING."
                    )
                }
            ),
            409,
        )

    req_type = str(existing["type"] or "").strip().upper()
    target_upper = target_status_db.upper()
    noun = "Leave" if req_type == "LEAVE" else "Attendance"
    verb = "approved" if target_upper == "APPROVED" else "rejected"
    return (
        jsonify(
            {
                "message": f"{noun} request {verb} successfully.",
                "record": {
                    "id": int(existing["id"]),
                    "userId": int(existing["user_id"]),
                    "userName": existing["user_name"],
                    "email": existing["email"],
                    "attendanceDate": _normalize_date(existing["attendance_date"]),
                    "type": req_type,
                    "status": target_upper,
                    "userDisplayStatus": _format_user_display_status(req_type, target_upper),
                },
            }
        ),
        200,
    )


@admin_bp.put("/attendance/<attendance_id>/approve")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def approve_attendance(attendance_id):
    return _update_attendance_status(attendance_id, "Approved")


@admin_bp.put("/attendance/<attendance_id>/reject")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def reject_attendance(attendance_id):
    return _update_attendance_status(attendance_id, "Rejected")


@admin_bp.get("/attendance")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def get_all_attendance():
    today = get_today_date()
    parsed = _parse_month_year(request.args.get("month"), request.args.get("year"), today)
    if isinstance(parsed, str):
        return jsonify({"error": parsed}), 400
    month_num, year_num = parsed
    date_range = _get_month_date_range(year_num, month_num)

    type_filter = (request.args.get("type") or "").strip().upper()
    status_filter = (request.args.get("status") or "").strip().upper()
    if type_filter and type_filter not in VALID_TYPES:
        return jsonify({"error": "Invalid type filter. Use PRESENT or LEAVE."}), 400
    if status_filter and status_filter not in VALID_STATUSES:
        return (
            jsonify({"error": "Invalid status filter. Use PENDING, APPROVED, or REJECTED."}),
            400,
        )

    try:
        month_rows = db.get_attendance_in_range(
            date_range["start_date"],
            date_range["end_date"],
            order_for_report=False,
        )
        all_users = db.get_regular_users()
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    records_by_user = {}
    for row in month_rows:
        uid = int(row["user_id"])
        records_by_user.setdefault(uid, []).append(row)

    stats_by_user = {}
    working_days = _get_working_day_bounds(year_num, month_num, today)["working_days"]
    users_summary = []
    for u in all_users:
        uid = int(u["id"])
        stats = _calculate_attendance_stats(
            records_by_user.get(uid, []),
            year_num,
            month_num,
            today,
        )
        stats_by_user[uid] = stats
        users_summary.append(
            {
                "userId": uid,
                "userName": u["name"],
                "email": u["email"],
                **stats,
            }
        )

    for uid, rows in records_by_user.items():
        if uid not in stats_by_user:
            stats_by_user[uid] = _calculate_attendance_stats(rows, year_num, month_num, today)

    search_lower = (request.args.get("search") or "").strip().lower()
    name_lower = (request.args.get("name") or "").strip().lower()
    email_lower = (request.args.get("email") or "").strip().lower()

    filtered = []
    for row in month_rows:
        row_name = str(row.get("user_name") or "").lower()
        row_email = str(row.get("email") or "").lower()
        row_type = str(row.get("type") or "").strip().upper()
        row_status = str(row.get("status") or "").strip().upper()

        if search_lower and search_lower not in row_name and search_lower not in row_email:
            continue
        if name_lower and name_lower not in row_name:
            continue
        if email_lower and email_lower not in row_email:
            continue
        if type_filter and row_type != type_filter:
            continue
        if status_filter and row_status != status_filter:
            continue

        uid = int(row["user_id"])
        stats = stats_by_user.get(
            uid,
            {
                "workingDays": working_days,
                "approvedPresentDays": 0,
                "attendancePercentage": 0.0,
                "belowThreshold": False,
            },
        )
        filtered.append(
            {
                "id": int(row["id"]),
                "userId": uid,
                "userName": row["user_name"],
                "email": row["email"],
                "attendanceDate": _normalize_date(row["attendance_date"]),
                "type": row_type,
                "status": row_status,
                "userDisplayStatus": _format_user_display_status(row_type, row_status),
                "attendancePercentage": stats["attendancePercentage"],
                "approvedPresentDays": stats["approvedPresentDays"],
                "workingDays": stats["workingDays"],
                "belowThreshold": stats["belowThreshold"],
            }
        )

    return (
        jsonify(
            {
                "period": date_range["label"],
                "month": month_num,
                "year": year_num,
                "workingDays": working_days,
                "count": len(filtered),
                "records": filtered,
                "usersSummary": users_summary,
            }
        ),
        200,
    )


@admin_bp.get("/attendance/download")
@require_auth(allowed_roles=(ADMIN_ROLE,))
def download_monthly_report():
    today = get_today_date()
    parsed = _parse_month_year(request.args.get("month"), request.args.get("year"), today)
    if isinstance(parsed, str):
        return jsonify({"error": parsed}), 400
    month_num, year_num = parsed
    date_range = _get_month_date_range(year_num, month_num)

    try:
        rows = db.get_attendance_in_range(
            date_range["start_date"],
            date_range["end_date"],
            order_for_report=True,
        )
    except (RuntimeError, pymysql.err.MySQLError):
        return jsonify({"error": "Database service unavailable"}), 500

    csv_content = _build_monthly_csv(rows)
    filename = f"smartattend-report-{date_range['label']}.csv"
    return Response(
        csv_content,
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )

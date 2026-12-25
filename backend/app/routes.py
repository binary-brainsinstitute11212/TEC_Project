"""FastAPI routes for SmartAttend's three assigned modules:
1. Attendance & Leave Management  -> GET /api/admin/attendance
2. Admin Approval Management      -> GET /api/admin/pending
                                     PUT /api/admin/attendance/{id}/approve
                                     PUT /api/admin/attendance/{id}/reject
3. Reports & CSV Download         -> GET /api/admin/attendance/download
"""

from __future__ import annotations

from datetime import date
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from .attendance_stats import (
    build_monthly_csv,
    calculate_attendance_stats,
    format_user_display_status,
    get_month_date_range,
    normalize_date_string,
    parse_month_year,
    parse_positive_int_id,
)
from .auth import make_admin_dependency

VALID_TYPES = {"PRESENT", "LEAVE"}
VALID_STATUSES = {"PENDING", "APPROVED", "REJECTED"}


def create_admin_router(
    db: Any,
    skip_auth: bool = False,
    get_today: Callable[[], date] = date.today,
) -> APIRouter:
    require_admin = make_admin_dependency(skip_auth=skip_auth)
    router = APIRouter(prefix="/api/admin", tags=["Attendance, Approval & Reports"])

    @router.get("/pending")
    def get_pending(
        type: str | None = Query(default=None),
        _admin: dict[str, Any] = Depends(require_admin),
    ):
        type_filter = (type or "").strip().upper()
        if type_filter and type_filter not in VALID_TYPES:
            raise HTTPException(
                status_code=400, detail="Invalid type filter. Use PRESENT or LEAVE."
            )

        rows = db.get_pending_requests(type_filter)
        requests = [
            {
                "id": int(row["id"]),
                "userId": int(row["user_id"]),
                "userName": row["user_name"],
                "email": row["email"],
                "attendanceDate": normalize_date_string(row["attendance_date"]),
                "type": str(row["type"] or "").upper(),
                "status": str(row["status"] or "").upper(),
            }
            for row in rows
        ]
        return {"count": len(requests), "requests": requests}

    def _update_status(attendance_id_raw: str, target_status: str, admin: dict[str, Any]):
        attendance_id = parse_positive_int_id(attendance_id_raw)
        if attendance_id is None:
            raise HTTPException(status_code=400, detail="Invalid attendance request ID.")

        existing = db.get_attendance_by_id(attendance_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Attendance request not found.")

        if int(existing["user_id"]) == int(admin["id"]):
            raise HTTPException(
                status_code=403,
                detail="You cannot approve or reject your own attendance request.",
            )

        current_status = str(existing["status"] or "").upper()
        if current_status != "PENDING":
            raise HTTPException(
                status_code=409,
                detail=f"Request #{attendance_id} has already been processed (current status: {current_status}).",
            )

        affected = db.update_pending_status(attendance_id, target_status)
        if affected != 1:
            raise HTTPException(
                status_code=409,
                detail=f"Request #{attendance_id} could not be updated because it is no longer PENDING.",
            )

        req_type = str(existing["type"] or "").upper()
        noun = "Leave" if req_type == "LEAVE" else "Attendance"
        verb = "approved" if target_status == "APPROVED" else "rejected"
        return {
            "message": f"{noun} request {verb} successfully.",
            "record": {
                "id": int(existing["id"]),
                "userId": int(existing["user_id"]),
                "userName": existing["user_name"],
                "email": existing["email"],
                "attendanceDate": normalize_date_string(existing["attendance_date"]),
                "type": req_type,
                "status": target_status,
                "userDisplayStatus": format_user_display_status(req_type, target_status),
            },
        }

    @router.put("/attendance/{attendance_id}/approve")
    def approve_attendance(
        attendance_id: str,
        admin: dict[str, Any] = Depends(require_admin),
    ):
        return _update_status(attendance_id, "APPROVED", admin)

    @router.put("/attendance/{attendance_id}/reject")
    def reject_attendance(
        attendance_id: str,
        admin: dict[str, Any] = Depends(require_admin),
    ):
        return _update_status(attendance_id, "REJECTED", admin)

    @router.get("/attendance")
    def get_all_attendance(
        month: str | None = Query(default=None),
        year: str | None = Query(default=None),
        type: str | None = Query(default=None),
        status: str | None = Query(default=None),
        search: str | None = Query(default=None),
        name: str | None = Query(default=None),
        email: str | None = Query(default=None),
        _admin: dict[str, Any] = Depends(require_admin),
    ):
        today = get_today()
        parsed = parse_month_year(month, year, today)
        if isinstance(parsed, str):
            raise HTTPException(status_code=400, detail=parsed)
        month_num, year_num = parsed
        date_range = get_month_date_range(year_num, month_num)

        type_filter = (type or "").strip().upper()
        status_filter = (status or "").strip().upper()
        if type_filter and type_filter not in VALID_TYPES:
            raise HTTPException(
                status_code=400, detail="Invalid type filter. Use PRESENT or LEAVE."
            )
        if status_filter and status_filter not in VALID_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Invalid status filter. Use PENDING, APPROVED, or REJECTED.",
            )

        month_rows = db.get_attendance_in_range(
            date_range["start_date"], date_range["end_date"], order_for_report=False
        )
        all_users = db.get_regular_users()

        records_by_user: dict[int, list[dict[str, Any]]] = {}
        for row in month_rows:
            uid = int(row["user_id"])
            records_by_user.setdefault(uid, []).append(row)

        stats_by_user: dict[int, dict[str, Any]] = {}
        working_days = 0
        users_summary = []
        for u in all_users:
            uid = int(u["id"])
            stats = calculate_attendance_stats(
                records_by_user.get(uid, []), year_num, month_num, today
            )
            working_days = stats["workingDays"]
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
                stats_by_user[uid] = calculate_attendance_stats(rows, year_num, month_num, today)

        search_lower = (search or "").strip().lower()
        name_lower = (name or "").strip().lower()
        email_lower = (email or "").strip().lower()

        filtered = []
        for row in month_rows:
            row_name = str(row.get("user_name") or "").lower()
            row_email = str(row.get("email") or "").lower()
            row_type = str(row.get("type") or "").upper()
            row_status = str(row.get("status") or "").upper()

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
                    "attendanceDate": normalize_date_string(row["attendance_date"]),
                    "type": row_type,
                    "status": row_status,
                    "userDisplayStatus": format_user_display_status(row_type, row_status),
                    "attendancePercentage": stats["attendancePercentage"],
                    "approvedPresentDays": stats["approvedPresentDays"],
                    "workingDays": stats["workingDays"],
                    "belowThreshold": stats["belowThreshold"],
                }
            )

        return {
            "period": date_range["label"],
            "month": month_num,
            "year": year_num,
            "workingDays": working_days,
            "count": len(filtered),
            "records": filtered,
            "usersSummary": users_summary,
        }

    @router.get("/attendance/download")
    def download_monthly_report(
        month: str | None = Query(default=None),
        year: str | None = Query(default=None),
        _admin: dict[str, Any] = Depends(require_admin),
    ):
        today = get_today()
        parsed = parse_month_year(month, year, today)
        if isinstance(parsed, str):
            raise HTTPException(status_code=400, detail=parsed)
        month_num, year_num = parsed
        date_range = get_month_date_range(year_num, month_num)

        rows = db.get_attendance_in_range(
            date_range["start_date"], date_range["end_date"], order_for_report=True
        )
        csv_content = build_monthly_csv(rows)
        filename = f"smartattend-report-{date_range['label']}.csv"

        return Response(
            content=csv_content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    return router

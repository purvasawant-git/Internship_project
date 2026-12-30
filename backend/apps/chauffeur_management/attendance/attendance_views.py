import calendar
import csv
from datetime import date, datetime
from decimal import Decimal
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm, is_branch_allowed, is_category_allowed
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.chauffeur_management.attendance.rulebook import evaluate_driver_day_attendance, ist_today
from apps.chauffeur_management.attendance.tasks import run_auto_marking_for_date_task
from apps.audit.models import AuditLog
from apps.core.outbox import emit_outbox_event
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_month_param
from apps.drivers.models import Driver
from apps.chauffeur_management.leave.models import DriverLeave
from apps.shifts.models import ShiftPunch, ShiftStatus


def _serialize_master(m: AttendanceMaster) -> dict:
    return {
        "id": m.id,
        "driver_id": m.driver_id,
        "date": m.date.isoformat(),
        "status": m.status,
        "covered_by_leave": m.covered_by_leave,
        "worked_on_offday": m.worked_on_offday,
        "duty_hours_worked": float(m.duty_hours_worked),
        "overtime_hours": float(m.overtime_hours),
        "allowance_amount": float(m.allowance_amount or 0),
        "allowance_details": m.allowance_details or [],
        "is_flagged": m.is_flagged,
        "flag_mask": m.flag_mask,
        "flag_resolution": m.flag_resolution,
        "resolution_reason": m.resolution_reason,
        "resolved_by_id": m.resolved_by_id,
        "resolved_at": m.resolved_at.isoformat() if m.resolved_at else None,
        "auto_marked": m.auto_marked,
        "locked_by_override": m.locked_by_override,
        "note": m.note,
    }


class AdminAttendanceOverviewView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        today_ist = ist_today()
        year, month, start_date, end_date = parse_month_param(request.query_params.get("month"), today_ist)
        days_in_month = calendar.monthrange(year, month)[1]
        branch_id = request.query_params.get("branch_id")
        search = (request.query_params.get("search") or "").strip()
        status_filter = (request.query_params.get("status") or "").strip().lower()

        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            limit = min(200, max(1, int(request.query_params.get("limit", 25))))
        except (TypeError, ValueError):
            limit = 25

        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category").filter(is_active=True),
            request.user,
            category_field="ride_category_id",
            requested_branch_id=branch_id,
        )
        if search:
            drv_qs = drv_qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))
        if status_filter and status_filter != "all":
            if status_filter == "active":
                drv_qs = drv_qs.filter(
                    shifts__business_date__range=(start_date, end_date),
                    shifts__status=ShiftStatus.OPEN,
                ).distinct()
            elif status_filter == "completed":
                drv_qs = drv_qs.filter(
                    shifts__business_date__range=(start_date, end_date),
                    shifts__status__in=[ShiftStatus.CLOSED, ShiftStatus.AUTO_CLOSED],
                ).distinct()
            elif status_filter == "flagged":
                drv_qs = drv_qs.filter(
                    (
                        Q(
                            attendance_records__date__range=(start_date, end_date),
                            attendance_records__status="review",
                        )
                        | Q(
                            attendance_records__date__range=(start_date, end_date),
                            attendance_records__is_flagged=True,
                        )
                        | Q(
                            attendance_records__date__range=(start_date, end_date),
                            attendance_records__flag_mask__gt=0,
                        )
                        | Q(
                            shifts__business_date__range=(start_date, end_date),
                            shifts__in_flagged=True,
                        )
                        | Q(
                            shifts__business_date__range=(start_date, end_date),
                            shifts__out_flagged=True,
                        )
                        | Q(
                            shifts__business_date__range=(start_date, end_date),
                            shifts__in_is_mocked=True,
                        )
                        | Q(
                            shifts__business_date__range=(start_date, end_date),
                            shifts__out_is_mocked=True,
                        )
                    )
                ).distinct()
            else:
                drv_qs = drv_qs.filter(
                    attendance_records__date__range=(start_date, end_date),
                    attendance_records__status=status_filter,
                ).distinct()

        total = drv_qs.count()
        total_pages = max(1, (total + limit - 1) // limit)
        offset = (page - 1) * limit
        drivers = list(drv_qs.order_by("name")[offset : offset + limit])
        driver_ids = [d.id for d in drivers]

        records = AttendanceMaster.objects.filter(driver_id__in=driver_ids, date__range=(start_date, end_date))
        by_driver_att: dict[tuple[int, date], AttendanceMaster] = {
            (r.driver_id, r.date): r for r in records
        }

        punches = (
            ShiftPunch.objects.filter(driver_id__in=driver_ids, business_date__range=(start_date, end_date))
            .exclude(status=ShiftStatus.CANCELLED)
            .order_by("business_date", "shift_no")
        )
        by_driver_shift: dict[tuple[int, date], list[ShiftPunch]] = {}
        latest_shift_by_driver: dict[int, ShiftPunch] = {}
        for s in punches:
            by_driver_shift.setdefault((s.driver_id, s.business_date), []).append(s)
            latest_shift_by_driver[s.driver_id] = s

        def _fmt_shift(s: ShiftPunch | None, shift_count: int = 1) -> dict | None:
            if not s:
                return None
            total_hrs = "0.00"
            if s.punch_in_at and s.punch_out_at:
                total_hrs = f"{max(0.0, (s.punch_out_at - s.punch_in_at).total_seconds() / 3600.0):.2f}"
            return {
                "id": s.id,
                "date": s.business_date.isoformat(),
                "shift_no": s.shift_no,
                "category": s.category or "",
                "status": s.status,
                "punch_in_at": s.punch_in_at.isoformat() if s.punch_in_at else "",
                "punch_out_at": s.punch_out_at.isoformat() if s.punch_out_at else "",
                "total_hours": total_hrs,
                "extra_hours": "0.00",
                "in_coords": f"{s.in_lat},{s.in_lng}" if s.in_lat is not None and s.in_lng is not None else "",
                "out_coords": f"{s.out_lat},{s.out_lng}" if s.out_lat is not None and s.out_lng is not None else "",
                "is_flagged": bool(s.in_flagged or s.out_flagged or s.in_is_mocked or s.out_is_mocked),
                "shift_count": shift_count,
            }

        holidays = list(HolidayList.objects.filter(date__range=(start_date, end_date)).values("date", "name", "branch_id", "ride_category_id", "is_national"))
        items = []
        for d in drivers:
            days_map: dict[str, dict] = {}
            days_worked = 0
            absent_count = 0
            holiday_count = 0
            review_count = 0

            for day_num in range(1, days_in_month + 1):
                cur_d = date(year, month, day_num)
                d_iso = cur_d.isoformat()
                is_future = cur_d > today_ist
                att = by_driver_att.get((d.id, cur_d))
                day_shifts = by_driver_shift.get((d.id, cur_d), [])
                primary_shift = day_shifts[0] if day_shifts else None

                day_status = None
                note = None
                if att:
                    day_status = "present" if att.status == "overtime" else att.status
                    note = att.note
                elif primary_shift and not is_future:
                    if primary_shift.status == ShiftStatus.OPEN or primary_shift.in_is_mocked or primary_shift.in_flagged or primary_shift.out_flagged:
                        day_status = "review"
                    else:
                        day_status = "present"
                else:
                    is_hol = any(
                        h["date"] == cur_d and (
                            h["is_national"]
                            or (h["branch_id"] is None and h["ride_category_id"] is None)
                            or (h["branch_id"] == d.branch_id and h["ride_category_id"] in (None, d.ride_category_id))
                            or (h["branch_id"] is None and h["ride_category_id"] == d.ride_category_id)
                        )
                        for h in holidays
                    )
                    if is_hol:
                        day_status = "holiday"
                    elif cur_d < today_ist:
                        day_status = "holiday" if cur_d.weekday() == 6 else "absent"

                if day_status == "present":
                    days_worked += 1
                elif day_status == "absent":
                    absent_count += 1
                elif day_status == "holiday":
                    holiday_count += 1
                elif day_status == "review":
                    review_count += 1

                days_map[d_iso] = {
                    "day": day_num,
                    "date": d_iso,
                    "status": day_status,
                    "note": note,
                    "reason_codes": None,
                    "shift": _fmt_shift(primary_shift, len(day_shifts)) if primary_shift else None,
                    "is_future": is_future,
                }

            items.append({
                "id": d.id,
                "name": d.name,
                "mobile": d.mobile,
                "branch_name": d.branch.name if d.branch_id else "",
                "is_active": d.is_active,
                "status": "Active" if d.is_active else "Inactive",
                "category": d.ride_category.name if d.ride_category_id else "",
                "duty_hours": float(d.ride_category.duty_hours) if (d.ride_category_id and d.ride_category.duty_hours is not None) else 9.0,
                "latest_shift": _fmt_shift(latest_shift_by_driver.get(d.id)),
                "days": days_map,
                "summary": {
                    "days_worked": days_worked,
                    "absent_count": absent_count,
                    "holiday_count": holiday_count,
                    "review_count": review_count,
                },
            })

        return Response({
            "items": items,
            "total": total,
            "page": page,
            "limit": limit,
            "total_pages": total_pages,
            "month": f"{year}-{month:02d}",
            "num_days": days_in_month,
            "total_drivers": total,
            "holidays": [{"date": h["date"].isoformat(), "name": h["name"], "branch_id": h["branch_id"], "is_national": h["is_national"]} for h in holidays],
        })


class AdminAttendanceInspectView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.query_params.get("driver_id")
        target_date = parse_iso_date(request.query_params.get("date"), "date")
        if not driver_id or not target_date:
            return Response({"detail": "driver_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.select_related("branch", "ride_category").filter(id=int(driver_id)).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        master = AttendanceMaster.objects.filter(driver=driver, date=target_date).first()
        shifts = ShiftPunch.objects.filter(driver=driver, business_date=target_date).exclude(status=ShiftStatus.CANCELLED)
        return Response({
            "driver": {"id": driver.id, "name": driver.name, "mobile": driver.mobile},
            "date": target_date.isoformat(),
            "master": _serialize_master(master) if master else None,
            "shifts": [
                {
                    "id": s.id,
                    "punch_in_at": s.punch_in_at.isoformat(),
                    "punch_out_at": s.punch_out_at.isoformat() if s.punch_out_at else None,
                    "status": s.status,
                    "in_flagged": s.in_flagged,
                    "out_flagged": s.out_flagged,
                }
                for s in shifts
            ],
        })


def _apply_manual_status_zeroing(master: AttendanceMaster, driver_id: int, target_date: date) -> None:
    """Zero out hours, worked_on_offday, and day allowance on manual absent or unworked holiday."""
    if master.status == "absent":
        should_zero = True
    elif master.status == "holiday":
        has_worked_shift = ShiftPunch.objects.filter(
            driver_id=driver_id,
            business_date=target_date,
        ).exclude(status=ShiftStatus.CANCELLED).exists()
        should_zero = not has_worked_shift
    else:
        should_zero = False

    if should_zero:
        master.overtime_hours = Decimal("0.00")
        master.duty_hours_worked = Decimal("0.00")
        master.worked_on_offday = False
        master.allowance_amount = Decimal("0.00")
        master.allowance_details = None


def _snapshot_master_values(master: AttendanceMaster) -> dict:
    return {
        "status": master.status,
        "overtime_hours": float(master.overtime_hours or 0),
        "duty_hours_worked": float(master.duty_hours_worked or 0),
        "worked_on_offday": bool(master.worked_on_offday),
        "allowance_amount": float(master.allowance_amount or 0),
    }


class AdminAttendanceDayUpdateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.data.get("driver_id")
        target_date = parse_iso_date(request.data.get("date"), "date")
        if not driver_id or not target_date:
            return Response({"detail": "driver_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.filter(id=int(driver_id)).first()
        if (
            not driver
            or not is_branch_allowed(request.user, driver.branch_id)
            or not is_category_allowed(request.user, driver.ride_category_id)
        ):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            master, _ = AttendanceMaster.objects.get_or_create(
                driver=driver,
                date=target_date,
                defaults={"branch_id": driver.branch_id, "status": "present"},
            )
            old_vals = _snapshot_master_values(master)
            if "status" in request.data:
                master.status = request.data["status"]
            if "allowance_amount" in request.data:
                master.allowance_amount = request.data["allowance_amount"]
            if "note" in request.data:
                master.note = request.data["note"]
            if request.data.get("waive_flags"):
                master.is_flagged = False
                master.flag_mask = 0
                master.flag_resolution = "approved"
                master.resolved_by = request.user
                master.resolved_at = timezone.now()
            _apply_manual_status_zeroing(master, driver.id, target_date)
            master.locked_by_override = True
            master.updated_by = request.user
            master.save()

            emit_outbox_event(
                "ATTENDANCE",
                master.id,
                "FLAG_RESOLVED",
                {
                    "driver_id": driver.id,
                    "business_date": target_date.isoformat(),
                    "admin_id": request.user.id,
                    "reason": request.data.get("reason") or request.data.get("note") or "Admin override",
                    "old_values": old_vals,
                    "new_values": _snapshot_master_values(master),
                },
            )
            AuditLog.objects.create(
                admin=request.user,
                action="attendance_override",
                target_type="attendance",
                target_id=master.id,
                details={
                    "driver_id": driver.id,
                    "date": target_date.isoformat(),
                    "old_values": old_vals,
                    **_snapshot_master_values(master),
                },
            )
        from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month
        recalculate_unlocked_payroll_for_driver_month(driver.id, target_date)
        return Response(_serialize_master(master))


class AdminAttendanceFlagResolveView(APIView):
    """POST /v1/admin/attendance/resolve-flag — approve or reject flagged days only."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not (has_perm(request.user, "approve_flagged_attendance") or has_perm(request.user, "edit_attendance")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        driver_id = request.data.get("driver_id")
        target_date = parse_iso_date(request.data.get("date"), "date")
        if not driver_id or not target_date:
            return Response({"detail": "driver_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.filter(id=int(driver_id)).first()
        if (
            not driver
            or not is_branch_allowed(request.user, driver.branch_id)
            or not is_category_allowed(request.user, driver.ride_category_id)
        ):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        action = str(request.data.get("action") or "").strip().lower()
        if action not in ("approve", "reject"):
            return Response({"detail": "action must be 'approve' or 'reject'."}, status=status.HTTP_400_BAD_REQUEST)

        reason = str(request.data.get("reason") or "").strip()
        if not reason:
            return Response({"detail": "A non-empty reason is required."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            master, _ = AttendanceMaster.objects.get_or_create(
                driver=driver,
                date=target_date,
                defaults={"branch_id": driver.branch_id, "status": "present"},
            )
            old_vals = _snapshot_master_values(master)
            old_status = master.status
            old_resolution = master.flag_resolution
            now_ts = timezone.now()

            if action == "approve":
                master.status = "overtime" if master.overtime_hours > 0 else "present"
                master.flag_resolution = "approved"
            else:
                master.status = "absent"
                master.flag_resolution = "rejected"
                _apply_manual_status_zeroing(master, driver.id, target_date)

            master.is_flagged = False
            master.flag_mask = 0
            master.resolution_reason = reason[:255]
            master.resolved_by = request.user
            master.resolved_at = now_ts
            if not master.note:
                master.note = reason[:255]
            master.locked_by_override = True
            master.updated_by = request.user
            master.save()

            post_lock_arrear_needed = False
            if action == "approve":
                from apps.payroll_processing.models import PayrollRun, PayrollRunStatus
                ym = target_date.year * 100 + target_date.month
                post_lock_arrear_needed = PayrollRun.objects.filter(
                    pay_month=ym,
                    status__in=[PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED, PayrollRunStatus.PAID],
                    lines__driver_id=driver.id,
                ).exists()

            audit_action = "flag_approved" if action == "approve" else "flag_rejected"
            emit_outbox_event(
                "ATTENDANCE",
                master.id,
                "FLAG_REJECTED" if action == "reject" else "FLAG_RESOLVED",
                {
                    "driver_id": driver.id,
                    "business_date": target_date.isoformat(),
                    "admin_id": request.user.id,
                    "action": action,
                    "reason": reason,
                    "old_values": {**old_vals, "flag_resolution": old_resolution},
                    "new_values": {**_snapshot_master_values(master), "flag_resolution": master.flag_resolution},
                    "post_lock_arrear_needed": post_lock_arrear_needed,
                },
            )
            AuditLog.objects.create(
                admin=request.user,
                action=audit_action,
                target_type="attendance",
                target_id=master.id,
                details={
                    "driver_id": driver.id,
                    "date": target_date.isoformat(),
                    "old_status": old_status,
                    "old_values": old_vals,
                    "status": master.status,
                    "flag_resolution": master.flag_resolution,
                    "reason": reason,
                    "overtime_hours": float(master.overtime_hours or 0),
                    "duty_hours_worked": float(master.duty_hours_worked or 0),
                    "post_lock_arrear_needed": post_lock_arrear_needed,
                },
            )
        from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month
        recalculate_unlocked_payroll_for_driver_month(driver.id, target_date)
        data = _serialize_master(master)
        data["post_lock_arrear_needed"] = post_lock_arrear_needed
        return Response(data)


class AdminAttendanceBulkUpdateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        updates = request.data.get("updates") or request.data.get("items") or []
        if not isinstance(updates, list) or not updates:
            return Response({"detail": "updates list is required."}, status=status.HTTP_400_BAD_REQUEST)

        from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month
        saved = 0
        touched_months: set[tuple[int, int, int]] = set()
        with transaction.atomic():
            for item in updates:
                drv = Driver.objects.filter(id=int(item["driver_id"])).first()
                t_date = parse_iso_date(item.get("date"), "date")
                if (
                    not drv
                    or not t_date
                    or not is_branch_allowed(request.user, drv.branch_id)
                    or not is_category_allowed(request.user, drv.ride_category_id)
                ):
                    continue
                master, _ = AttendanceMaster.objects.get_or_create(
                    driver=drv,
                    date=t_date,
                    defaults={"branch_id": drv.branch_id, "status": item.get("status", "present")},
                )
                old_vals = _snapshot_master_values(master)
                new_status = item.get("status", master.status)
                if "status" in item:
                    master.status = new_status
                if "note" in item:
                    master.note = item["note"]
                if old_vals["status"] == "review" and new_status != "review":
                    master.is_flagged = False
                    master.flag_resolution = "rejected" if new_status == "absent" else "approved"
                    master.resolved_by = request.user
                    master.resolved_at = timezone.now()
                    master.resolution_reason = item.get("note") or f"Status changed from review to {new_status}"
                _apply_manual_status_zeroing(master, drv.id, t_date)
                master.locked_by_override = True
                master.updated_by = request.user
                master.save()
                touched_months.add((drv.id, t_date.year, t_date.month))
                AuditLog.objects.create(
                    admin=request.user,
                    action="attendance_override",
                    target_type="attendance",
                    target_id=master.id,
                    details={
                        "driver_id": drv.id,
                        "date": t_date.isoformat(),
                        "old_values": old_vals,
                        **_snapshot_master_values(master),
                    },
                )
                saved += 1
        from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month
        for item in updates:
            t_date = parse_iso_date(item.get("date"), "date")
            if t_date and item.get("driver_id"):
                recalculate_unlocked_payroll_for_driver_month(int(item["driver_id"]), t_date)
        return Response({"updated": saved})


class AdminAttendanceExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        _, _, start_date, end_date = parse_month_param(request.query_params.get("month"), ist_today())
        qs = apply_branch_and_category_scope(
            AttendanceMaster.objects.select_related("driver", "driver__branch").filter(date__range=(start_date, end_date)),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        ).order_by("driver__name", "date")

        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="attendance_matrix.csv"'
        writer = csv.writer(resp)
        writer.writerow(["Driver ID", "Name", "Branch", "Date", "Status", "Duty Hours", "OT Hours", "Allowance", "Flagged"])
        for m in qs:
            writer.writerow([
                m.driver_id, m.driver.name, m.driver.branch.name if m.driver.branch_id else "",
                m.date.isoformat(), m.status, m.duty_hours_worked, m.overtime_hours, m.allowance_amount or 0, m.is_flagged,
            ])
        return resp


class AdminAutoMarkView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target_date = parse_iso_date(request.data.get("date"), "date") or ist_today()
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        res = run_auto_marking_for_date_task(target_date.isoformat(), int(branch_id) if branch_id else None, bool(request.data.get("force", False)))
        return Response(res)

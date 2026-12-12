import calendar
import csv
from datetime import date, datetime
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.models import AdminRole
from apps.accounts.rbac import RBACPermission, can, get_allowed_branches, get_allowed_categories, is_branch_allowed
from apps.attendance.models import (
    AttendanceConfig,
    AttendanceFlagResolution,
    AttendanceMaster,
    DriverLeave,
    HolidayList,
)
from apps.attendance.rulebook import (
    compute_day_allowances,
    inspect_driver_day_constraints,
    invalidate_attendance_config_cache,
    ist_today,
)
from apps.attendance.tasks import reevaluate_on_config_change_task, run_auto_marking_for_date_task
from apps.audit.models import AuditLog
from apps.drivers.models import Driver


def _parse_month(month_str: str | None) -> tuple[int, int] | None:
    if not month_str:
        t = ist_today()
        return t.year, t.month
    try:
        parts = str(month_str).strip().split("-")
        return int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return None


class AdminAttendanceOverviewView(APIView):
    """GET /v1/admin/attendance — strictly READ-ONLY (no DB writes inside GET)."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        parsed = _parse_month(request.query_params.get("month"))
        if not parsed:
            return Response({"detail": "Invalid month format. Expected YYYY-MM."}, status=status.HTTP_400_BAD_REQUEST)
        year, month = parsed
        days_in_month = calendar.monthrange(year, month)[1]
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)

        drv_qs = Driver.objects.select_related("branch", "category").filter(is_active=True).order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            drv_qs = drv_qs.filter(branch_id__in=allowed_branches)
        allowed_cats = get_allowed_categories(request.user)
        if allowed_cats is not None:
            drv_qs = drv_qs.filter(category_id__in=allowed_cats)

        branch_id = request.query_params.get("branch_id")
        if branch_id:
            if not is_branch_allowed(request.user, int(branch_id)):
                return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            drv_qs = drv_qs.filter(branch_id=int(branch_id))

        search = (request.query_params.get("search") or "").strip()
        if search:
            drv_qs = drv_qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))

        page = max(1, int(request.query_params.get("page", 1)))
        limit = min(200, max(1, int(request.query_params.get("limit", 25))))
        total = drv_qs.count()
        drivers = list(drv_qs[(page - 1) * limit : page * limit])
        driver_ids = [d.id for d in drivers]

        records = AttendanceMaster.objects.filter(driver_id__in=driver_ids, date__range=(start_date, end_date))
        by_driver_date = {(r.driver_id, r.date.isoformat()): r for r in records}
        today_ist = ist_today()

        items = []
        for d in drivers:
            days_map = {}
            days_worked = 0
            absent_count = 0
            holiday_count = 0
            review_count = 0
            for day_num in range(1, days_in_month + 1):
                cur_date = date(year, month, day_num)
                ds = cur_date.isoformat()
                rec = by_driver_date.get((d.id, ds))
                rec_status = rec.status if rec and rec.status != "unmarked" else None
                if rec_status == "present":
                    days_worked += 1
                elif rec_status == "absent":
                    absent_count += 1
                elif rec_status == "holiday":
                    holiday_count += 1
                elif rec_status == "review":
                    review_count += 1
                days_map[ds] = {
                    "day": day_num,
                    "date": ds,
                    "status": rec_status,
                    "covered_by_leave": bool(rec.covered_by_leave) if rec else False,
                    "note": rec.note if rec else None,
                    "reason_codes": (rec.reason_codes or []) if rec else [],
                    "shift": None,
                    "is_future": cur_date > today_ist,
                }
            duty_hrs = float(d.category.duty_hours) if d.category_id and d.category.duty_hours is not None else 0.0
            items.append({
                "id": d.id,
                "driver_id": d.id,
                "name": d.name,
                "mobile": d.mobile,
                "branch_name": d.branch.name if d.branch_id else "",
                "is_active": d.is_active,
                "status": "Active" if d.is_active else "Inactive",
                "category": d.category.name if d.category_id else (d.ride_category or ""),
                "category_name": d.category.name if d.category_id else (d.ride_category or ""),
                "duty_hours": duty_hrs,
                "latest_shift": None,
                "days": days_map,
                "summary": {
                    "days_worked": days_worked,
                    "absent_count": absent_count,
                    "holiday_count": holiday_count,
                    "review_count": review_count,
                },
            })

        total_pages = max(1, (total + limit - 1) // limit)
        return Response({
            "month": f"{year:04d}-{month:02d}",
            "num_days": days_in_month,
            "total": total,
            "total_drivers": total,
            "total_pages": total_pages,
            "page": page,
            "limit": limit,
            "items": items,
        })


class AdminAttendanceInspectView(APIView):
    """GET /v1/admin/attendance/inspect — strictly READ-ONLY dry-run."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.query_params.get("driver_id")
        date_str = request.query_params.get("date")
        if not driver_id or not date_str:
            return Response({"detail": "driver_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.select_related("branch", "category").filter(id=int(driver_id)).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        target_date = date.fromisoformat(date_str[:10])
        return Response(inspect_driver_day_constraints(driver, target_date))


def _apply_attendance_day_update(user, data: dict, not_permitted_status: int = status.HTTP_404_NOT_FOUND):
    if not isinstance(data, dict):
        return None, Response({"detail": "Each item must be an object."}, status=status.HTTP_400_BAD_REQUEST)
    driver_id = data.get("driver_id")
    date_str = data.get("date")
    new_status = (data.get("status") or "").strip().lower()
    reason = (data.get("reason") or data.get("note") or "").strip()
    if not driver_id or not date_str or new_status not in ("present", "absent", "holiday", "weekly_off", "review", "unmarked"):
        return None, Response({"detail": "Valid driver_id, date, and status are required."}, status=status.HTTP_400_BAD_REQUEST)

    if isinstance(driver_id, bool):
        return None, Response({"detail": "driver_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        driver_id_int = int(driver_id)
    except (TypeError, ValueError):
        return None, Response({"detail": "driver_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        target_date = date.fromisoformat(str(date_str)[:10])
    except ValueError:
        return None, Response({"detail": "Invalid date format."}, status=status.HTTP_400_BAD_REQUEST)

    driver = Driver.objects.select_related("branch", "category").filter(id=driver_id_int).first()
    if not driver or not is_branch_allowed(user, driver.branch_id):
        return None, Response({"detail": "Driver not found or not permitted."}, status=not_permitted_status)

    waivers_raw = data.get("waivers")
    if waivers_raw is not None and not isinstance(waivers_raw, dict):
        return None, Response({"detail": "waivers must be an object mapping flag_code to waiver details."}, status=status.HTTP_400_BAD_REQUEST)

    inspection = inspect_driver_day_constraints(driver, target_date)
    hard_failure_codes = {f["code"] for f in inspection["failures"] if f.get("hard", True)}

    validated_waivers: dict[str, dict] = {}
    for flag_code, w_data in (waivers_raw or {}).items():
        if flag_code not in hard_failure_codes:
            return None, Response(
                {"detail": f"Waiver code '{flag_code}' is not a current hard-failure code for this day."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(w_data, dict):
            return None, Response({"detail": f"Invalid waiver payload for '{flag_code}'."}, status=status.HTTP_400_BAD_REQUEST)
        w_reason = str(w_data.get("reason") or "").strip()
        if not w_reason:
            return None, Response({"detail": f"Waiver reason is required for '{flag_code}'."}, status=status.HTTP_400_BAD_REQUEST)
        allowance_mode = str(w_data.get("allowance_mode") or "full").strip().lower()
        if allowance_mode not in ("full", "prorated", "none"):
            return None, Response(
                {"detail": f"Invalid allowance_mode '{allowance_mode}' for '{flag_code}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        validated_waivers[flag_code] = {"reason": w_reason, "allowance_mode": allowance_mode}

    all_hard_waived = bool(hard_failure_codes) and hard_failure_codes.issubset(validated_waivers.keys())
    if new_status == "present" and not inspection["can_mark_present"] and not reason and not all_hard_waived:
        return None, Response(
            {"detail": "Waiver reason is required to mark present when constraints fail."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    allowance_amt, allowance_details = compute_day_allowances(driver, new_status)
    with transaction.atomic():
        existing_day = AttendanceMaster.objects.filter(driver=driver, date=target_date).first()
        prev_status = existing_day.status if existing_day else None
        defaults = {
            "status": new_status,
            "covered_by_leave": bool(existing_day.covered_by_leave) if (existing_day and new_status == "absent") else False,
            "allowance_amount": allowance_amt,
            "allowance_details": allowance_details,
            "locked_by_override": True,
            "auto_marked": False,
            "updated_by": user,
        }
        if reason:
            defaults["note"] = reason
        day, _ = AttendanceMaster.objects.update_or_create(
            driver=driver,
            date=target_date,
            defaults=defaults,
        )
        if validated_waivers:
            for flag_code, w_info in validated_waivers.items():
                AttendanceFlagResolution.objects.create(
                    attendance_day=day,
                    driver=driver,
                    date=target_date,
                    flag_type=flag_code,
                    action="WAIVE",
                    admin=user,
                    reason=w_info["reason"],
                    old_values={"status": prev_status},
                    new_values={"allowance_mode": w_info["allowance_mode"]},
                )
        elif reason and not inspection["can_mark_present"]:
            AttendanceFlagResolution.objects.create(
                attendance_day=day,
                driver=driver,
                date=target_date,
                flag_type="MANUAL_WAIVER",
                action=f"MARK_{new_status.upper()}",
                admin=user,
                reason=reason,
            )
        audit_details = {
            "driver_id": driver.id,
            "date": target_date.isoformat(),
            "status": new_status,
            "reason": reason,
        }
        if validated_waivers:
            audit_details["waivers"] = validated_waivers
        AuditLog.objects.create(
            admin=user,
            action="UPDATE_ATTENDANCE_DAY",
            target_type="attendance_master",
            target_id=day.id,
            details=audit_details,
        )
    return {"id": day.id, "driver_id": driver.id, "date": target_date.isoformat(), "status": day.status}, None


class AdminAttendanceDayUpdateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        result, err = _apply_attendance_day_update(request.user, request.data, status.HTTP_404_NOT_FOUND)
        if err:
            return err
        return Response(result)


class AdminAttendanceBulkUpdateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        items = request.data.get("items") or request.data.get("updates") or []
        if not isinstance(items, list) or not items:
            return Response({"detail": "items list is required."}, status=status.HTTP_400_BAD_REQUEST)

        results = []
        with transaction.atomic():
            for item in items:
                result, err = _apply_attendance_day_update(request.user, item, status.HTTP_403_FORBIDDEN)
                if err:
                    transaction.set_rollback(True)
                    return err
                results.append(result)
        return Response({"updated": len(results), "items": results})


class AdminAttendanceExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "export", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        parsed = _parse_month(request.query_params.get("month"))
        if not parsed:
            return Response({"detail": "Invalid month format. Expected YYYY-MM."}, status=status.HTTP_400_BAD_REQUEST)
        year, month = parsed
        start_date = date(year, month, 1)
        end_date = date(year, month, calendar.monthrange(year, month)[1])

        qs = AttendanceMaster.objects.select_related("driver", "driver__branch").filter(date__range=(start_date, end_date))
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(driver__branch_id__in=allowed_branches)
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            if not is_branch_allowed(request.user, int(branch_id)):
                return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            qs = qs.filter(driver__branch_id=int(branch_id))

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="attendance_{year}_{month:02d}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Driver ID", "Driver Name", "Branch", "Date", "Status", "Hours", "Allowance"])
        for r in qs.order_by("driver__name", "date").iterator(chunk_size=500):
            writer.writerow([r.driver_id, r.driver.name, r.driver.branch.name if r.driver.branch_id else "", r.date.isoformat(), r.status, float(r.duty_hours_worked), float(r.allowance_amount or 0)])
        return response


class AdminWhoIsInView(APIView):
    """GET /v1/admin/attendance/who-is-in — live Who Is In breakdown for Chauffeur -> Attendance -> Who Is In."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        from apps.core.scoping import apply_branch_and_category_scope
        from apps.shifts.models import ShiftPunch, ShiftStatus

        today = ist_today()
        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "category").filter(is_active=True),
            request.user,
            requested_branch_id=request.query_params.get("branch_id"),
        ).order_by("name")

        drivers = list(drv_qs[:500])
        driver_ids = [d.id for d in drivers]
        open_shifts = {
            s.driver_id: s
            for s in ShiftPunch.objects.filter(driver_id__in=driver_ids, business_date=today, status=ShiftStatus.OPEN)
        }
        leaves = {
            l.driver_id: l
            for l in DriverLeave.objects.filter(driver_id__in=driver_ids, date=today, status="approved")
        }

        items = []
        for d in drivers:
            if d.id in open_shifts:
                state = "IN"
            elif d.id in leaves:
                state = "ON_LEAVE"
            else:
                state = "NOT_IN"
            items.append({
                "driver_id": d.id,
                "name": d.name,
                "mobile": d.mobile,
                "branch_name": d.branch.name if d.branch_id else "",
                "category_name": d.category.name if d.category_id else (d.ride_category or ""),
                "state": state,
                "punch_in_at": open_shifts[d.id].punch_in_at.isoformat() if d.id in open_shifts else None,
            })
        return Response({"date": today.isoformat(), "total": len(items), "items": items})


class AdminAutoMarkView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target_date = (request.data.get("target_date") or ist_today().isoformat())[:10]
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        force = bool(request.data.get("force_reevaluate", False))
        result = run_auto_marking_for_date_task(target_date, int(branch_id) if branch_id else None, force)
        return Response(result)


class AdminAttendanceConfigView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        scope = request.query_params.get("scope", "global")
        scope_id = request.query_params.get("scope_id")
        cfg = AttendanceConfig.objects.filter(scope=scope, scope_id=scope_id).first()
        if not cfg:
            return Response({"scope": scope, "scope_id": scope_id, "weekly_off_days": [6], "start_window_mins": 10, "allowed_shortfall_mins": 15})
        return Response({
            "id": cfg.id,
            "scope": cfg.scope,
            "scope_id": cfg.scope_id,
            "default_shift_start": cfg.default_shift_start,
            "default_shift_end": cfg.default_shift_end,
            "default_duty_hours": float(cfg.default_duty_hours) if cfg.default_duty_hours is not None else None,
            "start_window_mins": cfg.start_window_mins,
            "allowed_shortfall_mins": cfg.allowed_shortfall_mins,
            "weekly_off_days": cfg.weekly_off_days,
        })

    def post(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        scope = request.data.get("scope", "global")
        scope_id = request.data.get("scope_id")
        if scope == "global" and request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Only Super Admin can update global config."}, status=status.HTTP_403_FORBIDDEN)
        if scope == "branch" and scope_id and not is_branch_allowed(request.user, int(scope_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        defaults = {"updated_by": request.user}
        for field in ("default_shift_start", "default_shift_end", "default_duty_hours", "start_window_mins", "allowed_shortfall_mins", "weekly_off_days", "offday_pay_rule"):
            if field in request.data:
                defaults[field] = request.data[field]
        cfg, _ = AttendanceConfig.objects.update_or_create(scope=scope, scope_id=scope_id, defaults=defaults)
        invalidate_attendance_config_cache()
        reevaluate_on_config_change_task(scope, str(scope_id) if scope_id else None, days_back=1)
        return Response({"id": cfg.id, "scope": cfg.scope, "scope_id": cfg.scope_id})


class AdminHolidayListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = HolidayList.objects.select_related("branch").order_by("date")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(Q(branch_id__in=allowed) | Q(branch__isnull=True))
        return Response([
            {"id": h.id, "date": h.date.isoformat(), "name": h.name, "branch_id": h.branch_id}
            for h in qs
        ])

    def post(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        branch_id = request.data.get("branch_id")
        if branch_id is None and request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Only Super Admin can create global holidays."}, status=status.HTTP_403_FORBIDDEN)
        if branch_id is not None and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        h_date = date.fromisoformat(str(request.data["date"])[:10])
        h, created = HolidayList.objects.get_or_create(date=h_date, branch_id=branch_id, defaults={"name": request.data["name"]})
        return Response({"id": h.id, "date": h.date.isoformat(), "name": h.name, "branch_id": h.branch_id}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class AdminLeaveListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = DriverLeave.objects.select_related("driver").order_by("-date")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(driver__branch_id__in=allowed)
        return Response([
            {"id": l.id, "driver_id": l.driver_id, "driver_name": l.driver.name, "date": l.date.isoformat(), "leave_type": l.leave_type, "status": l.status}
            for l in qs
        ])

    def post(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.filter(id=int(request.data["driver_id"])).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_403_FORBIDDEN)
        l_date = date.fromisoformat(str(request.data["date"])[:10])
        leave, created = DriverLeave.objects.update_or_create(
            driver=driver,
            date=l_date,
            defaults={"leave_type": request.data.get("leave_type", "casual"), "status": "approved", "reason": request.data.get("reason"), "approved_by": request.user},
        )
        return Response({"id": leave.id, "driver_id": driver.id, "date": leave.date.isoformat(), "status": leave.status}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

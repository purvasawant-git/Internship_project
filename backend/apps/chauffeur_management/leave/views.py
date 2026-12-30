from datetime import date
from decimal import Decimal
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm, is_branch_allowed, is_category_allowed
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.chauffeur_management.attendance.rulebook import ist_today
from apps.chauffeur_management.leave.models import (
    DriverLeave,
    LeaveDurationType,
    LeavePolicySetting,
    LeaveStatus,
)
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_month_param
from apps.core.working_days import compute_working_days_and_leave_summary
from apps.drivers.models import Driver

MAX_LEAVE_BALANCE_CAP = Decimal("45.0")

ALLOWED_LEAVE_TYPES = {"CL", "SL", "CASUAL LEAVE", "SICK LEAVE", "HALF DAY"}


def _validate_admin_leave_dates(driver: Driver, from_date: date, to_date: date, *, check_prev_month: bool = True) -> str | None:
    if check_prev_month and from_date < ist_today().replace(day=1):
        return "Admins cannot manually apply or modify leave for previous months."

    holiday = (
        HolidayList.objects.filter(date__range=(from_date, to_date))
        .filter(
            Q(is_national=True)
            | (Q(branch_id=driver.branch_id) & (Q(ride_category_id__isnull=True) | Q(ride_category_id=driver.ride_category_id)))
        )
        .order_by("date")
        .first()
    )
    if holiday:
        return f"Cannot apply leave on declared holiday {holiday.date.isoformat()} ({holiday.name})."
    return None


def _recalculate_leave_months(driver_id: int, ranges: list[tuple[date, date]]) -> None:
    """Recalculate every unlocked payroll month touched by the given date ranges."""
    from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month

    months_seen: set[tuple[int, int]] = set()
    for start_d, end_d in ranges:
        if not start_d or not end_d:
            continue
        if end_d < start_d:
            start_d, end_d = end_d, start_d
        y, m = start_d.year, start_d.month
        end_ym = end_d.year * 100 + end_d.month
        while (y * 100 + m) <= end_ym:
            if (y, m) not in months_seen:
                months_seen.add((y, m))
                recalculate_unlocked_payroll_for_driver_month(driver_id, date(y, m, 1))
            if m == 12:
                y += 1
                m = 1
            else:
                m += 1


def _validate_leave_type(raw_type: str) -> str | None:
    val = (raw_type or "CL").strip().upper()
    if val in ("CL", "CASUAL LEAVE"):
        return "CL"
    if val in ("SL", "SICK LEAVE"):
        return "SL"
    if val == "HALF DAY" or val == "HALF_DAY":
        return "CL"
    return None


class LeaveTypesView(APIView):
    """GET /v1/admin/leaves/types — single source of truth for allowed leave types."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response([
            {"value": "CL", "label": "Casual Leave", "backend_type": "CL", "duration_type": "full_day", "units": 1.0},
            {"value": "SL", "label": "Sick Leave", "backend_type": "SL", "duration_type": "full_day", "units": 1.0},
            {"value": "HALF_DAY", "label": "Half Day (0.5d)", "backend_type": "CL", "duration_type": "first_half", "units": 0.5},
        ])


def _serialize_leave(l: DriverLeave) -> dict:
    return {
        "id": l.id,
        "driver_id": l.driver_id,
        "driver_name": l.driver.name,
        "mobile": l.driver.mobile,
        "branch_id": l.driver.branch_id,
        "branch_name": l.driver.branch.name if l.driver.branch_id else "",
        "category_id": l.driver.ride_category_id,
        "category_name": l.driver.ride_category.name if l.driver.ride_category_id else "",
        "leave_type": l.leave_type,
        "from_date": l.from_date.isoformat(),
        "to_date": l.to_date.isoformat(),
        "days": float(l.days),
        "duration_type": l.duration_type,
        "status": l.status,
        "reason": l.reason or "",
        "approved_by_name": (
            (l.approved_by.email or l.approved_by.username)
            if l.approved_by_id
            else ""
        ),
    }


class LeaveCalendarView(APIView):
    """Single source of truth for viewing and creating leave records via Leave Calendar."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        _, _, start_date, end_date = parse_month_param(request.query_params.get("month"), ist_today())
        qs = apply_branch_and_category_scope(
            DriverLeave.objects.select_related("driver", "driver__branch", "driver__ride_category", "approved_by").filter(
                from_date__lte=end_date,
                to_date__gte=start_date,
                status__in=[LeaveStatus.APPROVED, LeaveStatus.AVAILED],
            ),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        ).order_by("from_date", "driver__name")
        return Response([_serialize_leave(l) for l in qs])

    def post(self, request):
        if not has_perm(request.user, "approve_leave"):
            return Response({"detail": "Only Super Admin and Branch Admin can create leaves."}, status=status.HTTP_403_FORBIDDEN)
        try:
            driver_id = int(request.data["driver_id"])
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "Valid driver_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        driver = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if (
            not driver
            or not is_branch_allowed(request.user, driver.branch_id)
            or not is_category_allowed(request.user, driver.ride_category_id)
        ):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_403_FORBIDDEN)

        from_date = parse_iso_date(request.data.get("from_date") or request.data.get("date"), "from_date")
        to_date = parse_iso_date(request.data.get("to_date"), "to_date") or from_date
        if not from_date or to_date < from_date:
            return Response({"detail": "Invalid leave date range."}, status=status.HTTP_400_BAD_REQUEST)

        err_msg = _validate_admin_leave_dates(driver, from_date, to_date)
        if err_msg:
            return Response({"detail": err_msg}, status=status.HTTP_409_CONFLICT)

        leave_type = _validate_leave_type(request.data.get("leave_type") or "CL")
        if not leave_type:
            return Response(
                {"detail": "Privilege Leave (PL) and Compensatory Off (CO) are not supported."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        duration_type = request.data.get("duration_type", LeaveDurationType.FULL_DAY)
        if duration_type == LeaveDurationType.FULL_DAY and "half" in leave_type.lower():
            duration_type = LeaveDurationType.FIRST_HALF
        days_val = (
            Decimal("0.5")
            if duration_type != LeaveDurationType.FULL_DAY and from_date == to_date
            else Decimal(str((to_date - from_date).days + 1))
        )

        leave = DriverLeave.objects.create(
            driver=driver,
            leave_type=leave_type,
            from_date=from_date,
            to_date=to_date,
            days=days_val,
            duration_type=duration_type,
            status=LeaveStatus.APPROVED,
            reason=request.data.get("reason"),
            created_by=request.user,
            approved_by=request.user,
            approved_at=timezone.now(),
        )
        _recalculate_leave_months(driver.id, [(from_date, to_date)])
        return Response(_serialize_leave(leave), status=status.HTTP_201_CREATED)


class LeaveDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, leave_id: int):
        if not has_perm(request.user, "approve_leave"):
            return Response({"detail": "Only Super Admin and Branch Admin can update leaves."}, status=status.HTTP_403_FORBIDDEN)
        leave = (
            DriverLeave.objects.select_related("driver", "driver__branch", "driver__ride_category", "approved_by")
            .filter(id=leave_id)
            .first()
        )
        if (
            not leave
            or not is_branch_allowed(request.user, leave.driver.branch_id)
            or not is_category_allowed(request.user, leave.driver.ride_category_id)
        ):
            return Response({"detail": "Leave record not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        old_from, old_to = leave.from_date, leave.to_date
        if "from_date" in request.data and request.data["from_date"]:
            new_from = parse_iso_date(request.data["from_date"], "from_date")
            if not new_from:
                return Response({"detail": "Invalid from_date."}, status=status.HTTP_400_BAD_REQUEST)
            leave.from_date = new_from
        if "to_date" in request.data and request.data["to_date"]:
            new_to = parse_iso_date(request.data["to_date"], "to_date")
            if not new_to:
                return Response({"detail": "Invalid to_date."}, status=status.HTTP_400_BAD_REQUEST)
            leave.to_date = new_to
        if leave.to_date < leave.from_date:
            return Response({"detail": "to_date cannot be before from_date."}, status=status.HTTP_400_BAD_REQUEST)

        is_date_edit = "from_date" in request.data or "to_date" in request.data
        is_admin_created = leave.created_by_id != leave.driver.user_id
        if is_date_edit or is_admin_created:
            err_msg = _validate_admin_leave_dates(leave.driver, leave.from_date, leave.to_date, check_prev_month=is_date_edit or is_admin_created)
            if err_msg:
                return Response({"detail": err_msg}, status=status.HTTP_409_CONFLICT)

        if "leave_type" in request.data and request.data["leave_type"]:
            validated = _validate_leave_type(str(request.data["leave_type"]))
            if not validated:
                return Response(
                    {"detail": "Privilege Leave (PL) and Compensatory Off (CO) are not supported."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            leave.leave_type = validated
        if "duration_type" in request.data and request.data["duration_type"]:
            leave.duration_type = str(request.data["duration_type"]).strip()
        elif "leave_type" in request.data:
            leave.duration_type = (
                LeaveDurationType.FIRST_HALF
                if "half" in leave.leave_type.lower()
                else LeaveDurationType.FULL_DAY
            )
        if "reason" in request.data:
            leave.reason = (request.data.get("reason") or "").strip() or None
        if "status" in request.data and request.data["status"] in dict(LeaveStatus.choices):
            leave.status = request.data["status"]
            if leave.status in (LeaveStatus.APPROVED, LeaveStatus.REJECTED):
                leave.approved_by = request.user
                leave.approved_at = timezone.now()

        if leave.duration_type != LeaveDurationType.FULL_DAY and leave.from_date == leave.to_date:
            leave.days = Decimal("0.5")
        else:
            leave.days = Decimal(str((leave.to_date - leave.from_date).days + 1))

        leave.save()
        _recalculate_leave_months(leave.driver_id, [(old_from, old_to), (leave.from_date, leave.to_date)])
        return Response(_serialize_leave(leave), status=status.HTTP_200_OK)

    def delete(self, request, leave_id: int):
        if not has_perm(request.user, "approve_leave"):
            return Response({"detail": "Only Super Admin and Branch Admin can delete leaves."}, status=status.HTTP_403_FORBIDDEN)
        leave = DriverLeave.objects.select_related("driver").filter(id=leave_id).first()
        if (
            not leave
            or not is_branch_allowed(request.user, leave.driver.branch_id)
            or not is_category_allowed(request.user, leave.driver.ride_category_id)
        ):
            return Response({"detail": "Leave record not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        drv_id = leave.driver_id
        old_from, old_to = leave.from_date, leave.to_date
        if old_from < ist_today().replace(day=1):
            return Response({"detail": "Admins cannot delete leave records from previous months."}, status=status.HTTP_409_CONFLICT)
        leave.delete()
        _recalculate_leave_months(drv_id, [(old_from, old_to)])
        return Response({"deleted": True, "id": leave_id}, status=status.HTTP_200_OK)


class EmployeeLeaveLedgerView(APIView):
    """
    GET /v1/admin/leaves/employee
    Derived, real-time employee leave ledger — one row per RBAC-scoped chauffeur.
    No stored balances; computed on the fly from joining date, Admin Tools policy,
    DriverLeave (mobile applied / admin granted), and AttendanceMaster (absent days).
    """

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        today = ist_today()
        year_param = request.query_params.get("year")
        year = int(year_param) if (year_param and year_param.isdigit()) else today.year

        driver_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category", "sensitive_profile").filter(is_active=True),
            request.user,
            branch_field="branch_id",
            category_field="ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        req_cat = request.query_params.get("category_id")
        if req_cat and str(req_cat).isdigit():
            driver_qs = driver_qs.filter(ride_category_id=int(req_cat))

        search = (request.query_params.get("search") or "").strip()
        if search:
            q_filter = Q(name__icontains=search) | Q(mobile__icontains=search)
            if search.isdigit():
                q_filter = q_filter | Q(id=int(search))
            driver_qs = driver_qs.filter(q_filter)

        drivers = list(driver_qs.order_by("name", "id"))
        driver_ids = [d.id for d in drivers]

        monthly_rate = LeavePolicySetting.get_monthly_rate()
        cap_float = float(MAX_LEAVE_BALANCE_CAP)
        monthly_float = float(monthly_rate)

        applied_map: dict[int, float] = {}
        granted_map: dict[int, float] = {}
        availed_map: dict[int, float] = {}
        deduction_map: dict[int, float] = {}

        year_start = date(year, 1, 1)
        year_end = date(year, 12, 31)

        if driver_ids:
            leave_rows_by_drv: dict[int, list] = {}
            for lv in DriverLeave.objects.filter(
                driver_id__in=driver_ids,
                from_date__lte=year_end,
                to_date__gte=year_start,
            ):
                leave_rows_by_drv.setdefault(lv.driver_id, []).append(lv)
                if lv.status == LeaveStatus.PENDING:
                    applied_map[lv.driver_id] = applied_map.get(lv.driver_id, 0.0) + float(lv.days or 0)
                elif lv.status in (LeaveStatus.APPROVED, LeaveStatus.AVAILED):
                    granted_map[lv.driver_id] = granted_map.get(lv.driver_id, 0.0) + float(lv.days or 0)

            att_rows_by_drv: dict[int, list] = {}
            for att in AttendanceMaster.objects.filter(
                driver_id__in=driver_ids,
                date__range=(year_start, year_end),
            ):
                att_rows_by_drv.setdefault(att.driver_id, []).append(att)

            for did in driver_ids:
                summary = compute_working_days_and_leave_summary(
                    period_start=year_start,
                    period_end=year_end,
                    att_rows=att_rows_by_drv.get(did, []),
                    leave_rows=leave_rows_by_drv.get(did, []),
                )
                availed_map[did] = float(summary["availed_leave_days"])
                deduction_map[did] = float(summary["deducted_days"])

        ref_date = today if year >= today.year else date(year, 12, 31)

        items = []
        for drv in drivers:
            profile = getattr(drv, "sensitive_profile", None)
            joining_date = profile.doj if (profile and profile.doj) else drv.created_at.date()
            if joining_date <= ref_date:
                months_elapsed = max(
                    0,
                    (ref_date.year - joining_date.year) * 12 + (ref_date.month - joining_date.month),
                )
            else:
                months_elapsed = 0

            opening_balance = round(months_elapsed * monthly_float, 2)
            lapsed = round(max(0.0, opening_balance - cap_float), 2)
            ob_after_lapse = min(opening_balance, cap_float)

            applied = round(applied_map.get(drv.id, 0.0), 2)
            granted = round(granted_map.get(drv.id, 0.0), 2)
            availed = round(availed_map.get(drv.id, 0.0), 2)
            leave_deduction = round(deduction_map.get(drv.id, 0.0), 2)
            balance = round(max(0.0, ob_after_lapse - granted), 2)

            items.append(
                {
                    "driver_id": drv.id,
                    "driver_name": drv.name,
                    "mobile": drv.mobile,
                    "branch_id": drv.branch_id,
                    "branch_name": drv.branch.name if drv.branch_id else "",
                    "category_id": drv.ride_category_id,
                    "category_name": drv.ride_category.name if drv.ride_category_id else "",
                    "joining_date": joining_date.isoformat(),
                    "opening_balance": opening_balance,
                    "applied": applied,
                    "granted": granted,
                    "availed": availed,
                    "leave_deduction": leave_deduction,
                    "lapsed": lapsed,
                    "balance": balance,
                }
            )

        return Response(
            {
                "year": year,
                "leave_granted_per_month": monthly_float,
                "max_leave_cap": cap_float,
                "items": items,
            }
        )


class LeaveGrantBatchView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        qs = apply_branch_and_category_scope(
            DriverLeave.objects.select_related(
                "driver", "driver__branch", "driver__ride_category", "driver__sensitive_profile", "approved_by"
            ).all(),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )

        year_param = request.query_params.get("year")
        if year_param:
            try:
                yr = int(year_param)
                qs = qs.filter(from_date__lte=date(yr, 12, 31), to_date__gte=date(yr, 1, 1))
            except ValueError:
                pass

        status_param = (request.query_params.get("status") or "").strip().lower()
        if status_param and status_param != "all":
            qs = qs.filter(status=status_param)

        # Put pending mobile requests first, then newest granted/other records
        rows_list = sorted(
            qs.order_by("-created_at", "-id")[:250],
            key=lambda x: (0 if x.status == LeaveStatus.PENDING else 1),
        )

        batches_map: dict[tuple, dict] = {}
        for item in rows_list:
            created_key = item.created_at.strftime("%Y-%m-%d %H:%M") if item.created_at else item.from_date.isoformat()
            is_mobile_req = item.status == LeaveStatus.PENDING or (item.created_by_id == item.driver.user_id)
            freq = "Mobile Request" if is_mobile_req else "Ad-hoc"
            group_key = (item.status, freq, created_key, item.leave_type, item.from_date.isoformat(), item.to_date.isoformat())
            if group_key not in batches_map:
                if item.duration_type != LeaveDurationType.FULL_DAY:
                    leave_label = "Half Day"
                elif item.leave_type == "CL":
                    leave_label = "Casual Leave"
                elif item.leave_type == "SL":
                    leave_label = "Sick Leave"
                else:
                    leave_label = item.leave_type
                batches_map[group_key] = {
                    "batchId": item.id,
                    "grantedOn": item.created_at.strftime("%d %b %Y %H:%M:%S") if item.created_at else item.from_date.isoformat(),
                    "period": f"{item.from_date.isoformat()} to {item.to_date.isoformat()}",
                    "frequency": freq,
                    "leaveType": leave_label,
                    "scheme": item.reason or ("Mobile Application" if is_mobile_req else "Admin Grant"),
                    "leaveStatus": item.status,
                    "headcount": 0,
                    "rows": [],
                }
            emp_prof = getattr(item.driver, "sensitive_profile", None)
            joining = emp_prof.doj.strftime("%d %b %Y") if emp_prof and emp_prof.doj else "—"
            batches_map[group_key]["rows"].append({
                "id": str(item.id),
                "employeeNo": f"DRV-{item.driver_id}",
                "name": item.driver.name,
                "status": item.status.capitalize(),
                "joiningDate": joining,
                "days": float(item.days),
                "reason": item.reason or "",
            })
            batches_map[group_key]["headcount"] = len(batches_map[group_key]["rows"])

        return Response(list(batches_map.values()))

    def post(self, request):
        if not has_perm(request.user, "approve_leave"):
            return Response(
                {"detail": "Only Super Admin and Branch Admin can grant/approve leaves."},
                status=status.HTTP_403_FORBIDDEN,
            )
        driver_ids = request.data.get("driver_ids") or []
        from_date = parse_iso_date(request.data.get("from_date"), "from_date")
        to_date = parse_iso_date(request.data.get("to_date"), "to_date") or from_date
        if not driver_ids or not from_date or to_date < from_date:
            return Response({"detail": "Valid driver_ids and date range are required."}, status=status.HTTP_400_BAD_REQUEST)

        leave_type = _validate_leave_type(request.data.get("leave_type", "CL"))
        if not leave_type:
            return Response(
                {"detail": "Privilege Leave (PL) and Compensatory Off (CO) are not supported."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        duration_type = request.data.get("duration_type", LeaveDurationType.FULL_DAY)
        days_val = (
            Decimal("0.5")
            if duration_type != LeaveDurationType.FULL_DAY and from_date == to_date
            else Decimal(str((to_date - from_date).days + 1))
        )
        reason = (request.data.get("reason") or "Admin granted leave").strip()

        created = []
        with transaction.atomic():
            for did in driver_ids:
                drv = Driver.objects.filter(id=int(did)).first()
                if not drv or not is_branch_allowed(request.user, drv.branch_id):
                    return Response({"detail": f"Driver {did} not permitted."}, status=status.HTTP_403_FORBIDDEN)
                err_msg = _validate_admin_leave_dates(drv, from_date, to_date)
                if err_msg:
                    return Response({"detail": err_msg}, status=status.HTTP_409_CONFLICT)
                leave = DriverLeave.objects.create(
                    driver=drv,
                    leave_type=leave_type,
                    from_date=from_date,
                    to_date=to_date,
                    days=days_val,
                    duration_type=duration_type,
                    status=LeaveStatus.APPROVED,
                    reason=reason,
                    created_by=request.user,
                    approved_by=request.user,
                    approved_at=timezone.now(),
                )
                created.append(leave.id)
        for did in driver_ids:
            _recalculate_leave_months(int(did), [(from_date, to_date)])
        return Response({"granted_records": len(created), "ids": created}, status=status.HTTP_201_CREATED)

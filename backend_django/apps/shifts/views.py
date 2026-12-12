import csv
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication, DriverJWTAuthentication
from apps.accounts.rbac import RBACPermission, can, get_allowed_branches, is_branch_allowed
from apps.attendance.rulebook import evaluate_driver_day_attendance, ist_today, resolve_driver_config
from apps.audit.models import AuditLog
from apps.categories.models import RideCategory, parse_working_hours_to_decimal
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date
from apps.drivers.models import Driver
from apps.shifts.models import AttendanceAdjustment, ShiftPunch, ShiftStatus
from apps.shifts.services import auto_close_shift_if_stale, auto_close_stale_shifts

CANCEL_WINDOW_SECS = 190
MIN_PUNCH_OUT_FREEZE_SECS = 180


def _serialize_shift(s: ShiftPunch) -> dict:
    return {
        "id": s.id,
        "driver_id": s.driver_id,
        "driver_name": s.driver.name if hasattr(s, "driver") and s.driver_id else None,
        "driver_mobile": s.driver.mobile if hasattr(s, "driver") and s.driver_id else None,
        "branch_name": s.driver.branch.name if hasattr(s, "driver") and s.driver_id and s.driver.branch_id else None,
        "business_date": s.business_date.isoformat(),
        "shift_no": s.shift_no,
        "punch_in_at": s.punch_in_at.isoformat() if s.punch_in_at else None,
        "punch_out_at": s.punch_out_at.isoformat() if s.punch_out_at else None,
        "in_lat": float(s.in_lat) if s.in_lat is not None else None,
        "in_lng": float(s.in_lng) if s.in_lng is not None else None,
        "out_lat": float(s.out_lat) if s.out_lat is not None else None,
        "out_lng": float(s.out_lng) if s.out_lng is not None else None,
        "in_accuracy_m": s.in_accuracy_m,
        "out_accuracy_m": s.out_accuracy_m,
        "in_flagged": s.in_flagged,
        "out_flagged": s.out_flagged,
        "status": s.status,
        "category": s.category,
        "version": s.version,
    }


def _auto_close_stale_for_driver(driver: Driver, now_utc: datetime) -> ShiftPunch | None:
    open_shift = ShiftPunch.objects.filter(driver=driver, status=ShiftStatus.OPEN).order_by("-punch_in_at").first()
    if not open_shift:
        return None
    open_shift.driver = driver
    if auto_close_shift_if_stale(open_shift, now_utc=now_utc):
        return open_shift
    return None


class DriverTodayAttendanceView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def get(self, request):
        driver = Driver.objects.select_related("branch", "category").get(id=request.user.id)
        now_utc = datetime.now(dt_timezone.utc)
        auto_closed = _auto_close_stale_for_driver(driver, now_utc)
        today = ist_today()

        shifts = list(
            ShiftPunch.objects.select_related("driver", "driver__branch")
            .filter(driver=driver, business_date=today)
            .exclude(status=ShiftStatus.CANCELLED)
            .order_by("shift_no")
        )
        open_shift = next((s for s in shifts if s.status == ShiftStatus.OPEN), None)
        can_cancel = False
        cancel_secs = 0
        if open_shift:
            pin = open_shift.punch_in_at if open_shift.punch_in_at.tzinfo else open_shift.punch_in_at.replace(tzinfo=dt_timezone.utc)
            elapsed = (now_utc - pin).total_seconds()
            if elapsed <= CANCEL_WINDOW_SECS:
                can_cancel = True
                cancel_secs = int(CANCEL_WINDOW_SECS - elapsed)

        cfg = resolve_driver_config(driver)
        return Response({
            "shifts": [_serialize_shift(s) for s in shifts],
            "has_open_shift": open_shift is not None,
            "current_open_shift": _serialize_shift(open_shift) if open_shift else None,
            "can_punch_in": len(shifts) == 0 and open_shift is None,
            "can_cancel": can_cancel,
            "cancel_seconds_remaining": cancel_secs,
            "reporting_from": driver.reporting_from or cfg.get("default_shift_start"),
            "reporting_to": driver.reporting_to or cfg.get("default_shift_end"),
            "duty_hours": float(cfg.get("default_duty_hours") or 9.0),
            "auto_closed_notice": (
                "Previous shift was auto-closed."
                if auto_closed
                else None
            ),
            "explicit_closed_notice": None,
        })


class DriverPunchInView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        req_id = (request.data.get("client_request_id") or request.headers.get("X-Request-ID") or "").strip()[:36] or None
        lat = request.data.get("latitude")
        lng = request.data.get("longitude")
        acc = request.data.get("accuracy_m")
        is_mocked = bool(request.data.get("is_mocked", False))
        cat_name = (request.data.get("category") or "").strip() or None
        now_utc = datetime.now(dt_timezone.utc)
        today = ist_today()

        with transaction.atomic():
            driver = Driver.objects.select_for_update().select_related("branch", "category").get(id=request.user.id)

            if req_id:
                existing = ShiftPunch.objects.filter(driver=driver, client_request_id_in=req_id).first()
                if existing:
                    return Response({"detail": "Already punched in.", "shift": _serialize_shift(existing)})

            _auto_close_stale_for_driver(driver, now_utc)

            if ShiftPunch.objects.filter(driver=driver, status=ShiftStatus.OPEN).exists():
                return Response({"detail": "You already have an open shift."}, status=status.HTTP_409_CONFLICT)

            existing_today = ShiftPunch.objects.filter(driver=driver, business_date=today).exclude(status=ShiftStatus.CANCELLED).count()
            if existing_today >= 1:
                return Response({"detail": "Maximum 1 shift per day already completed."}, status=status.HTTP_409_CONFLICT)

            chosen_cat = driver.category.name if driver.category_id else (driver.default_category or driver.ride_category)
            if cat_name:
                cat_qs = RideCategory.objects.filter(name__iexact=cat_name, is_active=True)
                if driver.branch_id:
                    cat_qs = cat_qs.filter(Q(branch_id=driver.branch_id) | Q(branches__id=driver.branch_id) | Q(is_global=True)).distinct()
                else:
                    cat_qs = cat_qs.filter(is_global=True)
                cat_obj = cat_qs.first()
                if not cat_obj:
                    return Response({"detail": "Selected category is not active for your branch."}, status=status.HTTP_400_BAD_REQUEST)
                chosen_cat = cat_obj.name

            used_nos = set(
                ShiftPunch.objects.filter(driver=driver, business_date=today).values_list("shift_no", flat=True)
            )
            next_no = next((n for n in (1, 2) if n not in used_nos), None)
            if next_no is None:
                return Response({"detail": "Shift slot limit reached for today."}, status=status.HTTP_409_CONFLICT)

            flagged = is_mocked or (acc is not None and float(acc) > settings.GPS_ACCURACY_LIMIT_M)
            shift = ShiftPunch.objects.create(
                driver=driver,
                business_date=today,
                shift_no=next_no,
                punch_in_at=now_utc,
                in_lat=Decimal(str(round(float(lat), 6))) if lat is not None else None,
                in_lng=Decimal(str(round(float(lng), 6))) if lng is not None else None,
                in_accuracy_m=float(acc) if acc is not None else None,
                in_is_mocked=is_mocked,
                in_flagged=flagged,
                status=ShiftStatus.OPEN,
                category=chosen_cat,
                client_request_id_in=req_id,
            )
            evaluate_driver_day_attendance(driver, today)

        return Response({"detail": "Punched in successfully.", "shift": _serialize_shift(shift)})


class DriverPunchOutView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        req_id = (request.data.get("client_request_id") or request.headers.get("X-Request-ID") or "").strip()[:36] or None
        lat = request.data.get("latitude")
        lng = request.data.get("longitude")
        acc = request.data.get("accuracy_m")
        is_mocked = bool(request.data.get("is_mocked", False))
        now_utc = datetime.now(dt_timezone.utc)

        with transaction.atomic():
            driver = Driver.objects.select_for_update().select_related("branch", "category").get(id=request.user.id)
            if req_id:
                existing = ShiftPunch.objects.filter(driver=driver, client_request_id_out=req_id).first()
                if existing:
                    return Response({"detail": "Already punched out.", "shift": _serialize_shift(existing)})

            shift = ShiftPunch.objects.select_for_update().filter(driver=driver, status=ShiftStatus.OPEN).order_by("-punch_in_at").first()
            if not shift:
                return Response({"detail": "No open shift found to punch out."}, status=status.HTTP_404_NOT_FOUND)

            pin = shift.punch_in_at if shift.punch_in_at.tzinfo else shift.punch_in_at.replace(tzinfo=dt_timezone.utc)
            if (now_utc - pin).total_seconds() < MIN_PUNCH_OUT_FREEZE_SECS:
                return Response(
                    {"detail": "Please wait 3 minutes after punch-in before punching out (use Cancel instead)."},
                    status=status.HTTP_409_CONFLICT,
                )

            flagged = is_mocked or (acc is not None and float(acc) > settings.GPS_ACCURACY_LIMIT_M)
            shift.punch_out_at = now_utc
            shift.out_lat = Decimal(str(round(float(lat), 6))) if lat is not None else None
            shift.out_lng = Decimal(str(round(float(lng), 6))) if lng is not None else None
            shift.out_accuracy_m = float(acc) if acc is not None else None
            shift.out_is_mocked = is_mocked
            shift.out_flagged = flagged
            shift.status = ShiftStatus.CLOSED
            shift.client_request_id_out = req_id
            shift.version += 1
            shift.save()
            evaluate_driver_day_attendance(driver, shift.business_date)

        return Response({"detail": "Punched out successfully.", "shift": _serialize_shift(shift)})


class DriverCancelPunchView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        now_utc = datetime.now(dt_timezone.utc)
        with transaction.atomic():
            driver = Driver.objects.select_for_update().select_related("branch", "category").get(id=request.user.id)
            shift = ShiftPunch.objects.select_for_update().filter(driver=driver, status=ShiftStatus.OPEN).order_by("-punch_in_at").first()
            if not shift:
                return Response({"detail": "No open shift to cancel."}, status=status.HTTP_404_NOT_FOUND)
            pin = shift.punch_in_at if shift.punch_in_at.tzinfo else shift.punch_in_at.replace(tzinfo=dt_timezone.utc)
            if (now_utc - pin).total_seconds() > CANCEL_WINDOW_SECS:
                return Response({"detail": "Cancel window (3 minutes) has expired."}, status=status.HTTP_409_CONFLICT)
            shift.status = ShiftStatus.CANCELLED
            shift.version += 1
            shift.save(update_fields=["status", "version"])
            evaluate_driver_day_attendance(driver, shift.business_date)
        return Response({"detail": "Shift cancelled."})


class DriverShiftHistoryView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def get(self, request):
        limit = min(200, max(1, int(request.query_params.get("limit", 150))))
        qs = (
            ShiftPunch.objects.select_related("driver", "driver__branch")
            .filter(driver_id=request.user.id)
            .exclude(status=ShiftStatus.CANCELLED)
            .order_by("-punch_in_at")
        )
        from_date = request.query_params.get("from_date")
        to_date = request.query_params.get("to_date")
        if from_date:
            qs = qs.filter(business_date__gte=from_date)
        if to_date:
            qs = qs.filter(business_date__lte=to_date)
        return Response([_serialize_shift(s) for s in qs[:limit]])


class AdminDashboardSummaryView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "operations"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        today = ist_today()
        allowed = get_allowed_branches(request.user)
        drv_qs = Driver.objects.filter(is_active=True)
        shift_qs = ShiftPunch.objects.filter(business_date=today).exclude(status=ShiftStatus.CANCELLED)
        if allowed is not None:
            drv_qs = drv_qs.filter(branch_id__in=allowed)
            shift_qs = shift_qs.filter(driver__branch_id__in=allowed)
        return Response({
            "active_drivers": drv_qs.count(),
            "on_duty": shift_qs.filter(status=ShiftStatus.OPEN).count(),
            "completed_today": shift_qs.filter(status__in=[ShiftStatus.CLOSED, ShiftStatus.ADJUSTED, ShiftStatus.AUTO_CLOSED]).count(),
            "flagged_today": shift_qs.filter(Q(in_flagged=True) | Q(out_flagged=True)).count(),
        })


class AdminOnDutyView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "operations"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = ShiftPunch.objects.select_related("driver", "driver__branch").filter(status=ShiftStatus.OPEN).order_by("-punch_in_at")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(driver__branch_id__in=allowed)
        return Response([_serialize_shift(s) for s in qs])


class AdminShiftsListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (can(request.user, "view", "operations") or can(request.user, "view", "shifts") or can(request.user, "export", "shifts")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = ShiftPunch.objects.select_related("driver", "driver__branch", "driver__category").exclude(status=ShiftStatus.CANCELLED)
        qs = apply_branch_and_category_scope(
            qs,
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )

        date_from = parse_iso_date(request.query_params.get("date_from"), "date_from")
        if date_from:
            qs = qs.filter(business_date__gte=date_from)
        date_to = parse_iso_date(request.query_params.get("date_to"), "date_to")
        if date_to:
            qs = qs.filter(business_date__lte=date_to)

        search = (request.query_params.get("search") or "").strip()
        if search:
            search_q = Q(driver__name__icontains=search) | Q(driver__mobile__icontains=search)
            if search.isdigit():
                search_q |= Q(driver_id=int(search))
            qs = qs.filter(search_q)

        counts_agg = qs.aggregate(
            all=Count("id"),
            open=Count("id", filter=Q(status=ShiftStatus.OPEN)),
            completed=Count("id", filter=Q(status__in=[ShiftStatus.CLOSED, ShiftStatus.ADJUSTED, ShiftStatus.AUTO_CLOSED])),
            flagged=Count("id", filter=Q(in_flagged=True) | Q(out_flagged=True)),
        )
        counts = {
            "all": counts_agg["all"] or 0,
            "open": counts_agg["open"] or 0,
            "completed": counts_agg["completed"] or 0,
            "flagged": counts_agg["flagged"] or 0,
        }

        status_filter = (request.query_params.get("status") or "").upper()
        if status_filter == "OPEN":
            qs = qs.filter(status=ShiftStatus.OPEN)
        elif status_filter == "COMPLETED":
            qs = qs.filter(status__in=[ShiftStatus.CLOSED, ShiftStatus.ADJUSTED, ShiftStatus.AUTO_CLOSED])
        elif status_filter == "FLAGGED":
            qs = qs.filter(Q(in_flagged=True) | Q(out_flagged=True))

        qs = qs.order_by("-punch_in_at")
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except (TypeError, ValueError):
            page = 1
        raw_size = request.query_params.get("page_size") or request.query_params.get("limit") or 50
        try:
            page_size = min(500, max(1, int(raw_size)))
        except (TypeError, ValueError):
            page_size = 50
        total = qs.count()
        total_pages = max(1, (total + page_size - 1) // page_size)
        items = [_serialize_shift(s) for s in qs[(page - 1) * page_size : page * page_size]]
        return Response({
            "total": total,
            "page": page,
            "limit": page_size,
            "page_size": page_size,
            "total_pages": total_pages,
            "counts": counts,
            "items": items,
        })

    def post(self, request):
        if not (can(request.user, "edit", "shifts") or can(request.user, "edit", "attendance")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.data.get("driver_id")
        b_date_str = request.data.get("business_date")
        pin_str = request.data.get("punch_in_at")
        pout_str = request.data.get("punch_out_at")
        reason = (request.data.get("reason") or "Manual admin shift").strip()
        if not driver_id or not b_date_str or not pin_str:
            return Response({"detail": "driver_id, business_date, and punch_in_at are required."}, status=status.HTTP_400_BAD_REQUEST)

        driver = Driver.objects.select_related("branch", "category").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        b_date = date.fromisoformat(str(b_date_str)[:10])
        pin = datetime.fromisoformat(str(pin_str).replace("Z", "+00:00"))
        pout = datetime.fromisoformat(str(pout_str).replace("Z", "+00:00")) if pout_str else None

        with transaction.atomic():
            existing_qs = ShiftPunch.objects.select_for_update().filter(driver=driver, business_date=b_date)
            active_count = existing_qs.exclude(status=ShiftStatus.CANCELLED).count()
            if active_count >= 2:
                return Response({"detail": "Maximum 2 shifts per day already exist."}, status=status.HTTP_409_CONFLICT)
            used_nos = set(existing_qs.values_list("shift_no", flat=True))
            next_no = next((n for n in (1, 2) if n not in used_nos), None)
            if next_no is None:
                return Response({"detail": "No available shift slot for this date."}, status=status.HTTP_409_CONFLICT)
            shift = ShiftPunch.objects.create(
                driver=driver,
                business_date=b_date,
                shift_no=next_no,
                punch_in_at=pin,
                punch_out_at=pout,
                status=ShiftStatus.ADJUSTED,
                category=driver.category.name if driver.category_id else driver.ride_category,
            )
            AuditLog.objects.create(
                admin=request.user,
                action="CREATE_MANUAL_SHIFT",
                target_type="shift_punch",
                target_id=shift.id,
                details={"reason": reason, "driver_id": driver.id},
            )
            evaluate_driver_day_attendance(driver, b_date)
        return Response(_serialize_shift(shift), status=status.HTTP_201_CREATED)


class AdminShiftDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, shift_id: int):
        if not (can(request.user, "view", "operations") or can(request.user, "view", "shifts")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        shift = ShiftPunch.objects.select_related("driver", "driver__branch").filter(id=shift_id).first()
        if not shift or not is_branch_allowed(request.user, shift.driver.branch_id):
            return Response({"detail": "Shift not found."}, status=status.HTTP_404_NOT_FOUND)
        data = _serialize_shift(shift)
        data["adjustments"] = [
            {
                "id": adj.id,
                "admin_id": adj.admin_id,
                "reason": adj.reason,
                "old_values": adj.old_values,
                "new_values": adj.new_values,
                "created_at": adj.created_at.isoformat(),
            }
            for adj in shift.adjustments.order_by("-created_at")
        ]
        return Response(data)

    def patch(self, request, shift_id: int):
        if not can(request.user, "edit", "shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 5:
            return Response({"detail": "Correction reason (min 5 chars) is required."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            shift = ShiftPunch.objects.select_for_update().select_related("driver").filter(id=shift_id).first()
            if not shift or not is_branch_allowed(request.user, shift.driver.branch_id):
                return Response({"detail": "Shift not found."}, status=status.HTTP_404_NOT_FOUND)
            expected_version = request.data.get("version")
            if expected_version is not None and int(expected_version) != shift.version:
                return Response({"detail": "Shift was modified concurrently. Please refresh."}, status=status.HTTP_409_CONFLICT)

            old_vals = {"punch_in_at": shift.punch_in_at.isoformat(), "punch_out_at": shift.punch_out_at.isoformat() if shift.punch_out_at else None, "status": shift.status}
            if request.data.get("punch_in_at"):
                shift.punch_in_at = datetime.fromisoformat(str(request.data["punch_in_at"]).replace("Z", "+00:00"))
            if request.data.get("punch_out_at"):
                shift.punch_out_at = datetime.fromisoformat(str(request.data["punch_out_at"]).replace("Z", "+00:00"))
            shift.status = ShiftStatus.ADJUSTED
            shift.version += 1
            shift.save()

            new_vals = {"punch_in_at": shift.punch_in_at.isoformat(), "punch_out_at": shift.punch_out_at.isoformat() if shift.punch_out_at else None, "status": shift.status}
            AttendanceAdjustment.objects.create(shift=shift, admin=request.user, old_values=old_vals, new_values=new_vals, reason=reason)
            AuditLog.objects.create(admin=request.user, action="ADJUST_SHIFT", target_type="shift_punch", target_id=shift.id, details={"reason": reason})
            evaluate_driver_day_attendance(shift.driver, shift.business_date)

        return Response(_serialize_shift(shift))


class AdminAutoCloseStaleView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not can(request.user, "edit", "shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        allowed = get_allowed_branches(request.user)
        closed = auto_close_stale_shifts(branch_ids=allowed)
        return Response({"closed_count": closed})


class AdminShiftsCsvExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "export", "shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = ShiftPunch.objects.select_related("driver", "driver__branch", "driver__category").exclude(status=ShiftStatus.CANCELLED).order_by("-punch_in_at")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(driver__branch_id__in=allowed)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="shifts_report.csv"'
        writer = csv.writer(response)
        writer.writerow(["Shift ID", "Date", "Driver", "Mobile", "Branch", "Category", "Required Hours", "Punch In", "Punch Out", "Status"])
        for s in qs.iterator(chunk_size=500):
            # Fix: use numeric duty_hours / parsed working_hours_display instead of formatting str as :g
            duty_dec = None
            if s.driver.category_id:
                duty_dec = s.driver.category.duty_hours or parse_working_hours_to_decimal(s.driver.category.working_hours_display)
            duty_str = f"{float(duty_dec):g}h" if duty_dec is not None and duty_dec > 0 else ""
            writer.writerow([
                s.id,
                s.business_date.isoformat(),
                s.driver.name,
                s.driver.mobile,
                s.driver.branch.name if s.driver.branch_id else "",
                s.category or "",
                duty_str,
                s.punch_in_at.isoformat(),
                s.punch_out_at.isoformat() if s.punch_out_at else "",
                s.status,
            ])
        return response

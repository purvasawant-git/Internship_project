from datetime import datetime, timezone as dt_timezone
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import DriverJWTAuthentication
from apps.chauffeur_management.attendance.rulebook import ist_today, resolve_driver_config
from apps.categories.models import RideCategory
from apps.core.outbox import emit_outbox_event
from apps.core.scoping import parse_iso_date
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus
from apps.shifts.services import auto_close_shift_if_stale
from apps.shifts.tasks import enqueue_evaluate_attendance

CANCEL_WINDOW_SECS = 190
MIN_PUNCH_OUT_FREEZE_SECS = 180


def serialize_shift(s: ShiftPunch) -> dict:
    duty_hrs = None
    if hasattr(s, "driver") and s.driver_id:
        if getattr(s.driver, "default_duty_hours", None) is not None:
            duty_hrs = float(s.driver.default_duty_hours)
        elif getattr(s.driver, "ride_category_id", None) and getattr(s.driver.ride_category, "shift_hours", None) is not None:
            duty_hrs = float(s.driver.ride_category.shift_hours)
    return {
        "id": s.id,
        "driver_id": s.driver_id,
        "driver_name": s.driver.name if hasattr(s, "driver") and s.driver_id else None,
        "driver_mobile": s.driver.mobile if hasattr(s, "driver") and s.driver_id else None,
        "driver_duty_hours": duty_hrs,
        "branch_id": s.branch_id,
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
        driver = request.user.driver_profile
        now_utc = datetime.now(dt_timezone.utc)
        auto_closed = _auto_close_stale_for_driver(driver, now_utc)
        today = ist_today()

        shifts = list(
            ShiftPunch.objects.select_related("driver", "driver__branch", "driver__ride_category")
            .filter(driver=driver, business_date=today)
            .exclude(status=ShiftStatus.CANCELLED)
            .order_by("shift_no")
        )
        open_shift = next((s for s in shifts if s.status == ShiftStatus.OPEN), None)
        if open_shift is None:
            open_shift = (
                ShiftPunch.objects.select_related("driver", "driver__branch", "driver__ride_category")
                .filter(driver=driver, status=ShiftStatus.OPEN)
                .order_by("-punch_in_at")
                .first()
            )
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
            "shifts": [serialize_shift(s) for s in shifts],
            "has_open_shift": open_shift is not None,
            "current_open_shift": serialize_shift(open_shift) if open_shift else None,
            "can_punch_in": len(shifts) == 0 and open_shift is None,
            "can_cancel": can_cancel,
            "cancel_seconds_remaining": cancel_secs,
            "reporting_from": driver.reporting_from or cfg.get("default_shift_start"),
            "reporting_to": driver.reporting_to or cfg.get("default_shift_end"),
            "duty_hours": float(cfg.get("default_duty_hours") or 9.0),
            "auto_closed_notice": "Previous shift was auto-closed." if auto_closed else None,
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

        if req_id:
            cached_id = cache.get(f"idem:{req_id}")
            if cached_id:
                existing = ShiftPunch.objects.filter(id=cached_id).first()
                if existing:
                    return Response({"detail": "Already punched in.", "shift": serialize_shift(existing)})

        with transaction.atomic():
            driver = Driver.objects.select_for_update(of=("self",)).select_related("branch", "ride_category").get(user=request.user)
            relevant_shifts = list(
                ShiftPunch.objects.filter(
                    Q(driver=driver, status=ShiftStatus.OPEN) | Q(driver=driver, business_date=today)
                )
                .exclude(status=ShiftStatus.CANCELLED)
                .order_by("-punch_in_at")
            )
            for s in relevant_shifts:
                if s.status == ShiftStatus.OPEN:
                    s.driver = driver
                    auto_close_shift_if_stale(s, now_utc=now_utc)

            if any(s.status == ShiftStatus.OPEN for s in relevant_shifts):
                return Response({"detail": "You already have an open shift."}, status=status.HTTP_409_CONFLICT)

            if any(s.business_date == today for s in relevant_shifts):
                return Response({"detail": "Maximum 1 shift per day already completed."}, status=status.HTTP_409_CONFLICT)

            chosen_cat = driver.ride_category.name if driver.ride_category_id else None
            if cat_name and (not chosen_cat or cat_name.lower() != chosen_cat.lower()):
                cat_qs = RideCategory.objects.filter(name__iexact=cat_name, is_active=True)
                if driver.branch_id:
                    cat_qs = cat_qs.filter(branch_id=driver.branch_id)
                matched_cat = cat_qs.first()
                if matched_cat:
                    chosen_cat = matched_cat.name

            in_flagged = bool(is_mocked or (acc is not None and float(acc) > settings.GPS_ACCURACY_LIMIT_M))
            existing_cancelled = (
                ShiftPunch.objects.select_for_update()
                .filter(driver=driver, business_date=today, shift_no=1, status=ShiftStatus.CANCELLED)
                .first()
            )
            next_version = (existing_cancelled.version + 1) if existing_cancelled else 1
            shift, _ = ShiftPunch.objects.update_or_create(
                driver=driver,
                business_date=today,
                shift_no=1,
                defaults={
                    "branch_id": driver.branch_id,
                    "punch_in_at": now_utc,
                    "punch_out_at": None,
                    "in_lat": lat,
                    "in_lng": lng,
                    "in_accuracy_m": acc,
                    "in_is_mocked": is_mocked,
                    "in_flagged": in_flagged,
                    "out_lat": None,
                    "out_lng": None,
                    "out_accuracy_m": None,
                    "out_is_mocked": False,
                    "out_flagged": False,
                    "status": ShiftStatus.OPEN,
                    "category": chosen_cat,
                    "version": next_version,
                },
            )
            emit_outbox_event("SHIFT", shift.id, "PUNCH_IN", {"driver_id": driver.id, "branch_id": driver.branch_id})
            if req_id:
                cache.set(f"idem:{req_id}", shift.id, timeout=86400)
            transaction.on_commit(lambda d=driver, dt=today: enqueue_evaluate_attendance(d, dt))

        return Response({"detail": "Punched in successfully.", "shift": serialize_shift(shift)})


class DriverPunchOutView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        req_id = (request.data.get("client_request_id") or request.headers.get("X-Request-ID") or "").strip()[:36] or None
        lat = request.data.get("latitude")
        lng = request.data.get("longitude")
        acc = request.data.get("accuracy_m")
        is_mocked = bool(request.data.get("is_mocked", False))
        now_utc = datetime.now(dt_timezone.utc)

        if req_id:
            cached_id = cache.get(f"idem:{req_id}")
            if cached_id:
                existing = ShiftPunch.objects.filter(id=cached_id, status=ShiftStatus.CLOSED).first()
                if existing:
                    return Response({"detail": "Already punched out.", "shift": serialize_shift(existing)})

        with transaction.atomic():
            driver = Driver.objects.select_for_update(of=("self",)).select_related("branch", "ride_category").get(user=request.user)
            shift = ShiftPunch.objects.select_for_update().filter(driver=driver, status=ShiftStatus.OPEN).order_by("-punch_in_at").first()
            if not shift:
                return Response({"detail": "No open shift to punch out from."}, status=status.HTTP_404_NOT_FOUND)

            pin = shift.punch_in_at if shift.punch_in_at.tzinfo else shift.punch_in_at.replace(tzinfo=dt_timezone.utc)
            if (now_utc - pin).total_seconds() < MIN_PUNCH_OUT_FREEZE_SECS:
                return Response({"detail": "Cannot punch out within 3 minutes of punch-in."}, status=status.HTTP_400_BAD_REQUEST)

            out_flagged = bool(is_mocked or (acc is not None and float(acc) > settings.GPS_ACCURACY_LIMIT_M))
            shift.punch_out_at = now_utc
            shift.out_lat = lat
            shift.out_lng = lng
            shift.out_accuracy_m = acc
            shift.out_is_mocked = is_mocked
            shift.out_flagged = out_flagged
            shift.status = ShiftStatus.CLOSED
            shift.version += 1
            shift.save()
            emit_outbox_event(
                "SHIFT",
                shift.id,
                "PUNCH_OUT",
                {"driver_id": driver.id, "branch_id": driver.branch_id, "business_date": shift.business_date.isoformat()},
            )
            if req_id:
                cache.set(f"idem:{req_id}", shift.id, timeout=86400)
            bdate = shift.business_date
            transaction.on_commit(lambda d=driver, dt=bdate: enqueue_evaluate_attendance(d, dt))

        return Response({"detail": "Punched out successfully.", "shift": serialize_shift(shift)})


class DriverCancelPunchView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        now_utc = datetime.now(dt_timezone.utc)
        with transaction.atomic():
            driver = request.user.driver_profile
            shift = ShiftPunch.objects.select_for_update().filter(driver=driver, status=ShiftStatus.OPEN).order_by("-punch_in_at").first()
            if not shift:
                return Response({"detail": "No open shift to cancel."}, status=status.HTTP_404_NOT_FOUND)
            pin = shift.punch_in_at if shift.punch_in_at.tzinfo else shift.punch_in_at.replace(tzinfo=dt_timezone.utc)
            if (now_utc - pin).total_seconds() > CANCEL_WINDOW_SECS:
                return Response({"detail": "Cancel window (190s) has expired."}, status=status.HTTP_400_BAD_REQUEST)
            shift.status = ShiftStatus.CANCELLED
            shift.version += 1
            shift.save(update_fields=["status", "version"])
            emit_outbox_event(
                "SHIFT",
                shift.id,
                "PUNCH_CANCELLED",
                {
                    "driver_id": driver.id,
                    "business_date": shift.business_date.isoformat(),
                    "reason": (request.data.get("reason") or "Cancelled by driver").strip()[:255],
                },
            )
            bdate = shift.business_date
            transaction.on_commit(lambda d=driver, dt=bdate: enqueue_evaluate_attendance(d, dt))
        return Response({"detail": "Punch cancelled."})


class DriverShiftHistoryView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def get(self, request):
        driver = request.user.driver_profile
        from_date = parse_iso_date(request.query_params.get("from_date"), "from_date")
        to_date = parse_iso_date(request.query_params.get("to_date"), "to_date")
        limit = min(100, max(1, int(request.query_params.get("limit", 30))))
        qs = ShiftPunch.objects.filter(driver=driver).exclude(status=ShiftStatus.CANCELLED).order_by("-business_date", "-shift_no")
        if from_date:
            qs = qs.filter(business_date__gte=from_date)
        if to_date:
            qs = qs.filter(business_date__lte=to_date)
        return Response([serialize_shift(s) for s in qs[:limit]])

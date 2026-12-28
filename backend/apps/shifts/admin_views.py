from datetime import datetime, timezone as dt_timezone
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed
from apps.chauffeur_management.attendance.rulebook import evaluate_driver_day_attendance
from apps.audit.models import AuditLog
from apps.core.outbox import emit_outbox_event
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_pagination
from apps.drivers.models import Driver
from apps.shifts.driver_views import serialize_shift
from apps.shifts.models import ShiftPunch, ShiftStatus
from apps.shifts.services import auto_close_stale_shifts


class AdminAutoCloseStaleView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not has_perm(request.user, "edit_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        allowed = get_allowed_branches(request.user)
        closed = auto_close_stale_shifts(branch_ids=allowed)
        return Response({"auto_closed": closed})


class AdminShiftsListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = ShiftPunch.objects.select_related("driver", "driver__branch", "driver__ride_category").exclude(status=ShiftStatus.CANCELLED)
        qs = apply_branch_and_category_scope(
            qs,
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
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
            qs = qs.filter(Q(driver__name__icontains=search) | Q(driver__mobile__icontains=search))
        status_val = request.query_params.get("status")
        if status_val:
            qs = qs.filter(status=status_val)

        total = qs.count()
        page, limit, offset = parse_pagination(request, default_limit=50, max_limit=500)
        items = [serialize_shift(s) for s in qs.order_by("-business_date", "-punch_in_at")[offset : offset + limit]]
        return Response({"total": total, "page": page, "limit": limit, "items": items})

    def post(self, request):
        if not has_perm(request.user, "edit_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.data.get("driver_id")
        business_date = parse_iso_date(request.data.get("business_date"), "business_date")
        if not driver_id or not business_date:
            return Response({"detail": "driver_id and business_date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.filter(id=int(driver_id)).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_403_FORBIDDEN)

        pin = datetime.fromisoformat(str(request.data["punch_in_at"]).replace("Z", "+00:00"))
        pout = datetime.fromisoformat(str(request.data["punch_out_at"]).replace("Z", "+00:00")) if request.data.get("punch_out_at") else None
        shift_no = 1
        if ShiftPunch.objects.filter(driver=driver, business_date=business_date, shift_no=shift_no).exclude(status=ShiftStatus.CANCELLED).exists():
            return Response({"detail": "Shift already exists for this date."}, status=status.HTTP_409_CONFLICT)

        with transaction.atomic():
            existing_cancelled = (
                ShiftPunch.objects.select_for_update()
                .filter(driver=driver, business_date=business_date, shift_no=shift_no, status=ShiftStatus.CANCELLED)
                .first()
            )
            next_version = (existing_cancelled.version + 1) if existing_cancelled else 1
            shift, _ = ShiftPunch.objects.update_or_create(
                driver=driver,
                business_date=business_date,
                shift_no=shift_no,
                defaults={
                    "branch_id": driver.branch_id,
                    "punch_in_at": pin,
                    "punch_out_at": pout,
                    "in_lat": None,
                    "in_lng": None,
                    "in_accuracy_m": None,
                    "in_is_mocked": False,
                    "in_flagged": False,
                    "out_lat": None,
                    "out_lng": None,
                    "out_accuracy_m": None,
                    "out_is_mocked": False,
                    "out_flagged": False,
                    "status": ShiftStatus.ADJUSTED if pout else ShiftStatus.OPEN,
                    "category": request.data.get("category") or (driver.ride_category.name if driver.ride_category_id else None),
                    "version": next_version,
                },
            )
            emit_outbox_event(
                "SHIFT",
                shift.id,
                "SHIFT_ADJUSTED",
                {"driver_id": driver.id, "business_date": business_date.isoformat(), "action": "manual_create", "admin_id": request.user.id, "reason": request.data.get("reason", "Manual shift added")},
            )
        evaluate_driver_day_attendance(driver, business_date, punch_changed=True)
        return Response(serialize_shift(shift), status=status.HTTP_201_CREATED)


class AdminShiftDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, shift_id: int):
        if not has_perm(request.user, "edit_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        shift = ShiftPunch.objects.select_related("driver").filter(id=shift_id).first()
        if not shift or not is_branch_allowed(request.user, shift.driver.branch_id):
            return Response({"detail": "Shift not found."}, status=status.HTTP_404_NOT_FOUND)

        expected_version = request.data.get("version")
        if expected_version is not None and int(expected_version) != shift.version:
            return Response({"detail": "Shift was modified concurrently. Please refresh."}, status=status.HTTP_409_CONFLICT)

        old_vals = {"punch_in_at": shift.punch_in_at.isoformat(), "punch_out_at": shift.punch_out_at.isoformat() if shift.punch_out_at else None, "status": shift.status}
        updates = {"version": shift.version + 1}
        if "punch_in_at" in request.data and request.data["punch_in_at"]:
            updates["punch_in_at"] = datetime.fromisoformat(str(request.data["punch_in_at"]).replace("Z", "+00:00"))
        if "punch_out_at" in request.data:
            updates["punch_out_at"] = datetime.fromisoformat(str(request.data["punch_out_at"]).replace("Z", "+00:00")) if request.data["punch_out_at"] else None
        if "status" in request.data:
            updates["status"] = request.data["status"]
        elif updates.get("punch_out_at") is not None:
            updates["status"] = ShiftStatus.ADJUSTED

        with transaction.atomic():
            updated = ShiftPunch.objects.filter(id=shift.id, version=shift.version).update(**updates)
            if updated == 0:
                return Response({"detail": "Shift was modified concurrently."}, status=status.HTTP_409_CONFLICT)
            shift.refresh_from_db()
            emit_outbox_event(
                "SHIFT",
                shift.id,
                "SHIFT_ADJUSTED",
                {
                    "driver_id": shift.driver_id,
                    "business_date": shift.business_date.isoformat(),
                    "action": "shift_adjusted",
                    "admin_id": request.user.id,
                    "reason": request.data.get("reason", "Admin correction"),
                    "old_values": old_vals,
                },
            )
            AuditLog.objects.create(admin=request.user, action="shift_adjusted", target_type="shift", target_id=shift.id, details=old_vals)

        evaluate_driver_day_attendance(shift.driver, shift.business_date, punch_changed=True)
        return Response(serialize_shift(shift))

    def delete(self, request, shift_id: int):
        if not has_perm(request.user, "edit_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        shift = ShiftPunch.objects.select_related("driver").filter(id=shift_id).first()
        if not shift or not is_branch_allowed(request.user, shift.driver.branch_id):
            return Response({"detail": "Shift not found."}, status=status.HTTP_404_NOT_FOUND)
        shift.status = ShiftStatus.CANCELLED
        shift.version += 1
        shift.save(update_fields=["status", "version"])
        emit_outbox_event(
            "SHIFT",
            shift.id,
            "PUNCH_CANCELLED",
            {"driver_id": shift.driver_id, "business_date": shift.business_date.isoformat(), "action": "admin_cancel", "admin_id": request.user.id},
        )
        evaluate_driver_day_attendance(shift.driver, shift.business_date, punch_changed=True)
        return Response({"detail": "Shift cancelled."})

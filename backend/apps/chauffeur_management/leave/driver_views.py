from decimal import Decimal
from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import DriverJWTAuthentication
from apps.chauffeur_management.leave.models import DriverLeave, LeaveDurationType, LeaveStatus
from apps.core.scoping import parse_iso_date
from apps.drivers.models import Driver


def _normalize_duration_type(raw: str | None) -> str:
    val = (raw or "full_day").strip().lower().replace(" ", "_")
    if val in (LeaveDurationType.FULL_DAY, LeaveDurationType.FIRST_HALF, LeaveDurationType.SECOND_HALF):
        return val
    return LeaveDurationType.FULL_DAY


def _normalize_leave_type(raw: str | None) -> str:
    val = (raw or "").strip()
    upper = val.upper()
    if upper in ("CL", "CASUAL LEAVE"):
        return "CL"
    if upper in ("SL", "SICK LEAVE"):
        return "SL"
    if upper in ("EL", "EARNED LEAVE"):
        return "EL"
    return val[:50] if val else "CL"


def _serialize_driver_leave(leave: DriverLeave) -> dict:
    approver_name = ""
    if leave.approved_by_id:
        prof = getattr(leave.approved_by, "admin_profile", None)
        approver_name = (
            (prof.name if prof and prof.name else "").strip()
            or (leave.approved_by.username or "")
        )
    return {
        "id": leave.id,
        "leave_type": leave.leave_type,
        "from_date": leave.from_date.isoformat(),
        "to_date": leave.to_date.isoformat(),
        "days": float(leave.days),
        "duration_type": leave.duration_type,
        "status": leave.status,
        "reason": leave.reason or "",
        "approved_by_name": approver_name,
        "created_at": leave.created_at.isoformat() if leave.created_at else None,
    }


class DriverLeaveListCreateView(APIView):
    """GET/POST /v1/driver/leaves — driver self-service leave list and request submission."""

    authentication_classes = [DriverJWTAuthentication]

    def get(self, request):
        driver = request.user.driver_profile
        qs = DriverLeave.objects.select_related("approved_by", "approved_by__admin_profile").filter(driver=driver)
        status_filter = (request.query_params.get("status") or "").strip().lower()
        if status_filter and status_filter != "all":
            qs = qs.filter(status=status_filter)
        qs = qs.order_by("-created_at", "-id")
        return Response([_serialize_driver_leave(item) for item in qs])

    def post(self, request):
        driver = request.user.driver_profile
        raw_type = (request.data.get("leave_type") or "").strip()
        if not raw_type:
            return Response({"detail": "Leave type is required."}, status=status.HTTP_400_BAD_REQUEST)

        reason = (request.data.get("reason") or "").strip()
        if not reason:
            return Response({"detail": "Reason is required."}, status=status.HTTP_400_BAD_REQUEST)

        from_date = parse_iso_date(request.data.get("from_date"))
        to_date = parse_iso_date(request.data.get("to_date")) or from_date
        if not from_date or not to_date:
            return Response({"detail": "Valid from_date and to_date (YYYY-MM-DD) are required."}, status=status.HTTP_400_BAD_REQUEST)
        if to_date < from_date:
            return Response({"detail": "to_date cannot be before from_date."}, status=status.HTTP_400_BAD_REQUEST)

        duration_type = _normalize_duration_type(request.data.get("duration_type"))
        if duration_type != LeaveDurationType.FULL_DAY:
            to_date = from_date
            days = Decimal("0.5")
        else:
            days = Decimal(str((to_date - from_date).days + 1))

        leave_type = _normalize_leave_type(raw_type)

        with transaction.atomic():
            overlap = DriverLeave.objects.filter(
                driver=driver,
                from_date__lte=to_date,
                to_date__gte=from_date,
            ).exclude(status=LeaveStatus.REJECTED).exists()
            if overlap:
                return Response(
                    {"detail": "You already have a leave request covering these dates."},
                    status=status.HTTP_409_CONFLICT,
                )

            leave = DriverLeave.objects.create(
                driver=driver,
                leave_type=leave_type,
                from_date=from_date,
                to_date=to_date,
                days=days,
                duration_type=duration_type,
                status=LeaveStatus.PENDING,
                reason=reason[:255],
                created_by=request.user,
            )

        return Response(_serialize_driver_leave(leave), status=status.HTTP_201_CREATED)

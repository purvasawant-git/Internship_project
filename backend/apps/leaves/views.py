from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed
from apps.attendance.rulebook import ist_today
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_month_param
from apps.drivers.models import Driver
from apps.leaves.models import DriverLeave, LeaveDurationType, LeaveStatus


def _serialize_leave(l: DriverLeave) -> dict:
    return {
        "id": l.id,
        "driver_id": l.driver_id,
        "driver_name": l.driver.name,
        "branch_name": l.driver.branch.name if l.driver.branch_id else "",
        "leave_type": l.leave_type,
        "from_date": l.from_date.isoformat(),
        "to_date": l.to_date.isoformat(),
        "days": float(l.days),
        "duration_type": l.duration_type,
        "status": l.status,
        "reason": l.reason or "",
    }


class LeaveCalendarView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        _, _, start_date, end_date = parse_month_param(request.query_params.get("month"), ist_today())
        qs = apply_branch_and_category_scope(
            DriverLeave.objects.select_related("driver", "driver__branch", "driver__ride_category").filter(
                from_date__lte=end_date,
                to_date__gte=start_date,
            ),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        ).order_by("from_date", "driver__name")
        return Response([_serialize_leave(l) for l in qs])


class EmployeeLeaveSummaryView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        records = list(DriverLeave.objects.filter(driver=driver).order_by("-from_date"))
        by_type: dict[str, float] = {}
        for r in records:
            if r.status in (LeaveStatus.APPROVED, LeaveStatus.AVAILED):
                by_type[r.leave_type] = by_type.get(r.leave_type, 0.0) + float(r.days)

        return Response({
            "driver": {
                "id": driver.id,
                "name": driver.name,
                "employeeNo": str(driver.id),
                "branch": driver.branch.name if driver.branch_id else "",
                "category": driver.ride_category.name if driver.ride_category_id else "",
            },
            "availed_by_type": by_type,
            "transactions": [_serialize_leave(r) for r in records],
        })


class LeaveGrantBatchView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not has_perm(request.user, "approve_leave"):
            return Response({"detail": "Only Super Admin and Branch Admin can grant/approve leaves."}, status=status.HTTP_403_FORBIDDEN)
        driver_ids = request.data.get("driver_ids") or []
        from_date = parse_iso_date(request.data.get("from_date"), "from_date")
        to_date = parse_iso_date(request.data.get("to_date"), "to_date") or from_date
        if not driver_ids or not from_date or to_date < from_date:
            return Response({"detail": "Valid driver_ids and date range are required."}, status=status.HTTP_400_BAD_REQUEST)

        leave_type = request.data.get("leave_type", "CL")
        duration_type = request.data.get("duration_type", LeaveDurationType.FULL_DAY)
        days_val = Decimal("0.5") if duration_type != LeaveDurationType.FULL_DAY and from_date == to_date else Decimal(str((to_date - from_date).days + 1))
        reason = (request.data.get("reason") or "Admin granted leave").strip()

        created = []
        with transaction.atomic():
            for did in driver_ids:
                drv = Driver.objects.filter(id=int(did)).first()
                if not drv or not is_branch_allowed(request.user, drv.branch_id):
                    return Response({"detail": f"Driver {did} not permitted."}, status=status.HTTP_403_FORBIDDEN)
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
        return Response({"granted_records": len(created), "ids": created}, status=status.HTTP_201_CREATED)


class AdminLeaveListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_leave"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = DriverLeave.objects.select_related("driver", "driver__branch").order_by("-from_date")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(driver__branch_id__in=allowed)
        return Response([_serialize_leave(l) for l in qs])

    def post(self, request):
        if not has_perm(request.user, "approve_leave"):
            return Response({"detail": "Only Super Admin and Branch Admin can approve leaves."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.filter(id=int(request.data["driver_id"])).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_403_FORBIDDEN)
        from_date = parse_iso_date(request.data.get("from_date") or request.data.get("date"), "from_date")
        to_date = parse_iso_date(request.data.get("to_date"), "to_date") or from_date
        if not from_date or to_date < from_date:
            return Response({"detail": "Invalid leave date range."}, status=status.HTTP_400_BAD_REQUEST)
        duration_type = request.data.get("duration_type", LeaveDurationType.FULL_DAY)
        days_val = Decimal("0.5") if duration_type != LeaveDurationType.FULL_DAY and from_date == to_date else Decimal(str((to_date - from_date).days + 1))

        leave = DriverLeave.objects.create(
            driver=driver,
            leave_type=request.data.get("leave_type", "CL"),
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
        return Response(_serialize_leave(leave), status=status.HTTP_201_CREATED)

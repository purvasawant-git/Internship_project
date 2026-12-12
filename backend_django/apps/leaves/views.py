from datetime import date, timedelta
from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.models import AdminRole
from apps.accounts.rbac import RBACPermission, can, is_branch_allowed
from apps.attendance.models import DriverLeave, HolidayList
from apps.attendance.rulebook import ist_today
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_month_param
from apps.drivers.models import Driver


class LeaveCalendarView(APIView):
    """GET /v1/admin/leaves/calendar — monthly driver leaves for Leave Calendar tab."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        _, _, start_date, end_date = parse_month_param(request.query_params.get("month"), ist_today())
        qs = apply_branch_and_category_scope(
            DriverLeave.objects.select_related("driver", "driver__branch", "driver__category").filter(
                date__range=(start_date, end_date)
            ),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        ).order_by("date", "driver__name")

        return Response([
            {
                "id": l.id,
                "driver_id": l.driver_id,
                "driver_name": l.driver.name,
                "emp_code": l.driver.emp_code,
                "branch_name": l.driver.branch.name if l.driver.branch_id else "",
                "date": l.date.isoformat(),
                "leave_type": l.leave_type,
                "status": l.status,
                "reason": l.reason,
            }
            for l in qs
        ])


class EmployeeLeaveSummaryView(APIView):
    """GET /v1/admin/leaves/employee/<driver_id> — leave overview & transactions for Employee Leave tab."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not can(request.user, "view", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("branch", "category").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        records = list(DriverLeave.objects.filter(driver=driver).order_by("-date"))
        by_type: dict[str, int] = {}
        for r in records:
            if r.status == "approved":
                by_type[r.leave_type] = by_type.get(r.leave_type, 0) + 1

        return Response({
            "driver": {
                "id": driver.id,
                "name": driver.name,
                "employeeNo": driver.emp_code or str(driver.id),
                "branch": driver.branch.name if driver.branch_id else "",
                "category": driver.category.name if driver.category_id else (driver.ride_category or ""),
            },
            "availed_by_type": by_type,
            "transactions": [
                {
                    "id": r.id,
                    "date": r.date.isoformat(),
                    "leave_type": r.leave_type,
                    "status": r.status,
                    "reason": r.reason or "",
                }
                for r in records
            ],
        })


class LeaveGrantBatchView(APIView):
    """POST /v1/admin/leaves/grant — grant leave across date range for selected drivers."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_ids = request.data.get("driver_ids") or []
        from_date = parse_iso_date(request.data.get("from_date"), "from_date")
        to_date = parse_iso_date(request.data.get("to_date"), "to_date") or from_date
        if not driver_ids or not from_date or to_date < from_date:
            return Response({"detail": "Valid driver_ids and date range are required."}, status=status.HTTP_400_BAD_REQUEST)

        leave_type = request.data.get("leave_type", "casual")
        reason = (request.data.get("reason") or "Admin granted leave").strip()
        created_count = 0

        with transaction.atomic():
            for did in driver_ids:
                drv = Driver.objects.filter(id=int(did)).first()
                if not drv or not is_branch_allowed(request.user, drv.branch_id):
                    return Response({"detail": f"Driver {did} not permitted."}, status=status.HTTP_403_FORBIDDEN)
                cur = from_date
                while cur <= to_date:
                    DriverLeave.objects.update_or_create(
                        driver=drv,
                        date=cur,
                        defaults={"leave_type": leave_type, "status": "approved", "reason": reason, "approved_by": request.user},
                    )
                    created_count += 1
                    cur += timedelta(days=1)

        return Response({"granted_days": created_count}, status=status.HTTP_201_CREATED)


class HolidayDetailView(APIView):
    """DELETE /v1/admin/holidays/<holiday_id> — remove a holiday."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def delete(self, request, holiday_id: int):
        if not can(request.user, "edit", "attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        h = HolidayList.objects.filter(id=holiday_id).first()
        if not h:
            return Response({"detail": "Holiday not found."}, status=status.HTTP_404_NOT_FOUND)
        if h.branch_id is None and request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Only Super Admin can delete global holidays."}, status=status.HTTP_403_FORBIDDEN)
        if h.branch_id is not None and not is_branch_allowed(request.user, h.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        h.delete()
        return Response({"detail": "Holiday deleted."})

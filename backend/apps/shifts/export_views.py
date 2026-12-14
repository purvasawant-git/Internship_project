import csv
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date
from apps.shifts.models import ShiftPunch, ShiftStatus


class AdminShiftsCsvExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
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
        date_to = parse_iso_date(request.query_params.get("date_to"), "date_to")
        if date_from:
            qs = qs.filter(business_date__gte=date_from)
        if date_to:
            qs = qs.filter(business_date__lte=date_to)

        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="attendance_shifts.csv"'
        writer = csv.writer(resp)
        writer.writerow(["Shift ID", "Driver", "Mobile", "Branch", "Date", "Shift No", "Punch In", "Punch Out", "Status", "Category"])
        for s in qs.order_by("-business_date", "-punch_in_at"):
            writer.writerow([
                s.id, s.driver.name, s.driver.mobile,
                s.driver.branch.name if s.driver.branch_id else "",
                s.business_date.isoformat(), s.shift_no,
                s.punch_in_at.isoformat() if s.punch_in_at else "",
                s.punch_out_at.isoformat() if s.punch_out_at else "",
                s.status, s.category or "",
            ])
        return resp

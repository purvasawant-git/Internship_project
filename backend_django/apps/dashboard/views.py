from django.db.models import Count
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, can
from apps.attendance.models import AttendanceMaster, DriverLeave
from apps.attendance.rulebook import ist_today
from apps.core.scoping import apply_branch_and_category_scope
from apps.drivers.models import Driver
from apps.payroll.models import PayrollRun


class AnalyticsDashboardView(APIView):
    """GET /v1/admin/dashboard/analytics — live aggregated metrics for Dashboard -> Overview."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "operations"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        branch_id = request.query_params.get("branch_id")
        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "category").filter(is_active=True),
            request.user,
            requested_branch_id=branch_id,
        )

        dept_counts = list(
            drv_qs.values("category__name")
            .annotate(count=Count("id"))
            .order_by("-count")[:10]
        )

        today = ist_today()
        att_today = apply_branch_and_category_scope(
            AttendanceMaster.objects.filter(date=today),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__category_id",
            requested_branch_id=branch_id,
        )
        att_summary = {
            row["status"]: row["c"]
            for row in att_today.values("status").annotate(c=Count("id"))
        }

        leave_qs = apply_branch_and_category_scope(
            DriverLeave.objects.select_related("driver", "driver__branch").filter(status="approved"),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__category_id",
            requested_branch_id=branch_id,
        )
        top_leave_takers = [
            {
                "driver_id": r["driver_id"],
                "name": r["driver__name"],
                "empCode": r["driver__emp_code"] or str(r["driver_id"]),
                "branch": r["driver__branch__name"] or "",
                "days": r["days"],
            }
            for r in leave_qs.values("driver_id", "driver__name", "driver__emp_code", "driver__branch__name")
            .annotate(days=Count("id"))
            .order_by("-days")[:5]
        ]

        payroll_qs = apply_branch_and_category_scope(
            PayrollRun.objects.all(),
            request.user,
            branch_field="branch_id",
            category_field=None,
            requested_branch_id=branch_id,
            allow_null_branch=True,
        ).order_by("-month")[:6]
        last_6_months_ctc = [
            {
                "month": r.month.strftime("%b %Y"),
                "ctc": float(r.total_gross),
                "net": float(r.total_net),
                "status": r.status,
            }
            for r in reversed(list(payroll_qs))
        ]

        return Response({
            "active_drivers": drv_qs.count(),
            "today_attendance": att_summary,
            "dept_count_data": [
                {"dept": d["category__name"] or "Unassigned", "count": d["count"]}
                for d in dept_counts
            ],
            "top_leave_takers": top_leave_takers,
            "last_6_months_ctc": last_6_months_ctc,
        })

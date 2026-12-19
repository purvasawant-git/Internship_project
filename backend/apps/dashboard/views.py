from django.db.models import Count, Q, Sum
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm
from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.chauffeur_management.attendance.rulebook import ist_today
from apps.core.scoping import apply_branch_and_category_scope
from apps.drivers.models import Driver
from apps.chauffeur_management.leave.models import DriverLeave
from apps.payroll_processing.models import PayrollRun
from apps.shifts.models import ShiftPunch, ShiftStatus
from apps.shifts.views import _serialize_shift


class AnalyticsDashboardView(APIView):
    """GET /v1/admin/dashboard/analytics — live aggregated metrics for Dashboard -> Overview."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        branch_id = request.query_params.get("branch_id")
        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category").filter(is_active=True),
            request.user,
            category_field="ride_category_id",
            requested_branch_id=branch_id,
        )

        dept_counts = list(
            drv_qs.values("ride_category__name")
            .annotate(count=Count("id"))
            .order_by("-count")[:10]
        )

        today = ist_today()
        att_today = apply_branch_and_category_scope(
            AttendanceMaster.objects.filter(date=today),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=branch_id,
        )
        att_summary = {
            row["status"]: row["c"]
            for row in att_today.values("status").annotate(c=Count("id"))
        }

        leave_qs = apply_branch_and_category_scope(
            DriverLeave.objects.select_related("driver", "driver__branch").filter(status__in=["approved", "availed"]),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=branch_id,
        )
        top_leave_takers = [
            {
                "driver_id": r["driver_id"],
                "name": r["driver__name"],
                "empCode": str(r["driver_id"]),
                "branch": r["driver__branch__name"] or "",
                "days": float(r["days"] or 0),
            }
            for r in leave_qs.values("driver_id", "driver__name", "driver__branch__name")
            .annotate(days=Sum("days"))
            .order_by("-days")[:5]
        ]

        payroll_qs = apply_branch_and_category_scope(
            PayrollRun.objects.all(),
            request.user,
            branch_field="branch_id",
            category_field=None,
            requested_branch_id=branch_id,
            allow_null_branch=True,
        ).order_by("-pay_month")[:6]
        last_6_months_ctc = [
            {
                "month": f"{r.pay_month // 100}-{r.pay_month % 100:02d}",
                "ctc": float(r.total_gross),
                "net": float(r.total_net_pay),
                "status": r.status,
            }
            for r in reversed(list(payroll_qs))
        ]

        return Response({
            "active_drivers": drv_qs.count(),
            "today_attendance": att_summary,
            "dept_count_data": [
                {"dept": d["ride_category__name"] or "Unassigned", "count": d["count"]}
                for d in dept_counts
            ],
            "top_leave_takers": top_leave_takers,
            "last_6_months_ctc": last_6_months_ctc,
        })


class AdminDashboardSummaryView(APIView):
    """GET /v1/admin/dashboard/summary — daily operational counts."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_shifts"):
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
    """GET /v1/admin/dashboard/on-duty — currently open shifts."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_shifts"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = ShiftPunch.objects.select_related("driver", "driver__branch").filter(status=ShiftStatus.OPEN).order_by("-punch_in_at")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(driver__branch_id__in=allowed)
        return Response([_serialize_shift(s) for s in qs])

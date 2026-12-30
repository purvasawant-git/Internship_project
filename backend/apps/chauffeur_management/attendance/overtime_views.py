import csv
from datetime import timedelta
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm
from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.chauffeur_management.attendance.rulebook import REVIEW_FLAG_MASK, ist_today
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_month_param
from apps.payroll_inputs.services import get_effective_salary_packages_map


def _calc_ot_allowance(m: AttendanceMaster, pkg) -> tuple[float, float]:
    ot_rate = float(pkg.overtime_rate or 0) if pkg else 0.0
    calc_ot = round(float(m.overtime_hours or 0) * ot_rate, 2)
    extra_allow = float(m.allowance_amount or 0)
    return ot_rate, round(extra_allow + calc_ot, 2)


def _overtime_queryset(request):
    start_date = parse_iso_date(request.query_params.get("from_date"), "from_date")
    end_date = parse_iso_date(request.query_params.get("to_date"), "to_date")
    if not start_date or not end_date:
        month_param = request.query_params.get("month")
        if month_param:
            _, _, m_start, m_end = parse_month_param(month_param, ist_today())
            start_date = start_date or m_start
            end_date = end_date or m_end
        else:
            today = ist_today()
            start_date = start_date or (today - timedelta(days=30))
            end_date = end_date or today

    qs = apply_branch_and_category_scope(
        AttendanceMaster.objects.select_related("driver", "branch", "driver__ride_category")
        .filter(date__gte=start_date, date__lte=end_date)
        .filter(Q(overtime_hours__gt=0) | Q(status="overtime"))
        .exclude(status="review")
        .exclude(flag_resolution__in=["pending", "rejected"])
        .extra(where=[f"NOT (is_flagged = TRUE AND (flag_mask & {REVIEW_FLAG_MASK}) <> 0 AND COALESCE(flag_resolution, '') <> 'approved')"]),
        request.user,
        category_field="driver__ride_category_id",
        requested_branch_id=request.query_params.get("branch_id"),
    )
    search = (request.query_params.get("search") or "").strip()
    if search:
        qs = qs.filter(Q(driver__name__icontains=search) | Q(driver__mobile__icontains=search))
    return qs.order_by("-date", "driver__name"), start_date, end_date


from datetime import date as date_cls


class AdminOvertimeListView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs, start_date, end_date = _overtime_queryset(request)
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            page_size = min(200, max(1, int(request.query_params.get("page_size", 25))))
        except (TypeError, ValueError):
            page_size = 25

        total = qs.count()
        items = list(qs[(page - 1) * page_size : page * page_size])
        pkg_by_month: dict[tuple[int, int], dict] = {}
        for m in items:
            ym_key = (m.date.year, m.date.month)
            if ym_key not in pkg_by_month:
                d_ids = [x.driver_id for x in items if (x.date.year, x.date.month) == ym_key]
                pkg_by_month[ym_key] = get_effective_salary_packages_map(d_ids, m.date.replace(day=1))

        serialized = []
        for m in items:
            pkg = pkg_by_month.get((m.date.year, m.date.month), {}).get(m.driver_id)
            ot_rate, total_allowance = _calc_ot_allowance(m, pkg)
            serialized.append({
                "id": m.id,
                "driver_id": m.driver_id,
                "driver_name": m.driver.name,
                "mobile": m.driver.mobile,
                "branch_id": m.branch_id,
                "branch_name": m.branch.name if m.branch_id else None,
                "ride_category": m.driver.ride_category.name if m.driver.ride_category_id else None,
                "date": m.date.isoformat(),
                "status": m.status,
                "duty_hours_worked": float(m.duty_hours_worked),
                "overtime_hours": float(m.overtime_hours),
                "overtime_rate": ot_rate,
                "allowance_amount": total_allowance,
            })

        return Response({
            "from_date": start_date.isoformat(),
            "to_date": end_date.isoformat(),
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": serialized,
        })


class AdminOvertimeExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs, _, _ = _overtime_queryset(request)
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="overtime.csv"'
        writer = csv.writer(resp)
        writer.writerow(["Driver ID", "Driver Name", "Mobile", "Branch", "Category", "Date", "Duty Hours", "Overtime Hours", "Allowance"])
        for m in qs:
            writer.writerow([
                m.driver_id,
                m.driver.name,
                m.driver.mobile,
                m.branch.name if m.branch_id else "",
                m.driver.ride_category.name if m.driver.ride_category_id else "",
                m.date.isoformat(),
                float(m.duty_hours_worked),
                float(m.overtime_hours),
                float(m.allowance_amount or 0),
            ])
        return resp

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.chauffeur_management.attendance.rulebook import ist_today
from apps.chauffeur_management.leave.models import DriverLeave
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus


class AdminWhoIsInView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target_date = parse_iso_date(request.query_params.get("date"), "date") or ist_today()
        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category").filter(is_active=True),
            request.user,
            category_field="ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        drivers = list(drv_qs.order_by("name")[:500])
        driver_ids = [d.id for d in drivers]
        punches = {
            s.driver_id: s
            for s in ShiftPunch.objects.filter(driver_id__in=driver_ids, business_date=target_date).exclude(status=ShiftStatus.CANCELLED)
        }
        att_map = {
            a.driver_id: a.status
            for a in AttendanceMaster.objects.filter(driver_id__in=driver_ids, date=target_date)
        }
        holidays = list(HolidayList.objects.filter(date=target_date).values("branch_id", "ride_category_id", "is_national"))
        leaves = set(
            DriverLeave.objects.filter(driver_id__in=driver_ids, from_date__lte=target_date, to_date__gte=target_date, status__in=["approved", "availed"])
            .values_list("driver_id", flat=True)
        )
        rows = []
        for d in drivers:
            s = punches.get(d.id)
            att_st = att_map.get(d.id)
            is_hol = target_date.weekday() == 6 or any(
                h["is_national"]
                or (h["branch_id"] is None and h["ride_category_id"] is None)
                or (h["branch_id"] == d.branch_id and h["ride_category_id"] in (None, d.ride_category_id))
                for h in holidays
            )
            if s and s.status == ShiftStatus.OPEN:
                state = "In"
            elif s:
                state = "Out"
            elif att_st == "holiday" or is_hol:
                state = "Holiday"
            elif d.id in leaves:
                state = "On Leave"
            else:
                state = "Absent"

            rep_from = d.reporting_from or ""
            rep_to = d.reporting_to or ""
            rows.append({
                "driver_id": d.id,
                "name": d.name,
                "mobile": d.mobile,
                "branch": d.branch.name if d.branch_id else "",
                "category": d.ride_category.name if d.ride_category_id else "",
                "shift_time": f"{rep_from} - {rep_to}" if (rep_from and rep_to) else "",
                "state": state,
                "punch_in_at": s.punch_in_at.isoformat() if s else None,
            })
        return Response({"date": target_date.isoformat(), "items": rows})

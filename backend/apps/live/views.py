from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm
from apps.chauffeur_management.attendance.rulebook import ist_today
from apps.core.scoping import apply_branch_and_category_scope
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus


class LiveDriversView(APIView):
    """GET /v1/admin/live/drivers — live status & latest GPS coordinates for Live List & Map tabs."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_live"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        branch_id = request.query_params.get("branch_id")
        search = (request.query_params.get("search") or "").strip()
        status_filter = (request.query_params.get("status") or "").strip()

        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category").filter(is_active=True),
            request.user,
            category_field="ride_category_id",
            requested_branch_id=branch_id,
        )
        if search:
            drv_qs = drv_qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))

        drivers = list(drv_qs.order_by("name")[:500])
        today = ist_today()
        shifts_today = (
            ShiftPunch.objects.filter(driver_id__in=[d.id for d in drivers], business_date=today)
            .exclude(status=ShiftStatus.CANCELLED)
            .order_by("driver_id", "-punch_in_at")
        )
        latest_by_driver = {}
        for s in shifts_today:
            if s.driver_id not in latest_by_driver:
                latest_by_driver[s.driver_id] = s

        items = []
        for d in drivers:
            s = latest_by_driver.get(d.id)
            live_status = "Online" if (s and s.status == ShiftStatus.OPEN) else "Offline"
            if status_filter and status_filter != "All Statuses" and live_status != status_filter:
                continue
            lat = float(s.out_lat or s.in_lat) if s and (s.out_lat or s.in_lat) else None
            lng = float(s.out_lng or s.in_lng) if s and (s.out_lng or s.in_lng) else None
            items.append({
                "id": str(d.id),
                "name": d.name,
                "mobile": d.mobile,
                "branch": d.branch.name if d.branch_id else "",
                "category": d.ride_category.name if d.ride_category_id else "",
                "status": live_status,
                "flagged": bool(s and (s.in_flagged or s.out_flagged)),
                "dateLabel": today.isoformat(),
                "shiftLabel": f"Shift #{s.shift_no}" if s else "No Shift",
                "punchIn": s.punch_in_at.isoformat() if s else None,
                "punchOut": s.punch_out_at.isoformat() if s and s.punch_out_at else None,
                "lat": lat,
                "lng": lng,
            })

        return Response({"total": len(items), "items": items})

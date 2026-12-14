import calendar
import csv
from datetime import date, datetime
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm, is_branch_allowed
from apps.attendance.models import AttendanceMaster, HolidayList
from apps.attendance.rulebook import evaluate_driver_day_attendance, ist_today
from apps.attendance.tasks import run_auto_marking_for_date_task
from apps.audit.models import AuditLog
from apps.core.outbox import emit_outbox_event
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date, parse_month_param
from apps.drivers.models import Driver
from apps.leaves.models import DriverLeave
from apps.shifts.models import ShiftPunch, ShiftStatus


def _serialize_master(m: AttendanceMaster) -> dict:
    return {
        "id": m.id,
        "driver_id": m.driver_id,
        "date": m.date.isoformat(),
        "status": m.status,
        "covered_by_leave": m.covered_by_leave,
        "worked_on_offday": m.worked_on_offday,
        "duty_hours_worked": float(m.duty_hours_worked),
        "overtime_hours": float(m.overtime_hours),
        "allowance_amount": float(m.allowance_amount or 0),
        "allowance_details": m.allowance_details or [],
        "is_flagged": m.is_flagged,
        "flag_mask": m.flag_mask,
        "auto_marked": m.auto_marked,
        "locked_by_override": m.locked_by_override,
        "note": m.note,
    }


class AdminAttendanceOverviewView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        year, month, start_date, end_date = parse_month_param(request.query_params.get("month"), ist_today())
        days_in_month = calendar.monthrange(year, month)[1]
        branch_id = request.query_params.get("branch_id")
        search = (request.query_params.get("search") or "").strip()

        drv_qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category").filter(is_active=True),
            request.user,
            category_field="ride_category_id",
            requested_branch_id=branch_id,
        )
        if search:
            drv_qs = drv_qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))
        drivers = list(drv_qs.order_by("name")[:500])
        driver_ids = [d.id for d in drivers]

        records = AttendanceMaster.objects.filter(driver_id__in=driver_ids, date__range=(start_date, end_date))
        by_driver: dict[int, dict[str, dict]] = {}
        for r in records:
            by_driver.setdefault(r.driver_id, {})[r.date.isoformat()] = _serialize_master(r)

        holidays = HolidayList.objects.filter(date__range=(start_date, end_date)).values("date", "name", "branch_id", "is_national")
        return Response({
            "month": f"{year}-{month:02d}",
            "days_in_month": days_in_month,
            "holidays": [{"date": h["date"].isoformat(), "name": h["name"], "branch_id": h["branch_id"], "is_national": h["is_national"]} for h in holidays],
            "drivers": [
                {
                    "id": d.id,
                    "name": d.name,
                    "mobile": d.mobile,
                    "branch_id": d.branch_id,
                    "branch_name": d.branch.name if d.branch_id else "",
                    "category": d.ride_category.name if d.ride_category_id else "",
                    "days": by_driver.get(d.id, {}),
                }
                for d in drivers
            ],
        })


class AdminAttendanceInspectView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.query_params.get("driver_id")
        target_date = parse_iso_date(request.query_params.get("date"), "date")
        if not driver_id or not target_date:
            return Response({"detail": "driver_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.select_related("branch", "ride_category").filter(id=int(driver_id)).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        master = AttendanceMaster.objects.filter(driver=driver, date=target_date).first()
        shifts = ShiftPunch.objects.filter(driver=driver, business_date=target_date).exclude(status=ShiftStatus.CANCELLED)
        return Response({
            "driver": {"id": driver.id, "name": driver.name, "mobile": driver.mobile},
            "date": target_date.isoformat(),
            "master": _serialize_master(master) if master else None,
            "shifts": [
                {
                    "id": s.id,
                    "punch_in_at": s.punch_in_at.isoformat(),
                    "punch_out_at": s.punch_out_at.isoformat() if s.punch_out_at else None,
                    "status": s.status,
                    "in_flagged": s.in_flagged,
                    "out_flagged": s.out_flagged,
                }
                for s in shifts
            ],
        })


class AdminAttendanceDayUpdateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver_id = request.data.get("driver_id")
        target_date = parse_iso_date(request.data.get("date"), "date")
        if not driver_id or not target_date:
            return Response({"detail": "driver_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.filter(id=int(driver_id)).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            master, _ = AttendanceMaster.objects.get_or_create(
                driver=driver,
                date=target_date,
                defaults={"branch_id": driver.branch_id, "status": "present"},
            )
            old_status = master.status
            if "status" in request.data:
                master.status = request.data["status"]
            if "allowance_amount" in request.data:
                master.allowance_amount = request.data["allowance_amount"]
            if "note" in request.data:
                master.note = request.data["note"]
            if request.data.get("waive_flags"):
                master.is_flagged = False
                master.flag_mask = 0
            master.locked_by_override = True
            master.updated_by = request.user
            master.save()

            emit_outbox_event(
                "ATTENDANCE",
                master.id,
                "FLAG_RESOLVED",
                {
                    "driver_id": driver.id,
                    "business_date": target_date.isoformat(),
                    "admin_id": request.user.id,
                    "reason": request.data.get("reason") or request.data.get("note") or "Admin override",
                    "old_values": {"status": old_status},
                    "new_values": {"status": master.status},
                },
            )
            AuditLog.objects.create(
                admin=request.user,
                action="attendance_override",
                target_type="attendance",
                target_id=master.id,
                details={"driver_id": driver.id, "date": target_date.isoformat(), "status": master.status},
            )
        return Response(_serialize_master(master))


class AdminAttendanceBulkUpdateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        updates = request.data.get("updates") or []
        if not isinstance(updates, list) or not updates:
            return Response({"detail": "updates list is required."}, status=status.HTTP_400_BAD_REQUEST)

        saved = 0
        with transaction.atomic():
            for item in updates:
                drv = Driver.objects.filter(id=int(item["driver_id"])).first()
                t_date = parse_iso_date(item.get("date"), "date")
                if not drv or not t_date or not is_branch_allowed(request.user, drv.branch_id):
                    continue
                master, _ = AttendanceMaster.objects.get_or_create(
                    driver=drv,
                    date=t_date,
                    defaults={"branch_id": drv.branch_id, "status": item.get("status", "present")},
                )
                if "status" in item:
                    master.status = item["status"]
                if "note" in item:
                    master.note = item["note"]
                master.locked_by_override = True
                master.updated_by = request.user
                master.save()
                saved += 1
        return Response({"updated": saved})


class AdminAttendanceExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        _, _, start_date, end_date = parse_month_param(request.query_params.get("month"), ist_today())
        qs = apply_branch_and_category_scope(
            AttendanceMaster.objects.select_related("driver", "driver__branch").filter(date__range=(start_date, end_date)),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        ).order_by("driver__name", "date")

        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="attendance_matrix.csv"'
        writer = csv.writer(resp)
        writer.writerow(["Driver ID", "Name", "Branch", "Date", "Status", "Duty Hours", "OT Hours", "Allowance", "Flagged"])
        for m in qs:
            writer.writerow([
                m.driver_id, m.driver.name, m.driver.branch.name if m.driver.branch_id else "",
                m.date.isoformat(), m.status, m.duty_hours_worked, m.overtime_hours, m.allowance_amount or 0, m.is_flagged,
            ])
        return resp


class AdminWhoIsInView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        today = ist_today()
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
            for s in ShiftPunch.objects.filter(driver_id__in=driver_ids, business_date=today).exclude(status=ShiftStatus.CANCELLED)
        }
        leaves = set(
            DriverLeave.objects.filter(driver_id__in=driver_ids, from_date__lte=today, to_date__gte=today, status__in=["approved", "availed"])
            .values_list("driver_id", flat=True)
        )
        rows = []
        for d in drivers:
            s = punches.get(d.id)
            if s and s.status == ShiftStatus.OPEN:
                state = "In"
            elif s:
                state = "Out"
            elif d.id in leaves:
                state = "On Leave"
            else:
                state = "Absent"
            rows.append({
                "driver_id": d.id,
                "name": d.name,
                "mobile": d.mobile,
                "branch": d.branch.name if d.branch_id else "",
                "category": d.ride_category.name if d.ride_category_id else "",
                "state": state,
                "punch_in_at": s.punch_in_at.isoformat() if s else None,
            })
        return Response({"date": today.isoformat(), "items": rows})


class AdminAutoMarkView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target_date = parse_iso_date(request.data.get("date"), "date") or ist_today()
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        res = run_auto_marking_for_date_task(target_date.isoformat(), int(branch_id) if branch_id else None, bool(request.data.get("force", False)))
        return Response(res)

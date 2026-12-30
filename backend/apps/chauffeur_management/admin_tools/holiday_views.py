from datetime import date, timedelta
from decimal import Decimal
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, get_user_role, has_perm, is_branch_allowed, is_category_allowed, is_super_admin
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.chauffeur_management.attendance.rulebook import ist_today
from apps.drivers.models import Driver


def _can_manage_holidays(user) -> bool:
    return get_user_role(user) in ("super_admin", "branch_admin")


def _matching_drivers_for_holiday(h: HolidayList):
    qs = Driver.objects.filter(is_active=True)
    if not h.is_national:
        if h.branch_id is not None:
            qs = qs.filter(branch_id=h.branch_id)
        if h.ride_category_id is not None:
            qs = qs.filter(ride_category_id=h.ride_category_id)
    return qs


def _validate_holiday_month_editable(h_date: date, branch_id: int | None) -> str | None:
    """Allow current/future months, or at most 1 previous month ONLY if its payroll run is not verified/locked."""
    today = ist_today()
    cur_month_start = today.replace(day=1)
    if cur_month_start.month == 1:
        prev_month_start = date(cur_month_start.year - 1, 12, 1)
    else:
        prev_month_start = date(cur_month_start.year, cur_month_start.month - 1, 1)

    if h_date < prev_month_start:
        return f"Holidays cannot be modified more than 1 previous month in the past (earliest allowed: {prev_month_start.isoformat()})."

    if h_date < cur_month_start:
        from apps.payroll_processing.models import PayrollRun, PayrollRunStatus
        ym = h_date.year * 100 + h_date.month
        qs = PayrollRun.objects.filter(
            pay_month=ym,
            status__in=[
                PayrollRunStatus.VERIFIED,
                PayrollRunStatus.LOCKED,
                PayrollRunStatus.PUBLISHED,
                PayrollRunStatus.PAID,
            ],
        )
        if branch_id is not None:
            qs = qs.filter(Q(branch_id=branch_id) | Q(branch_id__isnull=True))
        if qs.exists():
            return f"Cannot modify holidays for {h_date.strftime('%Y-%m')} because payroll is already verified or locked."
    return None


def _dissolve_leaves_for_holiday(h: HolidayList) -> None:
    """Remove/split any overlapping non-rejected leaves on the holiday date for matching drivers."""
    from apps.chauffeur_management.leave.models import DriverLeave, LeaveStatus
    from apps.chauffeur_management.leave.views import _recalculate_leave_months

    driver_ids = list(_matching_drivers_for_holiday(h).values_list("id", flat=True))
    if not driver_ids:
        return

    affected_drivers: set[int] = set()
    overlapping = list(
        DriverLeave.objects.filter(
            driver_id__in=driver_ids,
            from_date__lte=h.date,
            to_date__gte=h.date,
        ).exclude(status=LeaveStatus.REJECTED)
    )
    for lv in overlapping:
        affected_drivers.add(lv.driver_id)
        if lv.from_date == h.date and lv.to_date == h.date:
            lv.delete()
        elif lv.from_date == h.date:
            lv.from_date = h.date + timedelta(days=1)
            lv.days = Decimal(str((lv.to_date - lv.from_date).days + 1))
            lv.save(update_fields=["from_date", "days"])
        elif lv.to_date == h.date:
            lv.to_date = h.date - timedelta(days=1)
            lv.days = Decimal(str((lv.to_date - lv.from_date).days + 1))
            lv.save(update_fields=["to_date", "days"])
        else:
            orig_to = lv.to_date
            lv.to_date = h.date - timedelta(days=1)
            lv.days = Decimal(str((lv.to_date - lv.from_date).days + 1))
            lv.save(update_fields=["to_date", "days"])

            after_from = h.date + timedelta(days=1)
            DriverLeave.objects.create(
                driver_id=lv.driver_id,
                leave_type=lv.leave_type,
                from_date=after_from,
                to_date=orig_to,
                days=Decimal(str((orig_to - after_from).days + 1)),
                duration_type=lv.duration_type,
                status=lv.status,
                reason=lv.reason,
                created_by_id=lv.created_by_id,
                approved_by_id=lv.approved_by_id,
                approved_at=lv.approved_at,
            )

    for did in affected_drivers:
        _recalculate_leave_months(did, [(h.date, h.date)])


def _sync_holiday_to_attendance(h: HolidayList, deleted: bool = False) -> None:
    """
    Propagate HolidayList changes into AttendanceMaster:
    - On create/update: any matching driver marked 'absent' (and not manually locked) becomes 'holiday'
      so Employee Leave 'Availed' does not count it. Present drivers remain present (eligible for OT).
    - On delete: auto-marked 'holiday' rows on that date revert to 'absent' (for past dates) or are removed.
    """
    drivers = list(_matching_drivers_for_holiday(h).values_list("id", flat=True))
    if not drivers:
        return

    today = ist_today()
    if deleted:
        qs = AttendanceMaster.objects.filter(
            driver_id__in=drivers,
            date=h.date,
            status="holiday",
            auto_marked=True,
            locked_by_override=False,
        )
        if h.date < today and h.date.weekday() != 6:
            qs.update(status="absent", note=None)
        elif h.date >= today:
            qs.delete()
        return

    AttendanceMaster.objects.filter(
        driver_id__in=drivers,
        date=h.date,
        status="absent",
        locked_by_override=False,
    ).update(status="holiday", auto_marked=True, note=f"Holiday: {h.name}")
    _dissolve_leaves_for_holiday(h)


def _serialize_holiday(h: HolidayList) -> dict:
    return {
        "id": h.id,
        "date": h.date.isoformat(),
        "name": h.name,
        "branch_id": h.branch_id,
        "branch_name": h.branch.name if h.branch_id else "All Branches",
        "ride_category_id": h.ride_category_id,
        "ride_category_name": h.ride_category.name if h.ride_category_id else "All Categories",
        "is_national": h.is_national,
    }


class AdminHolidayListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = HolidayList.objects.select_related("branch", "ride_category").order_by("date")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(Q(branch_id__in=allowed) | Q(branch__isnull=True))
        return Response([_serialize_holiday(h) for h in qs])

    def post(self, request):
        if not _can_manage_holidays(request.user):
            return Response(
                {"detail": "Only Super Admin and Branch Admin can allocate or update holidays."},
                status=status.HTTP_403_FORBIDDEN,
            )

        items_payload = request.data.get("holidays")
        if isinstance(items_payload, list):
            if not items_payload:
                return Response({"detail": "At least one holiday is required."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            items_payload = [request.data]

        created_holidays: list[HolidayList] = []
        try:
            with transaction.atomic():
                for entry in items_payload:
                    branch_id = entry.get("branch_id")
                    cat_id = entry.get("ride_category_id")
                    is_national = bool(entry.get("is_national", branch_id is None and cat_id is None))
                    if (branch_id is None or is_national) and not is_super_admin(request.user):
                        return Response(
                            {"detail": "Only Super Admin can create global/national holidays."},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                    if branch_id is not None and not is_branch_allowed(request.user, int(branch_id)):
                        return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
                    if cat_id is not None and not is_category_allowed(request.user, int(cat_id)):
                        return Response({"detail": "Category not permitted."}, status=status.HTTP_403_FORBIDDEN)
                    if is_national and (branch_id is not None or cat_id is not None):
                        return Response(
                            {"detail": "National holiday cannot target a specific branch or category."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    h_date = date.fromisoformat(str(entry["date"])[:10])
                    err_msg = _validate_holiday_month_editable(h_date, int(branch_id) if branch_id else None)
                    if err_msg:
                        return Response({"detail": err_msg}, status=status.HTTP_409_CONFLICT)
                    name = (entry.get("name") or "").strip()
                    if not name:
                        return Response({"detail": "Holiday name is required."}, status=status.HTTP_400_BAD_REQUEST)

                    h = HolidayList.objects.create(
                        date=h_date,
                        name=name,
                        branch_id=int(branch_id) if branch_id else None,
                        ride_category_id=int(cat_id) if cat_id else None,
                        is_national=is_national,
                        created_by=request.user,
                    )
                    _sync_holiday_to_attendance(h, deleted=False)
                    created_holidays.append(h)
        except IntegrityError:
            return Response(
                {"detail": "Holiday already exists for this date/branch/category."},
                status=status.HTTP_409_CONFLICT,
            )
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "Valid holiday name and date (YYYY-MM-DD) are required."}, status=status.HTTP_400_BAD_REQUEST)

        if isinstance(request.data.get("holidays"), list):
            qs = HolidayList.objects.select_related("branch", "ride_category").filter(
                id__in=[h.id for h in created_holidays]
            )
            return Response([_serialize_holiday(h) for h in qs], status=status.HTTP_201_CREATED)

        h = HolidayList.objects.select_related("branch", "ride_category").get(id=created_holidays[0].id)
        return Response(_serialize_holiday(h), status=status.HTTP_201_CREATED)


class HolidayDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, holiday_id: int):
        return self._update(request, holiday_id)

    def patch(self, request, holiday_id: int):
        return self._update(request, holiday_id)

    def _update(self, request, holiday_id: int):
        if not _can_manage_holidays(request.user):
            return Response(
                {"detail": "Only Super Admin and Branch Admin can update holidays."},
                status=status.HTTP_403_FORBIDDEN,
            )
        h = HolidayList.objects.select_related("branch", "ride_category").filter(id=holiday_id).first()
        if not h:
            return Response({"detail": "Holiday not found."}, status=status.HTTP_404_NOT_FOUND)
        if (h.branch_id is None or h.is_national) and not is_super_admin(request.user):
            return Response({"detail": "Only Super Admin can edit global/national holidays."}, status=status.HTTP_403_FORBIDDEN)
        if h.branch_id is not None and not is_branch_allowed(request.user, h.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        if "name" in request.data:
            name = (request.data.get("name") or "").strip()
            if not name:
                return Response({"detail": "Holiday name is required."}, status=status.HTTP_400_BAD_REQUEST)
            h.name = name
        err_old = _validate_holiday_month_editable(h.date, h.branch_id)
        if err_old:
            return Response({"detail": err_old}, status=status.HTTP_409_CONFLICT)
        if "date" in request.data and request.data["date"]:
            new_date = date.fromisoformat(str(request.data["date"])[:10])
            err_new = _validate_holiday_month_editable(new_date, h.branch_id)
            if err_new:
                return Response({"detail": err_new}, status=status.HTTP_409_CONFLICT)
            h.date = new_date
        try:
            h.save()
        except IntegrityError:
            return Response({"detail": "Holiday already exists for this date/branch/category."}, status=status.HTTP_409_CONFLICT)
        h.refresh_from_db()
        _sync_holiday_to_attendance(h, deleted=False)
        return Response(_serialize_holiday(h))

    def delete(self, request, holiday_id: int):
        if not _can_manage_holidays(request.user):
            return Response(
                {"detail": "Only Super Admin and Branch Admin can delete holidays."},
                status=status.HTTP_403_FORBIDDEN,
            )
        h = HolidayList.objects.filter(id=holiday_id).first()
        if not h:
            return Response({"detail": "Holiday not found."}, status=status.HTTP_404_NOT_FOUND)
        if (h.branch_id is None or h.is_national) and not is_super_admin(request.user):
            return Response({"detail": "Only Super Admin can delete global/national holidays."}, status=status.HTTP_403_FORBIDDEN)
        if h.branch_id is not None and not is_branch_allowed(request.user, h.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        err_del = _validate_holiday_month_editable(h.date, h.branch_id)
        if err_del:
            return Response({"detail": err_del}, status=status.HTTP_409_CONFLICT)
        _sync_holiday_to_attendance(h, deleted=True)
        h.delete()
        return Response({"detail": "Holiday deleted."})

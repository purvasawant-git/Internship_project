from datetime import date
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
        if "date" in request.data and request.data["date"]:
            h.date = date.fromisoformat(str(request.data["date"])[:10])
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
        _sync_holiday_to_attendance(h, deleted=True)
        h.delete()
        return Response({"detail": "Holiday deleted."})

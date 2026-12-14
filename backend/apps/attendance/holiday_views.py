from datetime import date
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed, is_super_admin
from apps.attendance.models import HolidayList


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
        return Response([
            {
                "id": h.id,
                "date": h.date.isoformat(),
                "name": h.name,
                "branch_id": h.branch_id,
                "branch_name": h.branch.name if h.branch_id else "All Branches",
                "ride_category_id": h.ride_category_id,
                "is_national": h.is_national,
            }
            for h in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "manage_holidays"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        branch_id = request.data.get("branch_id")
        cat_id = request.data.get("ride_category_id")
        is_national = bool(request.data.get("is_national", branch_id is None and cat_id is None))
        if (branch_id is None or is_national) and not is_super_admin(request.user):
            return Response({"detail": "Only Super Admin can create global/national holidays."}, status=status.HTTP_403_FORBIDDEN)
        if branch_id is not None and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        if is_national and (branch_id is not None or cat_id is not None):
            return Response({"detail": "National holiday cannot target a specific branch or category."}, status=status.HTTP_400_BAD_REQUEST)

        h_date = date.fromisoformat(str(request.data["date"])[:10])
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response({"detail": "Holiday name is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                h = HolidayList.objects.create(
                    date=h_date,
                    name=name,
                    branch_id=int(branch_id) if branch_id else None,
                    ride_category_id=int(cat_id) if cat_id else None,
                    is_national=is_national,
                    created_by=request.user,
                )
        except IntegrityError:
            return Response({"detail": "Holiday already exists for this date/branch/category."}, status=status.HTTP_409_CONFLICT)

        return Response(
            {"id": h.id, "date": h.date.isoformat(), "name": h.name, "branch_id": h.branch_id, "ride_category_id": h.ride_category_id, "is_national": h.is_national},
            status=status.HTTP_201_CREATED,
        )


class HolidayDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def delete(self, request, holiday_id: int):
        if not has_perm(request.user, "manage_holidays"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        h = HolidayList.objects.filter(id=holiday_id).first()
        if not h:
            return Response({"detail": "Holiday not found."}, status=status.HTTP_404_NOT_FOUND)
        if (h.branch_id is None or h.is_national) and not is_super_admin(request.user):
            return Response({"detail": "Only Super Admin can delete global/national holidays."}, status=status.HTTP_403_FORBIDDEN)
        if h.branch_id is not None and not is_branch_allowed(request.user, h.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        h.delete()
        return Response({"detail": "Holiday deleted."})

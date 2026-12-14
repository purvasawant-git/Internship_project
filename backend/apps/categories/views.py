import csv
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, get_allowed_categories, has_perm, is_branch_allowed
from apps.categories.models import RideCategory, parse_working_hours_to_decimal


def _serialize_category(cat: RideCategory) -> dict:
    return {
        "id": cat.id,
        "name": cat.name,
        "type": cat.type,
        "branch_id": cat.branch_id,
        "branch_name": cat.branch.name if cat.branch_id else None,
        "reporting_from": cat.reporting_from,
        "reporting_to": cat.reporting_to,
        "working_hours_display": cat.working_hours_display,
        "duty_hours": float(cat.duty_hours) if cat.duty_hours is not None else None,
        "allowances": cat.allowances or [],
        "is_active": cat.is_active,
    }


class PublicCategoryListView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        qs = RideCategory.objects.select_related("branch").filter(is_active=True).order_by("name")
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            try:
                qs = qs.filter(branch_id=int(branch_id))
            except ValueError:
                return Response({"detail": "Invalid branch_id."}, status=status.HTTP_400_BAD_REQUEST)
        return Response([_serialize_category(c) for c in qs])


class AdminCategoryListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = RideCategory.objects.select_related("branch").order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(branch_id__in=allowed_branches)
        allowed_cats = get_allowed_categories(request.user)
        if allowed_cats is not None:
            qs = qs.filter(id__in=allowed_cats)
        return Response([_serialize_category(c) for c in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response({"detail": "Category name is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        wh_display = request.data.get("working_hours_display")
        duty_hours = request.data.get("duty_hours")
        if duty_hours is None and wh_display:
            duty_hours = parse_working_hours_to_decimal(wh_display)

        cat = RideCategory.objects.create(
            name=name,
            type=(request.data.get("type") or "Corporate").strip(),
            branch_id=int(branch_id) if branch_id else None,
            reporting_from=request.data.get("reporting_from"),
            reporting_to=request.data.get("reporting_to"),
            working_hours_display=wh_display,
            duty_hours=duty_hours,
            allowances=request.data.get("allowances"),
            is_active=bool(request.data.get("is_active", True)),
        )
        return Response(_serialize_category(cat), status=status.HTTP_201_CREATED)


class AdminCategoryDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, category_id: int):
        if not has_perm(request.user, "edit_categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        cat = RideCategory.objects.filter(id=category_id).first()
        if not cat:
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        if cat.branch_id and not is_branch_allowed(request.user, cat.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        for f in ("name", "type", "reporting_from", "reporting_to", "working_hours_display", "allowances"):
            if f in request.data:
                setattr(cat, f, request.data[f])
        if "branch_id" in request.data:
            bid = request.data["branch_id"]
            if bid and not is_branch_allowed(request.user, int(bid)):
                return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            cat.branch_id = int(bid) if bid else None
        if "duty_hours" in request.data:
            cat.duty_hours = request.data["duty_hours"]
        elif "working_hours_display" in request.data:
            cat.duty_hours = parse_working_hours_to_decimal(cat.working_hours_display)
        if "is_active" in request.data:
            cat.is_active = bool(request.data["is_active"])
        cat.save()
        return Response(_serialize_category(cat))


class AdminCategoryExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = RideCategory.objects.select_related("branch").order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(branch_id__in=allowed_branches)
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="categories.csv"'
        writer = csv.writer(resp)
        writer.writerow(["ID", "Name", "Type", "Branch", "Reporting From", "Reporting To", "Duty Hours", "Active"])
        for c in qs:
            writer.writerow([c.id, c.name, c.type, c.branch.name if c.branch_id else "", c.reporting_from or "", c.reporting_to or "", c.duty_hours or "", c.is_active])
        return resp

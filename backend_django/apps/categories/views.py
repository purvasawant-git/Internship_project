import csv
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, can, get_allowed_branches, get_allowed_categories, is_branch_allowed
from apps.categories.models import RideCategory, parse_working_hours_to_decimal
from apps.drivers.models import Driver


def _serialize_category(cat: RideCategory) -> dict:
    branch_ids = list(cat.branches.values_list("id", flat=True))
    if cat.branch_id and cat.branch_id not in branch_ids:
        branch_ids.insert(0, cat.branch_id)
    return {
        "id": cat.id,
        "name": cat.name,
        "type": cat.type,
        "branch_id": cat.branch_id,
        "branch_name": cat.branch.name if cat.branch_id else None,
        "branch_ids": branch_ids,
        "is_global": cat.is_global,
        "reporting_from": cat.reporting_from,
        "reporting_to": cat.reporting_to,
        "working_hours_display": cat.working_hours_display,
        "duty_hours": float(cat.duty_hours) if cat.duty_hours is not None else None,
        "allowances": cat.allowances or [],
        "is_active": cat.is_active,
    }


class PublicCategoryListView(APIView):
    """GET /v1/categories — preserves driver-app contract (returns active categories)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        qs = RideCategory.objects.select_related("branch").filter(is_active=True).order_by("name")
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            try:
                bid = int(branch_id)
                qs = qs.filter(Q(branch_id=bid) | Q(branches__id=bid) | Q(is_global=True)).distinct()
            except ValueError:
                return Response({"detail": "Invalid branch_id."}, status=status.HTTP_400_BAD_REQUEST)
        return Response([_serialize_category(c) for c in qs])


class AdminCategoryListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = RideCategory.objects.select_related("branch").prefetch_related("branches").order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(Q(branch_id__in=allowed_branches) | Q(branches__id__in=allowed_branches) | Q(is_global=True)).distinct()
        allowed_cats = get_allowed_categories(request.user)
        if allowed_cats is not None:
            qs = qs.filter(id__in=allowed_cats)
        return Response([_serialize_category(c) for c in qs])

    def post(self, request):
        if not can(request.user, "create", "categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response({"detail": "Category name is required."}, status=status.HTTP_400_BAD_REQUEST)

        cat_type = (request.data.get("type") or "Corporate").strip()
        is_global = bool(request.data.get("is_global", False))
        branch_id = request.data.get("branch_id")
        branch_ids = request.data.get("branch_ids") or []
        if branch_id and not is_branch_allowed(request.user, branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        for bid in branch_ids:
            if not is_branch_allowed(request.user, bid):
                return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        wh_display = request.data.get("working_hours_display")
        duty_hours = request.data.get("duty_hours")
        if duty_hours is None and wh_display:
            duty_hours = parse_working_hours_to_decimal(wh_display)

        cat = RideCategory.objects.create(
            name=name,
            type=cat_type,
            branch_id=branch_id,
            is_global=is_global,
            reporting_from=request.data.get("reporting_from"),
            reporting_to=request.data.get("reporting_to"),
            working_hours_display=wh_display,
            duty_hours=duty_hours,
            allowances=request.data.get("allowances") or [],
            is_active=True,
        )
        if branch_ids:
            cat.branches.set(branch_ids)
        return Response(_serialize_category(cat), status=status.HTTP_201_CREATED)


class AdminCategoryDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, category_id: int):
        if not can(request.user, "edit", "categories", {"category_id": category_id}):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        cat = RideCategory.objects.filter(id=category_id).first()
        if not cat:
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        if cat.branch_id and not is_branch_allowed(request.user, cat.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        old_name = cat.name
        for field in ("name", "type", "branch_id", "is_global", "reporting_from", "reporting_to", "working_hours_display", "allowances", "is_active"):
            if field in request.data:
                setattr(cat, field, request.data[field])
        if "duty_hours" in request.data:
            cat.duty_hours = request.data["duty_hours"]
        elif "working_hours_display" in request.data:
            cat.duty_hours = parse_working_hours_to_decimal(cat.working_hours_display)

        with transaction.atomic():
            cat.save()
            if "branch_ids" in request.data and isinstance(request.data["branch_ids"], list):
                cat.branches.set(request.data["branch_ids"])
            if cat.name != old_name:
                Driver.objects.filter(category=cat).update(ride_category=cat.name, default_category=cat.name)
        return Response(_serialize_category(cat))

    def delete(self, request, category_id: int):
        if not can(request.user, "delete", "categories", {"category_id": category_id}):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        cat = RideCategory.objects.filter(id=category_id).first()
        if not cat:
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        if cat.branch_id and not is_branch_allowed(request.user, cat.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        cat.is_active = False
        cat.save(update_fields=["is_active"])
        return Response({"detail": "Category deactivated."})


class AdminCategoryExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (can(request.user, "view", "categories") and can(request.user, "export", "categories")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = RideCategory.objects.select_related("branch").order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(Q(branch_id__in=allowed_branches) | Q(branches__id__in=allowed_branches) | Q(is_global=True)).distinct()
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="categories.csv"'
        writer = csv.writer(response)
        writer.writerow(["ID", "Name", "Type", "Branch", "Global", "Reporting From", "Reporting To", "Working Hours", "Active"])
        for c in qs:
            writer.writerow([c.id, c.name, c.type, c.branch.name if c.branch_id else "", c.is_global, c.reporting_from or "", c.reporting_to or "", c.working_hours_display or "", c.is_active])
        return response

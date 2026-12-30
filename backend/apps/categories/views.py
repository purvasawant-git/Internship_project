import csv
from django.db import transaction
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication, blacklist_user_tokens
from apps.accounts.models import User
from apps.accounts.rbac import RBACPermission, get_allowed_branches, get_allowed_categories, has_perm, is_branch_allowed
from apps.categories.models import RideCategory, parse_working_hours_to_decimal
from apps.drivers.models import Driver


def _calc_reporting_to(reporting_from: str | None, duty_hours) -> str | None:
    if not reporting_from or duty_hours is None:
        return None
    try:
        hh, mm = map(int, str(reporting_from).strip().split(":"))
        total_mins = (hh * 60 + mm + int(round(float(duty_hours) * 60))) % (24 * 60)
        return f"{total_mins // 60:02d}:{total_mins % 60:02d}"
    except Exception:
        return None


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
        qs = RideCategory.objects.select_related("branch").all().order_by("name")
        is_active_param = request.query_params.get("is_active")
        include_inactive = (request.query_params.get("include_inactive") or "").lower() == "true"
        if is_active_param is not None:
            qs = qs.filter(is_active=is_active_param.lower() == "true")
        elif not include_inactive:
            qs = qs.filter(is_active=True)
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
        if not branch_id:
            return Response({"detail": "branch_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            branch_id_int = int(branch_id)
        except (TypeError, ValueError):
            return Response({"detail": "Invalid branch_id."}, status=status.HTTP_400_BAD_REQUEST)
        if not is_branch_allowed(request.user, branch_id_int):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        ctype = (request.data.get("type") or "Corporate").strip()
        if ctype.upper() == "STR" and not name.upper().startswith("STR-"):
            name = f"STR- {name}"

        wh_display = request.data.get("working_hours_display")
        duty_hours = request.data.get("duty_hours")
        if wh_display:
            parsed_wh = parse_working_hours_to_decimal(wh_display)
            if parsed_wh is None:
                return Response({"detail": "Invalid working_hours_display format (e.g. '9h 30m' or '9.5')."}, status=status.HTTP_400_BAD_REQUEST)
            if duty_hours is None:
                duty_hours = parsed_wh

        rep_from = (request.data.get("reporting_from") or "").strip() or None
        if rep_from == "—":
            rep_from = None
        rep_to = (request.data.get("reporting_to") or "").strip() or None
        if rep_to == "—":
            rep_to = None
        if rep_from and not rep_to and duty_hours is not None:
            rep_to = _calc_reporting_to(rep_from, duty_hours)

        cat = RideCategory.objects.create(
            name=name,
            type=ctype,
            branch_id=branch_id_int,
            reporting_from=rep_from,
            reporting_to=rep_to,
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

        with transaction.atomic():
            for f in ("name", "type", "reporting_from", "reporting_to", "working_hours_display", "allowances"):
                if f in request.data:
                    val = request.data[f]
                    if f in ("reporting_from", "reporting_to"):
                        val = (val or "").strip() or None
                        if val == "—":
                            val = None
                    setattr(cat, f, val)
            if "branch_id" in request.data:
                bid = request.data["branch_id"]
                if bid and not is_branch_allowed(request.user, int(bid)):
                    return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
                cat.branch_id = int(bid) if bid else None
            if "duty_hours" in request.data:
                cat.duty_hours = request.data["duty_hours"]
            elif "working_hours_display" in request.data:
                cat.duty_hours = parse_working_hours_to_decimal(cat.working_hours_display)
            if cat.reporting_from and cat.duty_hours is not None and (
                "reporting_to" not in request.data or not cat.reporting_to
            ):
                cat.reporting_to = _calc_reporting_to(cat.reporting_from, cat.duty_hours)
            if "is_active" in request.data:
                new_active = bool(request.data["is_active"])
                cat.is_active = new_active
                cat.deactivated_by_branch = False
                if not new_active:
                    drv_qs = Driver.objects.select_related("user").filter(ride_category=cat, is_active=True)
                    user_ids = list(drv_qs.values_list("user_id", flat=True))
                    drv_qs.update(is_active=False)
                    if user_ids:
                        User.objects.filter(id__in=user_ids).update(is_active=False)
                        for u in User.objects.filter(id__in=user_ids):
                            blacklist_user_tokens(u)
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

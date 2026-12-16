import csv
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, get_allowed_categories, has_perm
from apps.drivers.admin_views import _safe_decrypt
from apps.drivers.models import Driver


class AdminDriverExportView(APIView):
    """GET /v1/admin/drivers/export — strips PAN/Bank/IFSC/PF unless caller has view_sensitive_profile."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        qs = Driver.objects.select_related("branch", "ride_category", "sensitive_profile").order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(branch_id__in=allowed_branches)
        allowed_cats = get_allowed_categories(request.user)
        if allowed_cats is not None:
            qs = qs.filter(ride_category_id__in=allowed_cats)

        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        if request.query_params.get("is_active") is not None:
            qs = qs.filter(is_active=request.query_params.get("is_active").lower() == "true")

        include_sensitive = has_perm(request.user, "view_sensitive_profile")
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="drivers.csv"'
        writer = csv.writer(resp)

        headers = ["ID", "Name", "Mobile", "Branch", "Category", "Employment Type", "Active"]
        if include_sensitive:
            headers.extend(["DOB", "DOJ", "PAN", "Bank", "Account No", "IFSC", "PF No"])
        writer.writerow(headers)

        for d in qs:
            row = [
                d.id,
                d.name,
                d.mobile,
                d.branch.name if d.branch_id else "",
                d.ride_category.name if d.ride_category_id else "",
                d.employment_type,
                d.is_active,
            ]
            if include_sensitive:
                prof = getattr(d, "sensitive_profile", None)
                row.extend([
                    prof.dob.isoformat() if (prof and prof.dob) else "",
                    prof.doj.isoformat() if (prof and prof.doj) else "",
                    _safe_decrypt(prof.pan_number_enc) if prof else "",
                    prof.bank_name if prof else "",
                    _safe_decrypt(prof.bank_account_no_enc) if prof else "",
                    prof.bank_ifsc if prof else "",
                    _safe_decrypt(prof.pf_number_enc) if prof else "",
                ])
            writer.writerow(row)
        return resp

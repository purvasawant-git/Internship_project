import csv
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm, is_branch_allowed
from apps.drivers.admin_views import _safe_decrypt
from apps.payroll_processing.models import PaymentStatus, PayrollLine, PayrollRun, PayrollRunStatus, PayrollStageLog


class PayrollRunPublishView(APIView):
    """POST /v1/admin/payroll/runs/<run_id>/publish — enforces Maker-Checker."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request, run_id: int):
        if not has_perm(request.user, "lock_publish_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = PayrollRun.objects.filter(id=run_id).first()
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        if run.created_by_id == request.user.id:
            return Response({"detail": "Maker-checker violation: processor cannot publish their own payroll run."}, status=status.HTTP_403_FORBIDDEN)
        if run.status != PayrollRunStatus.LOCKED:
            return Response({"detail": f"Run must be LOCKED before publishing (current: {run.status})."}, status=status.HTTP_409_CONFLICT)

        with transaction.atomic():
            run.status = PayrollRunStatus.PUBLISHED
            run.published_at = timezone.now()
            run.save(update_fields=["status", "published_at"])
            PayrollStageLog.objects.create(run=run, from_stage=PayrollRunStatus.LOCKED, to_stage=PayrollRunStatus.PUBLISHED, admin=request.user, note=request.data.get("note", "Published"))
        return Response({"id": run.id, "status": run.status})


class PayrollLinePaymentUpdateView(APIView):
    """PATCH /v1/admin/payroll/lines/<line_id>/payment — allowed by Postgres trigger on published lines."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, line_id: int):
        if not has_perm(request.user, "lock_publish_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        line = PayrollLine.objects.select_related("run").filter(id=line_id).first()
        if not line or (line.branch_id and not is_branch_allowed(request.user, line.branch_id)):
            return Response({"detail": "Payroll line not found."}, status=status.HTTP_404_NOT_FOUND)
        if "payment_status" in request.data:
            ps = request.data["payment_status"]
            if ps not in PaymentStatus.values:
                return Response({"detail": "Invalid payment_status."}, status=status.HTTP_400_BAD_REQUEST)
            line.payment_status = ps
        if "utr_reference" in request.data:
            line.utr_reference = request.data["utr_reference"]
        line.save(update_fields=["payment_status", "utr_reference", "updated_at"])
        return Response({"id": line.id, "payment_status": line.payment_status, "utr_reference": line.utr_reference})


class PayrollExportView(APIView):
    """GET /v1/admin/payroll/runs/<run_id>/export — strips PAN/Bank/IFSC/PF unless caller has view_sensitive_profile."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, run_id: int):
        if not has_perm(request.user, "export_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = (
            PayrollRun.objects.select_related("branch")
            .prefetch_related("lines__driver", "lines__driver__sensitive_profile")
            .filter(id=run_id)
            .first()
        )
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)

        include_sensitive = has_perm(request.user, "view_sensitive_profile")
        lines_qs = run.lines.all()
        branch_id_param = request.query_params.get("branch_id")
        category_id_param = request.query_params.get("category_id")
        if branch_id_param and branch_id_param != "All":
            try:
                bid = int(branch_id_param)
                if not is_branch_allowed(request.user, bid):
                    return Response({"detail": "Branch access denied."}, status=status.HTTP_403_FORBIDDEN)
                lines_qs = lines_qs.filter(branch_id=bid)
            except (TypeError, ValueError):
                pass
        if category_id_param and category_id_param != "All":
            try:
                lines_qs = lines_qs.filter(ride_category_id=int(category_id_param))
            except (TypeError, ValueError):
                pass

        if request.query_params.get("export_format") == "xlsx":
            from apps.accounts.models import Branch
            from apps.payroll_published.excel_export import build_driver_salary_sheet_xlsx

            branch_label = None
            if branch_id_param and branch_id_param != "All":
                b_obj = Branch.objects.filter(id=branch_id_param).first()
                if b_obj:
                    branch_label = b_obj.name
            xlsx_bytes = build_driver_salary_sheet_xlsx(
                run,
                lines_qs,
                include_sensitive=include_sensitive,
                branch_label=branch_label,
            )
            resp = HttpResponse(
                xlsx_bytes,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            resp["Content-Disposition"] = f'attachment; filename="payroll_{run.pay_month}.xlsx"'
            return resp

        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="payroll_{run.pay_month}.csv"'
        writer = csv.writer(resp)

        headers = ["Driver ID", "Name", "Days Pay", "OT", "Gross", "Deductions", "Net Pay", "Payment Status", "UTR"]
        if include_sensitive:
            headers.extend(["PAN", "Bank", "Account No", "IFSC", "PF No"])
        writer.writerow(headers)

        for li in lines_qs:
            row = [
                li.driver_id, li.driver.name, li.days_pay, li.total_ot,
                li.total_gross_payout, li.total_deductions, li.net_pay,
                li.payment_status, li.utr_reference or "",
            ]
            if include_sensitive:
                prof = getattr(li.driver, "sensitive_profile", None)
                row.extend([
                    _safe_decrypt(prof.pan_number_enc) if prof else "",
                    prof.bank_name if prof else "",
                    _safe_decrypt(prof.bank_account_no_enc) if prof else "",
                    prof.bank_ifsc if prof else "",
                    _safe_decrypt(prof.pf_number_enc) if prof else "",
                ])
            writer.writerow(row)
        return resp

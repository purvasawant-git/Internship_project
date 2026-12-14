from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed
from apps.payroll_processing.models import PayrollRun, PayrollRunStatus, PayrollStageLog
from apps.payroll_processing.services import run_monthly_payroll


class PayrollRunListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (has_perm(request.user, "view_payroll_inputs") or has_perm(request.user, "process_payroll") or has_perm(request.user, "verify_payroll")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = PayrollRun.objects.select_related("branch").order_by("-pay_month")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(branch_id__in=allowed)
        return Response([
            {
                "id": r.id,
                "pay_month": r.pay_month,
                "branch_id": r.branch_id,
                "status": r.status,
                "total_drivers": r.total_drivers,
                "total_gross": float(r.total_gross),
                "total_deductions": float(r.total_deductions),
                "total_net_pay": float(r.total_net_pay),
                "created_by_id": r.created_by_id,
            }
            for r in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "process_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        pay_month = request.data.get("pay_month")
        if not pay_month:
            return Response({"detail": "pay_month (YYYYMM) is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        try:
            run = run_monthly_payroll(int(pay_month), int(branch_id) if branch_id else None, request.data.get("payroll_group_id"), request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response({
            "id": run.id,
            "pay_month": run.pay_month,
            "status": run.status,
            "total_drivers": run.total_drivers,
            "total_gross": float(run.total_gross),
            "total_deductions": float(run.total_deductions),
            "total_net_pay": float(run.total_net_pay),
        }, status=status.HTTP_201_CREATED)


class PayrollRunDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, run_id: int):
        if not (has_perm(request.user, "view_payroll_inputs") or has_perm(request.user, "process_payroll") or has_perm(request.user, "verify_payroll")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = PayrollRun.objects.prefetch_related("lines__driver", "stage_logs").filter(id=run_id).first()
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "id": run.id,
            "pay_month": run.pay_month,
            "status": run.status,
            "created_by_id": run.created_by_id,
            "total_gross": float(run.total_gross),
            "total_net_pay": float(run.total_net_pay),
            "lines": [
                {
                    "id": li.id,
                    "driver_id": li.driver_id,
                    "driver_name": li.driver.name,
                    "days_pay": float(li.days_pay),
                    "total_ot": float(li.total_ot),
                    "total_gross_payout": float(li.total_gross_payout),
                    "total_deductions": float(li.total_deductions),
                    "net_pay": float(li.net_pay),
                    "is_stopped": li.is_stopped,
                    "payment_status": li.payment_status,
                    "utr_reference": li.utr_reference,
                }
                for li in run.lines.all()
            ],
            "stage_logs": [
                {"from_stage": s.from_stage, "to_stage": s.to_stage, "admin_id": s.admin_id, "note": s.note, "created_at": s.created_at.isoformat()}
                for s in run.stage_logs.all().order_by("created_at")
            ],
        })


class PayrollRunVerifyView(APIView):
    """POST /v1/admin/payroll/runs/<run_id>/verify — enforces Maker-Checker."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request, run_id: int):
        if not has_perm(request.user, "verify_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = PayrollRun.objects.filter(id=run_id).first()
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        if run.created_by_id == request.user.id:
            return Response({"detail": "Maker-checker violation: processor cannot verify their own payroll run."}, status=status.HTTP_403_FORBIDDEN)
        if run.status != PayrollRunStatus.COMPUTED:
            return Response({"detail": f"Cannot verify run in status {run.status}."}, status=status.HTTP_409_CONFLICT)

        with transaction.atomic():
            run.status = PayrollRunStatus.VERIFIED
            run.save(update_fields=["status"])
            PayrollStageLog.objects.create(run=run, from_stage=PayrollRunStatus.COMPUTED, to_stage=PayrollRunStatus.VERIFIED, admin=request.user, note=request.data.get("note", "Verified"))
        return Response({"id": run.id, "status": run.status})


class PayrollRunLockView(APIView):
    """POST /v1/admin/payroll/runs/<run_id>/lock — enforces Maker-Checker."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request, run_id: int):
        if not has_perm(request.user, "lock_publish_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = PayrollRun.objects.filter(id=run_id).first()
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        if run.created_by_id == request.user.id:
            return Response({"detail": "Maker-checker violation: processor cannot lock their own payroll run."}, status=status.HTTP_403_FORBIDDEN)
        if run.status != PayrollRunStatus.VERIFIED:
            return Response({"detail": f"Run must be VERIFIED before locking (current: {run.status})."}, status=status.HTTP_409_CONFLICT)

        with transaction.atomic():
            run.status = PayrollRunStatus.LOCKED
            run.locked_by = request.user
            run.locked_at = timezone.now()
            run.save(update_fields=["status", "locked_by", "locked_at"])
            PayrollStageLog.objects.create(run=run, from_stage=PayrollRunStatus.VERIFIED, to_stage=PayrollRunStatus.LOCKED, admin=request.user, note=request.data.get("note", "Locked"))
        return Response({"id": run.id, "status": run.status})

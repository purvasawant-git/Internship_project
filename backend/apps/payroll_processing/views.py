from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed
from apps.core.crypto import decrypt_sensitive_field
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
        run = (
            PayrollRun.objects.prefetch_related(
                "lines__driver",
                "lines__driver__sensitive_profile",
                "lines__branch",
                "lines__ride_category",
                "stage_logs",
            )
            .filter(id=run_id)
            .first()
        )
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        include_sensitive = has_perm(request.user, "view_sensitive_profile")

        def _line_dict(li):
            prof = getattr(li.driver, "sensitive_profile", None)
            doj_val = (prof.doj if prof and prof.doj else (li.driver.created_at.date() if li.driver.created_at else None))
            pan_val = decrypt_sensitive_field(prof.pan_number_enc) if (include_sensitive and prof and prof.pan_number_enc) else None
            pf_val = decrypt_sensitive_field(prof.pf_number_enc) if (include_sensitive and prof and prof.pf_number_enc) else None
            return {
                "id": li.id,
                "driver_id": li.driver_id,
                "emp_code": f"DRV-{li.driver_id}",
                "driver_name": li.driver.name,
                "doj": doj_val.isoformat() if doj_val else None,
                "pan_no": pan_val,
                "pf_no": pf_val,
                "branch_id": li.branch_id,
                "branch_name": li.branch.name if li.branch_id else "",
                "category_id": li.ride_category_id,
                "category_name": li.ride_category.name if li.ride_category_id else "",
                "days_pay": float(li.days_pay) if li.days_pay is not None else None,
                "att_gross_pay": float(li.att_gross_pay) if li.att_gross_pay is not None else None,
                "extra_allowances_total": float(li.extra_allowances_total) if li.extra_allowances_total is not None else None,
                "total_ot": float(li.total_ot) if li.total_ot is not None else None,
                "total_gross_payout": float(li.total_gross_payout) if li.total_gross_payout is not None else None,
                "total_deductions": float(li.total_deductions) if li.total_deductions is not None else None,
                "net_pay": float(li.net_pay) if li.net_pay is not None else None,
                "salary_missing": li.salary_missing,
                "tax_rule_missing": li.tax_rule_missing,
                "package_snapshot": li.package_snapshot or {},
                "attendance_snapshot": li.attendance_snapshot or {},
                "is_stopped": li.is_stopped,
                "payment_status": li.payment_status,
                "utr_reference": li.utr_reference,
            }

        lines_list = list(run.lines.all())
        post_lock_approvals = []
        if run.status in (PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED, PayrollRunStatus.PAID) and run.locked_at:
            import calendar
            from datetime import date
            from apps.chauffeur_management.attendance.models import AttendanceMaster

            yr, mo = run.pay_month // 100, run.pay_month % 100
            m_start = date(yr, mo, 1)
            m_end = date(yr, mo, calendar.monthrange(yr, mo)[1])
            drv_ids = [li.driver_id for li in lines_list]
            if drv_ids:
                approved_after = (
                    AttendanceMaster.objects.select_related("driver", "resolved_by")
                    .filter(
                        driver_id__in=drv_ids,
                        date__range=(m_start, m_end),
                        flag_resolution="approved",
                        resolved_at__gt=run.locked_at,
                    )
                    .order_by("date", "driver__name")
                )
                post_lock_approvals = [
                    {
                        "attendance_id": m.id,
                        "driver_id": m.driver_id,
                        "driver_name": m.driver.name,
                        "emp_code": f"DRV-{m.driver_id}",
                        "date": m.date.isoformat(),
                        "overtime_hours": float(m.overtime_hours or 0),
                        "duty_hours_worked": float(m.duty_hours_worked or 0),
                        "resolved_at": m.resolved_at.isoformat() if m.resolved_at else None,
                        "resolved_by_email": m.resolved_by.email if m.resolved_by_id else None,
                        "reason": m.resolution_reason or m.note or "",
                    }
                    for m in approved_after
                ]

        return Response({
            "id": run.id,
            "pay_month": run.pay_month,
            "branch_id": run.branch_id,
            "status": run.status,
            "created_by_id": run.created_by_id,
            "total_drivers": run.total_drivers,
            "total_gross": float(run.total_gross),
            "total_deductions": float(run.total_deductions),
            "total_net_pay": float(run.total_net_pay),
            "lines": [_line_dict(li) for li in lines_list],
            "post_lock_approvals": post_lock_approvals,
            "stage_logs": [
                {
                    "from_stage": s.from_stage,
                    "to_stage": s.to_stage,
                    "admin_id": s.admin_id,
                    "admin_email": s.admin.email if s.admin_id else None,
                    "note": s.note,
                    "created_at": s.created_at.isoformat(),
                }
                for s in run.stage_logs.select_related("admin").all().order_by("created_at")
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

        import calendar
        from datetime import date
        from apps.chauffeur_management.attendance.rulebook import ist_today

        yr, mo = run.pay_month // 100, run.pay_month % 100
        month_end = date(yr, mo, calendar.monthrange(yr, mo)[1])
        if ist_today() <= month_end:
            return Response(
                {"detail": f"Cannot verify payroll for {yr}-{mo:02d} until the month has ended ({month_end.isoformat()})."},
                status=status.HTTP_409_CONFLICT,
            )

        with transaction.atomic():
            run.status = PayrollRunStatus.VERIFIED
            run.save(update_fields=["status"])
            PayrollStageLog.objects.create(run=run, from_stage=PayrollRunStatus.COMPUTED, to_stage=PayrollRunStatus.VERIFIED, admin=request.user, note=request.data.get("note", "Verified"))
        return Response({"id": run.id, "status": run.status})


class PayrollRunReopenView(APIView):
    """POST /v1/admin/payroll/runs/<run_id>/reopen — returns VERIFIED run to COMPUTED with mandatory reason."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request, run_id: int):
        if not (
            has_perm(request.user, "process_payroll")
            or has_perm(request.user, "verify_payroll")
            or has_perm(request.user, "lock_publish_payroll")
        ):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        reason = (request.data.get("reason") or "").strip()
        if not reason:
            return Response(
                {"detail": "A non-blank reason is required to reopen a verified payroll run."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            run = PayrollRun.objects.select_for_update().filter(id=run_id).first()
            if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
                return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)

            if run.status != PayrollRunStatus.VERIFIED:
                return Response(
                    {"detail": f"Only VERIFIED runs can be reopened (current: {run.status})."},
                    status=status.HTTP_409_CONFLICT,
                )

            prev_verify = (
                PayrollStageLog.objects.select_related("admin")
                .filter(run=run, to_stage=PayrollRunStatus.VERIFIED)
                .order_by("-created_at")
                .first()
            )
            prev_verifier_id = prev_verify.admin_id if prev_verify else None
            prev_verifier_label = (
                prev_verify.admin.email or prev_verify.admin.username
                if prev_verify and prev_verify.admin
                else "unknown"
            )

            run.status = PayrollRunStatus.COMPUTED
            run.save(update_fields=["status"])
            log = PayrollStageLog.objects.create(
                run=run,
                from_stage=PayrollRunStatus.VERIFIED,
                to_stage=PayrollRunStatus.COMPUTED,
                admin=request.user,
                note=f"Reopened: {reason} [previously verified by {prev_verifier_label} (id={prev_verifier_id})]",
            )

        return Response({
            "id": run.id,
            "status": run.status,
            "reopened_by_id": request.user.id,
            "reopened_at": log.created_at.isoformat(),
            "reason": reason,
            "previously_verified_by_id": prev_verifier_id,
        })


class PayrollRunLockView(APIView):
    """POST /v1/admin/payroll/runs/<run_id>/lock — enforces Maker-Checker."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request, run_id: int):
        if not has_perm(request.user, "lock_publish_payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        with transaction.atomic():
            run = PayrollRun.objects.select_for_update().filter(id=run_id).first()
            if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
                return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
            if run.created_by_id == request.user.id:
                return Response({"detail": "Maker-checker violation: processor cannot lock their own payroll run."}, status=status.HTTP_403_FORBIDDEN)
            if run.status != PayrollRunStatus.VERIFIED:
                return Response({"detail": f"Run must be VERIFIED before locking (current: {run.status})."}, status=status.HTTP_409_CONFLICT)

            from apps.payroll_processing.services import finalize_loan_deductions_for_locked_run
            finalize_loan_deductions_for_locked_run(run)

            run.status = PayrollRunStatus.LOCKED
            run.locked_by = request.user
            run.locked_at = timezone.now()
            run.save(update_fields=["status", "locked_by", "locked_at"])
            PayrollStageLog.objects.create(run=run, from_stage=PayrollRunStatus.VERIFIED, to_stage=PayrollRunStatus.LOCKED, admin=request.user, note=request.data.get("note", "Locked"))
        return Response({"id": run.id, "status": run.status})

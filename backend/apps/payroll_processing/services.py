import calendar
from datetime import date
from decimal import Decimal
from django.db import transaction
from django.db.models import Sum

from apps.accounts.models import Branch, User
from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.core.mongo import get_active_salary_config, get_active_tax_rules
from apps.drivers.models import Driver, EmployeeProfile
from apps.payroll_inputs.models import (
    ArrearStatus,
    ClaimStatus,
    HoldStatus,
    InstallmentStatus,
    LoanRepaymentSchedule,
    LoanStatus,
    PayrollArrear,
    ReimbursementClaim,
    SalaryHold,
)
from apps.payroll_inputs.services import q2
from apps.payroll_processing.models import (
    PayrollLine,
    PayrollRun,
    PayrollRunStatus,
    PayrollStageLog,
)


def calculate_pt_from_rules(gross_pay: Decimal, tax_rules: dict, gender: str, month_num: int) -> Decimal:
    slabs = tax_rules.get("pt_slabs") or []
    gen = (gender or "Male").strip().lower()
    for slab in slabs:
        s_gen = (slab.get("gender") or "").strip().lower()
        if s_gen and s_gen != gen:
            continue
        min_v = Decimal(str(slab.get("min_inr") or "0"))
        max_v = Decimal(str(slab.get("max_inr"))) if slab.get("max_inr") is not None else None
        if gross_pay >= min_v and (max_v is None or gross_pay <= max_v):
            if month_num == 2 and slab.get("feb_amount_inr") is not None:
                return Decimal(str(slab["feb_amount_inr"]))
            return Decimal(str(slab.get("amount_inr") or "0"))
    return Decimal("0.00")


def run_monthly_payroll(pay_month: int, branch_id: int | None, payroll_group_id: int | None, admin: User) -> PayrollRun:
    """
    Compute monthly payroll into PayrollRun + PayrollLine.
    Fails fast (ValueError) if MongoDB salary_configs or tax_regime_rules are missing.
    """
    year, month = pay_month // 100, pay_month % 100
    days_in_month = calendar.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, days_in_month)

    branch_state = ""
    if branch_id:
        br = Branch.objects.filter(id=branch_id).first()
        branch_state = br.state if br else ""

    tax_rules = get_active_tax_rules(branch_id, branch_state, month_start)

    with transaction.atomic():
        run, created = PayrollRun.objects.select_for_update().get_or_create(
            pay_month=pay_month,
            branch_id=branch_id,
            payroll_group_id=payroll_group_id,
            defaults={"status": PayrollRunStatus.DRAFT, "created_by": admin},
        )
        if run.status in (PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED, PayrollRunStatus.PAID):
            raise ValueError("Cannot reprocess a locked, published, or paid payroll run.")

        old_status = run.status
        run.lines.all().delete()

        drv_qs = Driver.objects.select_related("branch", "ride_category", "sensitive_profile").filter(is_active=True)
        if branch_id is not None:
            drv_qs = drv_qs.filter(branch_id=branch_id)

        run_gross = Decimal("0.00")
        run_ded = Decimal("0.00")
        run_net = Decimal("0.00")
        driver_count = 0

        for drv in drv_qs:
            pkg = get_active_salary_config(drv, month_start)
            prof = getattr(drv, "sensitive_profile", None)
            gender = prof.gender if prof else "Male"

            att_qs = AttendanceMaster.objects.filter(driver=drv, date__range=(month_start, month_end))
            paid_days = Decimal(str(att_qs.filter(status__in=["present", "holiday", "overtime"]).count()))
            ot_hours = q2(Decimal(str(att_qs.aggregate(s=Sum("overtime_hours"))["s"] or 0)))
            att_allowance = q2(Decimal(str(att_qs.aggregate(s=Sum("allowance_amount"))["s"] or 0)))

            ratio = (paid_days / Decimal(days_in_month)) if days_in_month > 0 else Decimal("1")
            earnings = (pkg.get("components") or {}).get("earnings") or {}
            basic = q2(Decimal(str(earnings.get("basic") or "0")) * ratio)
            hra = q2(Decimal(str(earnings.get("hra") or "0")) * ratio)
            conv = q2(Decimal(str(earnings.get("conveyance") or "0")) * ratio)
            other = q2(Decimal(str(earnings.get("other_allowance") or "0")) * ratio)
            days_pay = q2(basic + hra + conv + other)

            ot_rate = Decimal(str(((pkg.get("components") or {}).get("overtime") or {}).get("ot_rate_per_hour") or "0"))
            total_ot = q2(ot_hours * ot_rate)

            reimb_total = q2(
                Decimal(str(ReimbursementClaim.objects.filter(driver=drv, payout_pay_month=pay_month, status=ClaimStatus.APPROVED).aggregate(s=Sum("approved_amount"))["s"] or 0))
            )
            arrear_total = q2(
                Decimal(str(PayrollArrear.objects.filter(driver=drv, payout_pay_month=pay_month, status=ArrearStatus.PENDING).aggregate(s=Sum("grand_total"))["s"] or 0))
            )

            att_gross_pay = q2(days_pay + att_allowance)
            extra_total = q2(reimb_total + arrear_total)
            total_gross = q2(att_gross_pay + extra_total + total_ot)

            pf_pct = Decimal(str(tax_rules.get("pf_emp_pct") or "12")) / Decimal("100")
            pf_cap = Decimal(str(tax_rules["pf_wage_ceiling"])) if tax_rules.get("pf_wage_ceiling") else None
            pf_base = min(basic, pf_cap) if pf_cap else basic
            pf_emp = q2(pf_base * pf_pct)

            esic_pct = Decimal(str(tax_rules.get("esic_emp_pct") or "0.75")) / Decimal("100")
            esic_ceil = Decimal(str(tax_rules.get("esic_disabled_ceiling") if (prof and prof.is_disabled) else tax_rules.get("esic_wage_ceiling") or "21000"))
            esic_emp = q2(total_gross * esic_pct) if (prof and prof.esic_is_eligible and total_gross <= esic_ceil) else Decimal("0.00")

            pt = calculate_pt_from_rules(total_gross, tax_rules, gender, month)

            due_insts = list(
                LoanRepaymentSchedule.objects.select_for_update()
                .select_related("loan")
                .filter(loan__driver=drv, loan__status=LoanStatus.ACTIVE, status=InstallmentStatus.SCHEDULED, due_month__lte=pay_month)
            )
            loan_ded = q2(sum(inst.total_emi for inst in due_insts))

            is_stopped = SalaryHold.objects.filter(driver=drv, effective_pay_month__lte=pay_month, status=HoldStatus.HELD).exists()
            total_ded = q2(pf_emp + esic_emp + pt + loan_ded)
            net_pay = Decimal("0.00") if is_stopped else max(Decimal("0.00"), q2(total_gross - total_ded))

            PayrollLine.objects.create(
                run=run,
                pay_month=pay_month,
                driver=drv,
                branch_id=drv.branch_id,
                ride_category_id=drv.ride_category_id,
                days_pay=days_pay,
                att_gross_pay=att_gross_pay,
                extra_allowances_total=extra_total,
                total_ot=total_ot,
                total_gross_payout=total_gross,
                total_deductions=total_ded,
                net_pay=net_pay,
                package_snapshot={"salary_config": pkg, "tax_rules": tax_rules},
                attendance_snapshot={"paid_days": float(paid_days), "ot_hours": float(ot_hours), "allowance": float(att_allowance)},
                is_stopped=is_stopped,
            )

            for inst in due_insts:
                inst.status = InstallmentStatus.DEDUCTED
                inst.payroll_run_id = run.id
                inst.deduction_date = month_end
                inst.save(update_fields=["status", "payroll_run_id", "deduction_date"])
                loan = inst.loan
                loan.repaid_amount = q2(loan.repaid_amount + inst.total_emi)
                loan.balance_amount = max(Decimal("0.00"), q2(loan.balance_amount - inst.total_emi))
                if loan.balance_amount <= Decimal("0.00"):
                    loan.status = LoanStatus.CLOSED
                loan.save(update_fields=["repaid_amount", "balance_amount", "status"])

            driver_count += 1
            run_gross += total_gross
            run_ded += total_ded
            run_net += net_pay

        run.total_drivers = driver_count
        run.total_gross = q2(run_gross)
        run.total_deductions = q2(run_ded)
        run.total_net_pay = q2(run_net)
        run.status = PayrollRunStatus.COMPUTED
        run.created_by = admin
        run.save()

        PayrollStageLog.objects.create(
            run=run,
            from_stage=old_status if not created else "NEW",
            to_stage=PayrollRunStatus.COMPUTED,
            admin=admin,
            note="Monthly payroll computed",
        )
        return run

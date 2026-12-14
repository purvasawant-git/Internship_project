import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.db.models import Sum

from apps.accounts.models import AdminUser
from apps.attendance.models import AttendanceMaster
from apps.drivers.models import Driver
from apps.payroll.models import (
    Arrear,
    CalcType,
    ComponentType,
    DriverSalaryProfile,
    InterestType,
    Loan,
    LoanInstallment,
    LoanStatus,
    PayrollLineItem,
    PayrollRun,
    PayrollRunStatus,
    Reimbursement,
    StopSalary,
)

TWO_PLACES = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _add_months(start: date, months: int) -> date:
    m = start.month - 1 + months
    y = start.year + m // 12
    m = m % 12 + 1
    d = min(start.day, calendar.monthrange(y, m)[1])
    return date(y, m, d)


def calculate_pt(gross_pay: Decimal, state: str, gender: str = "Male", month_num: int = 1) -> Decimal:
    st = (state or "").strip().lower()
    gen = (gender or "Male").strip().lower()
    if st == "maharashtra":
        if gen == "female" and gross_pay < Decimal("25000"):
            return Decimal("0.00")
        if gross_pay < Decimal("7500"):
            return Decimal("0.00")
        if gross_pay <= Decimal("10000"):
            return Decimal("175.00")
        return Decimal("300.00") if month_num == 2 else Decimal("200.00")
    if st == "gujarat":
        if gross_pay <= Decimal("5999"):
            return Decimal("0.00")
        if gross_pay <= Decimal("8999"):
            return Decimal("80.00")
        if gross_pay <= Decimal("11999"):
            return Decimal("150.00")
        return Decimal("200.00")
    if st == "karnataka":
        return Decimal("0.00") if gross_pay < Decimal("15000") else Decimal("200.00")
    return Decimal("200.00") if gross_pay > Decimal("0") else Decimal("0.00")


def generate_loan_schedule(loan: Loan) -> list[LoanInstallment]:
    """
    Generate or regenerate LoanInstallment rows using Decimal math.
    Supports NONE (0%), FLAT, and REDUCING balance interest.
    """
    n = int(loan.installments)
    p = Decimal(loan.principal)
    annual_rate = Decimal(loan.interest_rate or 0)
    monthly_rate = (annual_rate / Decimal("100")) / Decimal("12")

    LoanInstallment.objects.filter(loan=loan, status="PENDING").delete()

    rows: list[LoanInstallment] = []
    remaining_principal = p

    if loan.interest_type == InterestType.NONE or annual_rate == 0:
        base_emi = _q2(p / Decimal(n))
        for i in range(1, n + 1):
            p_comp = remaining_principal if i == n else base_emi
            remaining_principal = _q2(remaining_principal - p_comp)
            rows.append(
                LoanInstallment(
                    loan=loan,
                    installment_no=i,
                    due_date=_add_months(loan.disbursed_date, i),
                    principal_component=p_comp,
                    interest_component=Decimal("0.00"),
                    total_emi=p_comp,
                    remaining_balance=max(Decimal("0.00"), remaining_principal),
                    status="PENDING",
                )
            )
        loan.monthly_emi = base_emi
        loan.balance = p
    elif loan.interest_type == InterestType.FLAT:
        total_interest = _q2(p * (annual_rate / Decimal("100")) * (Decimal(n) / Decimal("12")))
        p_comp = _q2(p / Decimal(n))
        i_comp = _q2(total_interest / Decimal(n))
        emi = _q2(p_comp + i_comp)
        total_payable = p + total_interest
        rem = total_payable
        for i in range(1, n + 1):
            cur_p = remaining_principal if i == n else p_comp
            remaining_principal = _q2(remaining_principal - cur_p)
            cur_emi = rem if i == n else emi
            rem = _q2(rem - cur_emi)
            rows.append(
                LoanInstallment(
                    loan=loan,
                    installment_no=i,
                    due_date=_add_months(loan.disbursed_date, i),
                    principal_component=cur_p,
                    interest_component=_q2(cur_emi - cur_p),
                    total_emi=cur_emi,
                    remaining_balance=max(Decimal("0.00"), rem),
                    status="PENDING",
                )
            )
        loan.monthly_emi = emi
        loan.balance = total_payable
    else:
        # Reducing balance EMI = P * r * (1+r)^n / ((1+r)^n - 1)
        one_plus_r_n = (Decimal("1") + monthly_rate) ** n
        emi = _q2((p * monthly_rate * one_plus_r_n) / (one_plus_r_n - Decimal("1")))
        for i in range(1, n + 1):
            i_comp = _q2(remaining_principal * monthly_rate)
            p_comp = remaining_principal if i == n else _q2(emi - i_comp)
            total_i = _q2(p_comp + i_comp)
            remaining_principal = _q2(remaining_principal - p_comp)
            rows.append(
                LoanInstallment(
                    loan=loan,
                    installment_no=i,
                    due_date=_add_months(loan.disbursed_date, i),
                    principal_component=p_comp,
                    interest_component=i_comp,
                    total_emi=total_i,
                    remaining_balance=max(Decimal("0.00"), remaining_principal),
                    status="PENDING",
                )
            )
        loan.monthly_emi = emi
        loan.balance = _q2(sum(r.total_emi for r in rows))

    loan.save(update_fields=["monthly_emi", "balance"])
    LoanInstallment.objects.bulk_create(rows)
    return rows


def run_monthly_payroll(month_first_day: date, branch_id: int | None, admin: AdminUser) -> PayrollRun:
    """
    Calculate and snapshot monthly payroll in PayrollRun + PayrollLineItem.
    Reads AttendanceMaster, DriverSalaryProfile/Components, Reimbursements, Arrears, StopSalary, and LoanInstallments.
    """
    days_in_month = calendar.monthrange(month_first_day.year, month_first_day.month)[1]
    month_end = date(month_first_day.year, month_first_day.month, days_in_month)

    with transaction.atomic():
        run, _ = PayrollRun.objects.select_for_update().get_or_create(
            month=month_first_day,
            branch_id=branch_id,
            defaults={"status": PayrollRunStatus.DRAFT, "processed_by": admin},
        )
        if run.status in (PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED):
            raise ValueError("Cannot reprocess a locked or published payroll run.")

        run.line_items.all().delete()

        drv_qs = Driver.objects.select_related("category", "salary_profile").prefetch_related(
            "salary_profile__components__component"
        ).filter(is_active=True)
        if branch_id is not None:
            drv_qs = drv_qs.filter(branch_id=branch_id)

        run_gross = Decimal("0.00")
        run_ded = Decimal("0.00")
        run_net = Decimal("0.00")

        for drv in drv_qs:
            att_qs = AttendanceMaster.objects.filter(driver=drv, date__range=(month_first_day, month_end))
            paid_days = Decimal(str(att_qs.filter(status__in=["present", "holiday", "leave"]).count()))
            att_allowance = _q2(Decimal(str(att_qs.aggregate(s=Sum("allowance_amount"))["s"] or 0)))

            profile = getattr(drv, "salary_profile", None)
            ratio = (paid_days / Decimal(days_in_month)) if days_in_month > 0 else Decimal("1")

            earnings = {}
            deductions = {}
            basic_amt = Decimal("0.00")
            gross_earnings = Decimal("0.00")
            custom_deductions = Decimal("0.00")

            if profile:
                comp_items = list(profile.components.select_related("component").all())
                for item in comp_items:
                    if item.component.code.upper() == "BASIC":
                        basic_amt = _q2(item.amount * ratio)
                for item in comp_items:
                    comp = item.component
                    if comp.calc_type == CalcType.FIXED:
                        val = _q2(item.amount * ratio)
                    elif comp.calc_type == CalcType.PERCENT_OF_BASIC:
                        val = _q2((basic_amt * item.amount) / Decimal("100"))
                    elif comp.calc_type == CalcType.PER_DAY:
                        val = _q2(item.amount * paid_days)
                    else:
                        val = _q2(item.amount)

                    if comp.component_type == ComponentType.EARNING:
                        earnings[comp.name] = float(val)
                        gross_earnings += val
                    elif comp.component_type == ComponentType.DEDUCTION:
                        deductions[comp.name] = float(val)
                        custom_deductions += val

            reimb_total = _q2(
                Decimal(str(Reimbursement.objects.filter(driver=drv, payout_month=month_first_day, status="APPROVED").aggregate(s=Sum("claimed_amount"))["s"] or 0))
            )
            arrear_total = _q2(
                Decimal(str(Arrear.objects.filter(driver=drv, payout_month=month_first_day, status="PENDING").aggregate(s=Sum("amount"))["s"] or 0))
            )

            gross_pay = _q2(gross_earnings + att_allowance + reimb_total + arrear_total)

            pf_emp = _q2(basic_amt * Decimal("0.12")) if (profile and profile.pf_applicable) else Decimal("0.00")
            pf_empr = pf_emp
            esic_emp = _q2(gross_pay * Decimal("0.0075")) if (profile and profile.esic_applicable and gross_pay <= Decimal("21000")) else Decimal("0.00")
            esic_empr = _q2(gross_pay * Decimal("0.0325")) if (profile and profile.esic_applicable and gross_pay <= Decimal("21000")) else Decimal("0.00")
            pt = calculate_pt(gross_pay, profile.state if profile else "Maharashtra", profile.gender if profile else "Male", month_first_day.month) if (not profile or profile.pt_applicable) else Decimal("0.00")

            due_installments = list(
                LoanInstallment.objects.select_for_update()
                .select_related("loan")
                .filter(loan__driver=drv, loan__status=LoanStatus.ACTIVE, status="PENDING", due_date__lte=month_end)
            )
            loan_ded = _q2(sum(inst.total_emi for inst in due_installments))

            is_stopped = StopSalary.objects.filter(driver=drv, effective_month=month_first_day, is_active=True).exists()
            total_ded = _q2(pf_emp + esic_emp + pt + loan_ded + custom_deductions)
            net_pay = Decimal("0.00") if is_stopped else max(Decimal("0.00"), _q2(gross_pay - total_ded))

            line = PayrollLineItem.objects.create(
                payroll_run=run,
                driver=drv,
                days_in_month=days_in_month,
                paid_days=paid_days,
                attendance_allowance=att_allowance,
                earnings_breakdown=earnings,
                deductions_breakdown=deductions,
                gross_pay=gross_pay,
                pf_employee=pf_emp,
                pf_employer=pf_empr,
                esic_employee=esic_emp,
                esic_employer=esic_empr,
                professional_tax=pt,
                loan_deduction=loan_ded,
                total_deductions=total_ded,
                net_pay=net_pay,
                is_stopped=is_stopped,
            )

            for inst in due_installments:
                inst.status = "DEDUCTED"
                inst.payroll_line_item = line
                inst.save(update_fields=["status", "payroll_line_item"])
                loan = inst.loan
                loan.repaid_amount = _q2(loan.repaid_amount + inst.total_emi)
                loan.balance = max(Decimal("0.00"), _q2(loan.balance - inst.total_emi))
                if loan.balance <= Decimal("0.00"):
                    loan.status = LoanStatus.CLOSED
                loan.save(update_fields=["repaid_amount", "balance", "status"])

            run_gross += gross_pay
            run_ded += total_ded
            run_net += net_pay

        run.total_gross = _q2(run_gross)
        run.total_deductions = _q2(run_ded)
        run.total_net = _q2(run_net)
        run.status = PayrollRunStatus.PROCESSED
        run.processed_by = admin
        run.save()
        return run

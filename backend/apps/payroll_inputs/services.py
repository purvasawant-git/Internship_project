import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from apps.payroll_inputs.models import DriverLoan, InstallmentStatus, LoanRepaymentSchedule

TWO_PLACES = Decimal("0.01")


def q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def add_months(start: date, months: int) -> date:
    m = start.month - 1 + months
    y = start.year + m // 12
    m = m % 12 + 1
    d = min(start.day, calendar.monthrange(y, m)[1])
    return date(y, m, d)


def generate_loan_schedule(loan: DriverLoan) -> list[LoanRepaymentSchedule]:
    n = int(loan.installments)
    p = Decimal(loan.principal)
    annual_rate = Decimal(loan.interest_rate or 0)
    monthly_rate = (annual_rate / Decimal("100")) / Decimal("12")

    LoanRepaymentSchedule.objects.filter(loan=loan, status=InstallmentStatus.SCHEDULED).delete()

    rows: list[LoanRepaymentSchedule] = []
    remaining_principal = p

    if annual_rate == 0:
        base_emi = q2(p / Decimal(n))
        for i in range(1, n + 1):
            p_comp = remaining_principal if i == n else base_emi
            remaining_principal = q2(remaining_principal - p_comp)
            due_dt = add_months(loan.disbursed_at, i)
            rows.append(
                LoanRepaymentSchedule(
                    loan=loan,
                    installment_no=i,
                    due_month=due_dt.year * 100 + due_dt.month,
                    principal_paid=p_comp,
                    interest_paid=Decimal("0.00"),
                    total_emi=p_comp,
                    remaining_balance=max(Decimal("0.00"), remaining_principal),
                    status=InstallmentStatus.SCHEDULED,
                )
            )
        loan.monthly_emi = base_emi
        loan.balance_amount = p
    else:
        one_plus_r_n = (Decimal("1") + monthly_rate) ** n
        emi = q2((p * monthly_rate * one_plus_r_n) / (one_plus_r_n - Decimal("1")))
        for i in range(1, n + 1):
            i_comp = q2(remaining_principal * monthly_rate)
            p_comp = remaining_principal if i == n else q2(emi - i_comp)
            total_i = q2(p_comp + i_comp)
            remaining_principal = q2(remaining_principal - p_comp)
            due_dt = add_months(loan.disbursed_at, i)
            rows.append(
                LoanRepaymentSchedule(
                    loan=loan,
                    installment_no=i,
                    due_month=due_dt.year * 100 + due_dt.month,
                    principal_paid=p_comp,
                    interest_paid=i_comp,
                    total_emi=total_i,
                    remaining_balance=max(Decimal("0.00"), remaining_principal),
                    status=InstallmentStatus.SCHEDULED,
                )
            )
        loan.monthly_emi = emi
        loan.balance_amount = q2(sum(r.total_emi for r in rows))

    loan.save(update_fields=["monthly_emi", "balance_amount"])
    LoanRepaymentSchedule.objects.bulk_create(rows)
    return rows

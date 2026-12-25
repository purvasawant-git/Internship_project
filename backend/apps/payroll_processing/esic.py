from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from apps.core.working_days import compute_working_days_and_leave_summary


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ceil_rupee(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_CEILING)


def esic_cycle_bounds(year: int, month: int) -> tuple[date, int]:
    """Return (cycle_start_date, cycle_end_yyyymm) for Apr-Sep or Oct-Mar ESIC contribution periods."""
    if 4 <= month <= 9:
        return date(year, 4, 1), year * 100 + 9
    if month >= 10:
        return date(year, 10, 1), (year + 1) * 100 + 3
    return date(year - 1, 10, 1), year * 100 + 3


def compute_working_days_and_esic_wages(
    *,
    days_in_month: int,
    month_start: date,
    month_end: date,
    att_rows: list,
    leave_rows: list,
    wage_type: str,
    basic: Decimal,
    hra: Decimal = Decimal("0.00"),
    convenience: Decimal = Decimal("0.00"),
    other_allowance: Decimal = Decimal("0.00"),
    overtime_and_extra: Decimal = Decimal("0.00"),
) -> dict:
    """
    Compute ESIC working days, basic wages, total wages, and coverage-test wages.
    - working_days = days_in_month - unapproved_absent_days - (unapproved_half_days // 2)
    - Approved leaves and holidays are never deducted.
    - Daily worker: basic_wages = daily_rate * working_days; coverage test uses daily_rate * working_days.
    - Monthly worker: basic_wages = full_monthly_salary * working_days / days_in_month;
      coverage test uses full_monthly_salary (excluding OT).
    """
    summary = compute_working_days_and_leave_summary(
        period_start=month_start,
        period_end=month_end,
        att_rows=att_rows,
        leave_rows=leave_rows,
    )
    unapproved_absent_days = summary["unapproved_absent_days"]
    unapproved_half_days = summary["unapproved_half_days"]
    deducted_days = summary["deducted_days"]
    working_days = max(0, days_in_month - deducted_days)

    wt = (wage_type or "monthly").lower()
    if wt == "daily":
        basic_wages = _q2(basic * Decimal(working_days))
        coverage_test_wages = basic_wages
    else:
        full_monthly = basic + hra + convenience + other_allowance
        basic_wages = (
            _q2((full_monthly * Decimal(working_days)) / Decimal(days_in_month))
            if days_in_month > 0
            else Decimal("0.00")
        )
        coverage_test_wages = full_monthly

    total_wages = _q2(basic_wages + overtime_and_extra)
    return {
        "working_days": working_days,
        "unapproved_absent_days": unapproved_absent_days,
        "unapproved_half_days": unapproved_half_days,
        "basic_wages": basic_wages,
        "total_wages": total_wages,
        "coverage_test_wages": coverage_test_wages,
    }


def compute_esic_contributions(
    *,
    basic_wages: Decimal,
    total_wages: Decimal,
    working_days: int,
    coverage_test_wages: Decimal,
    esic_rate: Decimal,
    esic_empr_rate: Decimal | None,
    esic_wage_ceiling: Decimal | None,
    esic_disabled_ceiling: Decimal | None,
    esic_min_daily_wage_exempt: Decimal | None,
    is_disabled: bool = False,
    already_covered_in_period: bool = False,
) -> dict:
    """Compute ESIC coverage and ceiling-rounded employee/employer shares using exact Decimal math."""
    ceil_limit = (
        esic_disabled_ceiling
        if (is_disabled and esic_disabled_ceiling is not None)
        else (esic_wage_ceiling if esic_wage_ceiling is not None else Decimal("21000.00"))
    )
    covered = True if already_covered_in_period else (coverage_test_wages <= ceil_limit)

    if not covered or total_wages <= Decimal("0"):
        return {
            "covered": covered,
            "daily_wage": _q2(basic_wages / Decimal(working_days)) if working_days > 0 else Decimal("0.00"),
            "employee_share": Decimal("0"),
            "employer_share": Decimal("0") if esic_empr_rate is not None else None,
            "total": Decimal("0"),
        }

    daily_wage = (basic_wages / Decimal(working_days)) if working_days > 0 else Decimal("0.00")
    exempt_limit = esic_min_daily_wage_exempt if esic_min_daily_wage_exempt is not None else Decimal("176.00")

    if working_days <= 0 or daily_wage <= exempt_limit:
        emp = Decimal("0")
    else:
        emp = _ceil_rupee((total_wages * esic_rate) / Decimal("100"))

    empr = (
        _ceil_rupee((total_wages * esic_empr_rate) / Decimal("100"))
        if esic_empr_rate is not None
        else None
    )
    total = emp + (empr if empr is not None else Decimal("0"))
    return {
        "covered": True,
        "daily_wage": _q2(daily_wage),
        "employee_share": emp,
        "employer_share": empr,
        "total": total,
    }

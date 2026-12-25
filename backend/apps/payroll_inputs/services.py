import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Q

from apps.payroll_inputs.models import (
    DriverLoan,
    DriverSalaryPackage,
    InstallmentStatus,
    LoanRepaymentSchedule,
    TaxRegimeRule,
)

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
    if n < 1 or p <= Decimal("0") or annual_rate < Decimal("0"):
        raise ValueError("Loan requires installments >= 1, principal > 0, and non-negative interest_rate.")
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


def parse_effective_month(raw_val: str | date | None, default_today: date | None = None) -> date:
    """Parse YYYY-MM or YYYY-MM-DD into a month-start date (day=1)."""
    if isinstance(raw_val, date):
        return raw_val.replace(day=1)
    if raw_val and isinstance(raw_val, str):
        s = raw_val.strip()
        if len(s) == 7 and s[4] == "-":
            y, m = s.split("-")
            return date(int(y), int(m), 1)
        if len(s) >= 10:
            y, m, _ = s[:10].split("-")
            return date(int(y), int(m), 1)
    if default_today is None:
        from apps.chauffeur_management.attendance.rulebook import ist_today
        ref = ist_today()
    else:
        ref = default_today
    return ref.replace(day=1)


def ensure_not_past_month(effective_from: date) -> None:
    """Reject edits to any month strictly before the current IST month."""
    from apps.chauffeur_management.attendance.rulebook import ist_today

    current_month_start = ist_today().replace(day=1)
    if effective_from.replace(day=1) < current_month_start:
        raise ValueError("Past months are read-only and cannot be modified.")


def ensure_period_not_locked(
    effective_from: date,
    effective_to: date | None,
    *,
    driver_id: int | None = None,
    branch_id: int | None = None,
) -> None:
    """Reject edits to any month already frozen by a LOCKED, PUBLISHED, or PAID payroll run."""
    from apps.payroll_processing.models import PayrollLine, PayrollRun, PayrollRunStatus

    frozen = (PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED, PayrollRunStatus.PAID)
    eff_ym = effective_from.year * 100 + effective_from.month
    end_ym = (effective_to.year * 100 + effective_to.month) if effective_to else None

    if driver_id is not None:
        qs = PayrollLine.objects.filter(
            driver_id=driver_id,
            run__status__in=frozen,
            pay_month__gte=eff_ym,
        )
        if end_ym is not None:
            qs = qs.filter(pay_month__lt=end_ym)
        if qs.exists():
            raise ValueError("Cannot modify salary history for a month used by a locked payroll run.")

    if branch_id is not None:
        qs = PayrollRun.objects.filter(
            status__in=frozen,
            pay_month__gte=eff_ym,
        ).filter(Q(branch_id=branch_id) | Q(branch_id__isnull=True))
        if end_ym is not None:
            qs = qs.filter(pay_month__lt=end_ym)
        if qs.exists():
            raise ValueError("Cannot modify tax rule history for a month used by a locked payroll run.")


def get_effective_salary_packages_map(driver_ids: list[int], as_of: date) -> dict[int, DriverSalaryPackage]:
    """Bulk-load the effective DriverSalaryPackage per driver for the given month-start date."""
    if not driver_ids:
        return {}
    eff = as_of.replace(day=1)
    qs = (
        DriverSalaryPackage.objects.filter(driver_id__in=driver_ids, effective_from__lte=eff)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
        .order_by("driver_id", "-effective_from")
    )
    out: dict[int, DriverSalaryPackage] = {}
    for p in qs:
        if p.driver_id not in out:
            out[p.driver_id] = p
    return out


def validate_pt_slabs(slabs: list) -> list[dict]:
    """Validate and normalize PT slabs, rejecting overlapping ranges per gender."""
    if not isinstance(slabs, list):
        raise ValueError("pt_slabs must be a list.")
    normalized: list[dict] = []
    for idx, raw in enumerate(slabs):
        if not isinstance(raw, dict):
            raise ValueError(f"PT slab #{idx + 1} must be an object.")
        try:
            min_v = Decimal(str(raw.get("min_inr") if raw.get("min_inr") is not None else "0"))
            max_raw = raw.get("max_inr")
            max_v = Decimal(str(max_raw)) if max_raw not in (None, "") else None
            amt_v = Decimal(str(raw.get("amount_inr") if raw.get("amount_inr") is not None else "0"))
            feb_raw = raw.get("feb_amount_inr")
            feb_v = Decimal(str(feb_raw)) if feb_raw not in (None, "") else None
        except Exception:
            raise ValueError(f"PT slab #{idx + 1} has invalid numeric values.")
        if min_v < 0 or amt_v < 0 or (feb_v is not None and feb_v < 0):
            raise ValueError(f"PT slab #{idx + 1} amounts cannot be negative.")
        if max_v is not None and max_v < min_v:
            raise ValueError(f"PT slab #{idx + 1} max_inr must be >= min_inr.")
        gender = str(raw.get("gender") or "all").strip().lower()
        if gender not in ("all", "male", "female", "disabled"):
            raise ValueError(f"PT slab #{idx + 1} gender must be all, male, female, or disabled.")

        # Check overlap with already-validated slabs
        for prev in normalized:
            pg = prev["gender"]
            if gender == pg or gender == "all" or pg == "all":
                p_min = Decimal(str(prev["min_inr"]))
                p_max = Decimal(str(prev["max_inr"])) if prev["max_inr"] is not None else None
                # Ranges [min_v, max_v] and [p_min, p_max] overlap iff min_v <= p_max and p_min <= max_v
                cond1 = (p_max is None) or (min_v <= p_max)
                cond2 = (max_v is None) or (p_min <= max_v)
                if cond1 and cond2:
                    raise ValueError("Overlapping PT slabs are not allowed.")

        normalized.append({
            "min_inr": float(min_v),
            "max_inr": float(max_v) if max_v is not None else None,
            "amount_inr": float(amt_v),
            "feb_amount_inr": float(feb_v) if feb_v is not None else None,
            "gender": gender,
        })
    return normalized


def get_effective_tax_rules_map(branch_ids: list[int], as_of: date) -> dict[int, TaxRegimeRule]:
    """
    Bulk-load the effective TaxRegimeRule per branch for the given month-start date.
    Branches with >1 active rule covering `as_of` are excluded (treated as Tax rule missing until deduplicated).
    """
    if not branch_ids:
        return {}
    eff = as_of.replace(day=1)
    qs = (
        TaxRegimeRule.objects.filter(branch_id__in=branch_ids, is_active=True, effective_from__lte=eff)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
        .order_by("branch_id", "-effective_from")
    )
    by_branch: dict[int, list[TaxRegimeRule]] = {}
    for r in qs:
        if r.branch_id is not None:
            by_branch.setdefault(r.branch_id, []).append(r)
    return {bid: rules[0] for bid, rules in by_branch.items() if len(rules) == 1}


def get_duplicate_tax_rule_branches(as_of: date) -> list[dict]:
    """Return branches that have >1 active TaxRegimeRule covering `as_of`."""
    eff = as_of.replace(day=1)
    qs = (
        TaxRegimeRule.objects.select_related("branch")
        .filter(branch_id__isnull=False, is_active=True, effective_from__lte=eff)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
        .order_by("branch_id", "id")
    )
    by_branch: dict[int, list[TaxRegimeRule]] = {}
    for r in qs:
        by_branch.setdefault(r.branch_id, []).append(r)
    return [
        {
            "branch_id": bid,
            "branch_name": rules[0].branch.name if rules[0].branch_id else "",
            "rule_ids": [r.id for r in rules],
        }
        for bid, rules in by_branch.items()
        if len(rules) > 1
    ]


def upsert_effective_salary_package(
    driver,
    effective_from: date,
    updates: dict[str, Decimal],
    user,
) -> DriverSalaryPackage:
    """Create/update an effective-dated DriverSalaryPackage without overlapping ranges or locked history."""
    eff = effective_from.replace(day=1)
    ensure_not_past_month(eff)
    with transaction.atomic():
        qs = DriverSalaryPackage.objects.select_for_update().filter(driver=driver).order_by("effective_from")
        exact = qs.filter(effective_from=eff).first()
        if exact:
            ensure_period_not_locked(exact.effective_from, exact.effective_to, driver_id=driver.id)
            for k, v in updates.items():
                setattr(exact, k, v)
            exact.updated_by = user
            exact.save()
            return exact

        prev = (
            qs.filter(effective_from__lt=eff)
            .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
            .order_by("-effective_from")
            .first()
        )
        nxt = qs.filter(effective_from__gt=eff).order_by("effective_from").first()
        new_eff_to = nxt.effective_from if nxt else None

        ensure_period_not_locked(eff, new_eff_to, driver_id=driver.id)

        if prev:
            prev.effective_to = eff
            prev.save(update_fields=["effective_to", "updated_at"])

        defaults = {
            "wage_type": prev.wage_type if prev else "monthly",
            "basic": prev.basic if prev else Decimal("0.00"),
            "hra": prev.hra if prev else Decimal("0.00"),
            "convenience": prev.convenience if prev else Decimal("0.00"),
            "other_allowance": prev.other_allowance if prev else Decimal("0.00"),
            "overtime_rate": prev.overtime_rate if prev else Decimal("0.00"),
        }
        defaults.update(updates)
        return DriverSalaryPackage.objects.create(
            driver=driver,
            effective_from=eff,
            effective_to=new_eff_to,
            updated_by=user,
            **defaults,
        )


def upsert_effective_tax_rule(
    rule: TaxRegimeRule | None,
    effective_from: date,
    updates: dict,
    user,
    *,
    client_version: int | None = None,
) -> TaxRegimeRule:
    """Create/update an effective-dated TaxRegimeRule without overlapping ranges or locked history."""
    eff = effective_from.replace(day=1)
    ensure_not_past_month(eff)
    with transaction.atomic():
        if rule is not None:
            rule = TaxRegimeRule.objects.select_for_update(of=("self",)).select_related("branch").filter(id=rule.id, is_active=True).first()
            if not rule:
                raise LookupError("Tax rule not found.")
            if client_version is not None and int(client_version) != rule.version:
                raise PermissionError("This rule was updated by another session. Refresh and try again.")

            target_branch_id = updates.get("branch_id", rule.branch_id)
            if eff == rule.effective_from:
                ensure_period_not_locked(rule.effective_from, rule.effective_to, branch_id=rule.branch_id)
                for k, v in updates.items():
                    setattr(rule, k, v)
                rule.version += 1
                rule.updated_by = user
                rule.save()
                return rule

            if eff > rule.effective_from:
                ensure_period_not_locked(eff, rule.effective_to, branch_id=target_branch_id)
                old_eff_to = rule.effective_to
                rule.effective_to = eff
                rule.save(update_fields=["effective_to", "updated_at"])

                new_data = {
                    "branch_id": target_branch_id,
                    "branch_state": updates.get("branch_state", rule.branch_state),
                    "regime": updates.get("regime", rule.regime),
                    "pf_rate": updates.get("pf_rate", rule.pf_rate),
                    "pf_empr_rate": updates.get("pf_empr_rate", rule.pf_empr_rate),
                    "pf_wage_ceiling": updates.get("pf_wage_ceiling", rule.pf_wage_ceiling),
                    "pf_base": updates.get("pf_base", rule.pf_base),
                    "esic_rate": updates.get("esic_rate", rule.esic_rate),
                    "esic_empr_rate": updates.get("esic_empr_rate", rule.esic_empr_rate),
                    "esic_wage_ceiling": updates.get("esic_wage_ceiling", rule.esic_wage_ceiling),
                    "esic_disabled_ceiling": updates.get("esic_disabled_ceiling", rule.esic_disabled_ceiling),
                    "esic_min_daily_wage_exempt": updates.get("esic_min_daily_wage_exempt", rule.esic_min_daily_wage_exempt),
                    "esic_base": updates.get("esic_base", rule.esic_base),
                    "pt_config": updates.get("pt_config", rule.pt_config),
                    "pt_slabs": updates.get("pt_slabs", rule.pt_slabs),
                    "custom_cols": updates.get("custom_cols", rule.custom_cols),
                }
                return TaxRegimeRule.objects.create(
                    effective_from=eff,
                    effective_to=old_eff_to,
                    version=1,
                    is_active=True,
                    updated_by=user,
                    **new_data,
                )

        # New rule or earlier effective_from for a branch
        branch_id = updates.get("branch_id")
        nxt = None
        if branch_id:
            nxt = (
                TaxRegimeRule.objects.select_for_update()
                .filter(branch_id=branch_id, is_active=True, effective_from__gt=eff)
                .order_by("effective_from")
                .first()
            )
            prev = (
                TaxRegimeRule.objects.select_for_update()
                .filter(branch_id=branch_id, is_active=True, effective_from__lt=eff)
                .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
                .order_by("-effective_from")
                .first()
            )
            new_eff_to = nxt.effective_from if nxt else None
            ensure_period_not_locked(eff, new_eff_to, branch_id=branch_id)
            if prev:
                prev.effective_to = eff
                prev.save(update_fields=["effective_to", "updated_at"])
        else:
            new_eff_to = None
            ensure_period_not_locked(eff, None, branch_id=None)

        return TaxRegimeRule.objects.create(
            effective_from=eff,
            effective_to=new_eff_to,
            version=1,
            is_active=True,
            updated_by=user,
            **updates,
        )

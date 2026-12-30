import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from django.db import transaction
from django.db.models import Q, Sum

from apps.accounts.models import User
from apps.core.working_days import compute_working_days_and_leave_summary
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.chauffeur_management.attendance.rulebook import REVIEW_FLAG_MASK
from apps.chauffeur_management.leave.models import DriverLeave, OffdayAllowanceRule
from apps.payroll_processing.esic import (
    compute_esic_contributions,
    compute_working_days_and_esic_wages,
    esic_cycle_bounds,
)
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
    TaxRegimeRule,
)
from apps.payroll_inputs.services import (
    get_effective_salary_packages_map,
    get_effective_tax_rules_map,
    q2,
)
from apps.payroll_processing.models import (
    PayrollLine,
    PayrollRun,
    PayrollRunStatus,
    PayrollStageLog,
)


def calculate_pt_from_rules(
    gross_pay: Decimal,
    tax_rules: dict,
    gender: str,
    month_num: int,
    *,
    is_disabled: bool = False,
) -> Decimal:
    cfg = tax_rules.get("pt_config") or {}
    freq = str(cfg.get("frequency") or "Monthly").strip().lower()
    extra_month_name = str(cfg.get("extra_month") or "February").strip().lower()
    extra_month_map = {"february": 2, "march": 3, "none": None}
    extra_month_num = extra_month_map.get(extra_month_name, 2)

    if freq == "half-yearly" and month_num not in (6, 12):
        return Decimal("0.00")
    if freq == "yearly" and month_num != (extra_month_num or 3):
        return Decimal("0.00")

    slabs = tax_rules.get("pt_slabs") or []
    gen = (gender or "all").strip().lower()

    # If employee is disabled and rule has disabled-specific slabs, prefer those
    has_disabled_slabs = any(str(s.get("gender") or "").strip().lower() == "disabled" for s in slabs)
    target_gen = "disabled" if (is_disabled and has_disabled_slabs) else gen

    for slab in slabs:
        s_gen = (slab.get("gender") or "all").strip().lower()
        if s_gen != "all" and s_gen != target_gen:
            continue
        min_v = Decimal(str(slab.get("min_inr") or "0"))
        max_v = Decimal(str(slab.get("max_inr"))) if slab.get("max_inr") is not None else None
        if gross_pay >= min_v and (max_v is None or gross_pay <= max_v):
            if extra_month_num is not None and month_num == extra_month_num and slab.get("feb_amount_inr") is not None:
                return Decimal(str(slab["feb_amount_inr"]))
            return Decimal(str(slab.get("amount_inr") or "0"))
    return Decimal("0.00")


def _esic_cycle_bounds(year: int, month: int) -> tuple[date, int]:
    """Return (cycle_start_date, cycle_end_yyyymm) for Apr-Sep or Oct-Mar ESIC cycles."""
    if 4 <= month <= 9:
        return date(year, 4, 1), year * 100 + 9
    if month >= 10:
        return date(year, 10, 1), (year + 1) * 100 + 3
    return date(year - 1, 10, 1), year * 100 + 3


def _rule_requires_slabs_or_gender(tax_rule: TaxRegimeRule | None, raw_gender: str) -> tuple[bool, bool]:
    """Return (legacy_pct_unconverted, gender_missing_for_pt)."""
    if tax_rule is None:
        return False, False
    slabs = tax_rule.pt_slabs or []
    if not slabs:
        cfg = tax_rule.pt_config or {}
        if Decimal(str(cfg.get("rate") or "0")) > Decimal("0"):
            return True, False
        return False, False
    depends_on_gender = any(str(s.get("gender") or "all").strip().lower() in ("male", "female") for s in slabs)
    if depends_on_gender and not raw_gender:
        return False, True
    return False, False


def run_monthly_payroll(pay_month: int, branch_id: int | None, payroll_group_id: int | None, admin: User) -> PayrollRun:
    """
    Compute monthly payroll into PayrollRun + PayrollLine using effective-dated PostgreSQL
    DriverSalaryPackage and TaxRegimeRule records.
    """
    year, month = pay_month // 100, pay_month % 100
    days_in_month = calendar.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, days_in_month)
    cycle_start, cycle_end_ym = _esic_cycle_bounds(year, month)

    with transaction.atomic():
        run, created = PayrollRun.objects.select_for_update().get_or_create(
            pay_month=pay_month,
            branch_id=branch_id,
            payroll_group_id=payroll_group_id,
            defaults={"status": PayrollRunStatus.DRAFT, "created_by": admin},
        )
        if run.status in (
            PayrollRunStatus.VERIFIED,
            PayrollRunStatus.LOCKED,
            PayrollRunStatus.PUBLISHED,
            PayrollRunStatus.PAID,
        ):
            raise ValueError(
                f"Cannot reprocess a {run.status.lower()} payroll run."
                + (" Reopen the verified run first." if run.status == PayrollRunStatus.VERIFIED else "")
            )

        old_status = run.status
        run.lines.all().delete()

        drv_qs = Driver.objects.select_related("branch", "ride_category", "sensitive_profile").filter(
            is_active=True
        )
        if branch_id is not None:
            drv_qs = drv_qs.filter(branch_id=branch_id)
        drivers_list = list(drv_qs)
        driver_ids = [d.id for d in drivers_list]
        pkg_by_driver = get_effective_salary_packages_map(driver_ids, month_start)
        branch_ids_set = list({d.branch_id for d in drivers_list if d.branch_id is not None})
        tax_rules_by_branch = get_effective_tax_rules_map(branch_ids_set, month_start)

        offday_allowance_by_branch: dict[int, Decimal] = {}
        if branch_ids_set:
            oa_qs = (
                OffdayAllowanceRule.objects.filter(branch_id__in=branch_ids_set, effective_from__lte=month_start)
                .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=month_start))
                .order_by("branch_id", "-effective_from")
            )
            for oa in oa_qs:
                if oa.branch_id not in offday_allowance_by_branch:
                    offday_allowance_by_branch[oa.branch_id] = oa.offday_special_allowance

        month_holidays = list(HolidayList.objects.filter(date__range=(month_start, month_end)))
        leaves_by_driver: dict[int, list] = {}
        if driver_ids:
            for lv in DriverLeave.objects.filter(
                driver_id__in=driver_ids,
                from_date__lte=month_end,
                to_date__gte=month_start,
            ):
                leaves_by_driver.setdefault(lv.driver_id, []).append(lv)

        # Preload cycle-start / joining-month salary packages for ESIC eligibility checks
        driver_check_month: dict[int, date] = {}
        needed_check_months: set[date] = set()
        for drv in drivers_list:
            prof = getattr(drv, "sensitive_profile", None)
            hist_entry = ((prof.esic_period_history or {}).get(str(cycle_end_ym)) if prof else None) or {}
            if (
                hist_entry.get("covered")
                and hist_entry.get("covered_from_ym") is not None
                and int(hist_entry["covered_from_ym"]) < pay_month
            ):
                continue
            join_date = (
                prof.doj
                if (prof and prof.doj)
                else (drv.created_at.date() if getattr(drv, "created_at", None) else cycle_start)
            )
            cm = join_date.replace(day=1) if join_date > cycle_start else cycle_start
            driver_check_month[drv.id] = cm
            if cm != month_start:
                needed_check_months.add(cm)

        check_pkg_by_month: dict[date, dict] = {month_start: pkg_by_driver}
        for cm in needed_check_months:
            cm_driver_ids = [did for did, dcm in driver_check_month.items() if dcm == cm]
            check_pkg_by_month[cm] = get_effective_salary_packages_map(cm_driver_ids, cm)

        att_by_driver: dict[int, list] = {}
        reimb_total_by_driver: dict[int, Decimal] = {}
        reimb_ids_by_driver: dict[int, list[int]] = {}
        arrear_total_by_driver: dict[int, Decimal] = {}
        arrear_ids_by_driver: dict[int, list[int]] = {}
        loans_by_driver: dict[int, list] = {}
        held_driver_ids: set[int] = set()

        if driver_ids:
            for att in AttendanceMaster.objects.filter(
                driver_id__in=driver_ids, date__range=(month_start, month_end)
            ).order_by("driver_id", "date"):
                att_by_driver.setdefault(att.driver_id, []).append(att)

            for rc in ReimbursementClaim.objects.filter(
                driver_id__in=driver_ids, payout_pay_month=pay_month, status=ClaimStatus.APPROVED
            ).values("id", "driver_id", "approved_amount"):
                did = rc["driver_id"]
                reimb_total_by_driver[did] = q2(reimb_total_by_driver.get(did, Decimal("0.00")) + Decimal(str(rc["approved_amount"] or 0)))
                reimb_ids_by_driver.setdefault(did, []).append(rc["id"])

            for arr in PayrollArrear.objects.filter(
                driver_id__in=driver_ids, payout_pay_month=pay_month, status=ArrearStatus.PENDING
            ).values("id", "driver_id", "grand_total"):
                did = arr["driver_id"]
                arrear_total_by_driver[did] = q2(arrear_total_by_driver.get(did, Decimal("0.00")) + Decimal(str(arr["grand_total"] or 0)))
                arrear_ids_by_driver.setdefault(did, []).append(arr["id"])

            for inst in (
                LoanRepaymentSchedule.objects.select_related("loan")
                .filter(
                    loan__driver_id__in=driver_ids,
                    loan__status=LoanStatus.ACTIVE,
                    status=InstallmentStatus.SCHEDULED,
                    due_month__lte=pay_month,
                )
                .order_by("loan__driver_id", "due_month", "installment_no")
            ):
                loans_by_driver.setdefault(inst.loan.driver_id, []).append(inst)

            held_driver_ids = set(
                SalaryHold.objects.filter(
                    driver_id__in=driver_ids, effective_pay_month__lte=pay_month, status=HoldStatus.HELD
                ).values_list("driver_id", flat=True)
            )

        run_gross = Decimal("0.00")
        run_ded = Decimal("0.00")
        run_net = Decimal("0.00")
        driver_count = 0
        lines_to_create: list[PayrollLine] = []
        profiles_to_update: dict[int, EmployeeProfile] = {}

        for drv in drivers_list:
            pkg_obj = pkg_by_driver.get(drv.id)
            tax_rule = tax_rules_by_branch.get(drv.branch_id) if drv.branch_id is not None else None
            prof = getattr(drv, "sensitive_profile", None)
            raw_gender = (prof.gender or "").strip() if prof else ""
            legacy_pct, gender_missing = _rule_requires_slabs_or_gender(tax_rule, raw_gender)

            att_rows = att_by_driver.get(drv.id, [])

            def _is_unresolved(m: AttendanceMaster) -> bool:
                if m.status == "review" or m.flag_resolution == "pending":
                    return True
                return bool(m.is_flagged and (m.flag_mask & REVIEW_FLAG_MASK) != 0 and m.flag_resolution != "approved")

            pending_flagged_days = [
                {
                    "date": m.date.isoformat(),
                    "ot_hours": float(m.overtime_hours or 0),
                    "status": m.status,
                    "flag_mask": m.flag_mask,
                }
                for m in att_rows
                if _is_unresolved(m)
            ]
            pending_held_ot = q2(sum((Decimal(str(x["ot_hours"])) for x in pending_flagged_days), Decimal("0.00")))

            paid_rows = [m for m in att_rows if not _is_unresolved(m) and m.flag_resolution != "rejected"]
            present_days = sum(1 for m in paid_rows if m.status in ("present", "overtime"))
            half_day_count = sum(1 for m in paid_rows if m.status == "half_day")
            paid_offs_count = sum(
                1 for m in paid_rows if m.status == "holiday" and "off" in (m.note or "").lower()
            )
            holiday_days = sum(
                1 for m in paid_rows if m.status == "holiday" and "off" not in (m.note or "").lower()
            )
            absent_days = sum(1 for m in att_rows if m.status == "absent")
            leave_rows = leaves_by_driver.get(drv.id, [])
            working_info = compute_working_days_and_leave_summary(
                period_start=month_start,
                period_end=month_end,
                att_rows=att_rows,
                leave_rows=leave_rows,
            )
            working_days = max(0, working_info["working_days"] - len(pending_flagged_days))
            paid_days = Decimal(str(working_days))

            att_dates_set = {m.date for m in att_rows}
            marked_items = [
                {
                    "date": m.date.isoformat(),
                    "reason": (m.note or m.resolution_reason or "Flagged attendance pending review"),
                }
                for m in att_rows
                if _is_unresolved(m)
            ]
            for offset in range(days_in_month):
                d_cur = month_start + timedelta(days=offset)
                if d_cur not in att_dates_set:
                    marked_items.append({
                        "date": d_cur.isoformat(),
                        "reason": "Unmarked / No attendance record",
                    })
            marked_items.sort(key=lambda x: x["date"])

            sundays_count = sum(
                1 for offset in range(days_in_month) if (month_start + timedelta(days=offset)).weekday() == 6
            )
            ot_hours = q2(sum((Decimal(str(m.overtime_hours or 0)) for m in paid_rows if m.status in ("present", "overtime")), Decimal("0.00")))
            att_allowance = q2(sum((Decimal(str(m.allowance_amount or 0)) for m in paid_rows if m.status in ("present", "overtime")), Decimal("0.00")))

            approved_worked_offdays = sum(
                1 for m in paid_rows if m.status in ("present", "overtime") and m.worked_on_offday
            )
            # Month off-days cap H: Sundays (weekly off) + holidays applicable to this driver
            drv_holiday_dates = {
                h.date
                for h in month_holidays
                if h.is_national
                or (h.branch_id == drv.branch_id and (h.ride_category_id is None or h.ride_category_id == drv.ride_category_id))
            }
            month_offdays_count = sum(
                1
                for offset in range(days_in_month)
                if (month_start + timedelta(days=offset)).weekday() == 6
                or (month_start + timedelta(days=offset)) in drv_holiday_dates
            )
            duty_days_count = present_days + holiday_days
            offday_cap_breach = (
                approved_worked_offdays > month_offdays_count
                or duty_days_count > days_in_month
            )
            extra_days = 0 if offday_cap_breach else approved_worked_offdays
            offday_allowance_missing = (
                extra_days > 0 and (drv.branch_id not in offday_allowance_by_branch)
            )

            normal_present_days = max(0, present_days - approved_worked_offdays)
            ungranted_absent_days = round(
                float(working_info["unapproved_absent_days"]) + float(working_info["unapproved_half_days"]) * 0.5,
                2,
            )

            att_snapshot = {
                "days_in_month": days_in_month,
                "paid_days": float(paid_days),
                "present_days": present_days,
                "normal_present_days": normal_present_days,
                "worked_offday_count": approved_worked_offdays,
                "half_day_count": half_day_count,
                "paid_leave_days": float(working_info["availed_leave_days"]),
                "granted_absent_days": float(working_info["availed_leave_days"]),
                "unpaid_leave_days": int(working_info["unapproved_half_days"] // 2),
                "ungranted_absent_days": ungranted_absent_days,
                "paid_offs_count": paid_offs_count,
                "holiday_days": holiday_days,
                "sundays_count": sundays_count,
                "absent_days": absent_days,
                "marked_count": len(marked_items),
                "marked_items": marked_items,
                "ot_hours": float(ot_hours),
                "allowance": float(att_allowance),
                "extra_days": extra_days,
                "month_offdays_count": month_offdays_count,
                "offday_cap_breach": offday_cap_breach,
                "offday_allowance_missing": offday_allowance_missing,
                "pending_flagged_count": len(pending_flagged_days),
                "pending_flagged_dates": [x["date"] for x in pending_flagged_days],
                "pending_held_ot_hours": float(pending_held_ot),
                "pending_flagged_days": pending_flagged_days,
            }

            is_salary_missing = pkg_obj is None or Decimal(str(pkg_obj.basic or "0")) <= Decimal("0")
            is_tax_missing = (tax_rule is None) or legacy_pct or gender_missing
            if is_tax_missing:
                if tax_rule is None:
                    att_snapshot["tax_rule_missing_reason"] = "No tax rule configured for branch"
                elif legacy_pct:
                    att_snapshot["tax_rule_missing_reason"] = "PT slabs not configured"
                elif gender_missing:
                    att_snapshot["gender_missing"] = True
                    att_snapshot["tax_rule_missing_reason"] = "Driver gender missing for PT"
            if is_salary_missing or is_tax_missing:
                lines_to_create.append(
                    PayrollLine(
                        run=run,
                        pay_month=pay_month,
                        driver=drv,
                        branch_id=drv.branch_id,
                        ride_category_id=drv.ride_category_id,
                        days_pay=None,
                        att_gross_pay=None,
                        extra_allowances_total=None,
                        total_ot=None,
                        total_gross_payout=None,
                        total_deductions=None,
                        net_pay=None,
                        salary_missing=is_salary_missing,
                        tax_rule_missing=is_tax_missing,
                        package_snapshot={},
                        attendance_snapshot=att_snapshot,
                        is_stopped=False,
                    )
                )
                continue

            ratio = (paid_days / Decimal(days_in_month)) if days_in_month > 0 else Decimal("1")
            basic = q2(Decimal(str(pkg_obj.basic)) * ratio)
            hra = q2(Decimal(str(pkg_obj.hra)) * ratio)
            conv = q2(Decimal(str(pkg_obj.convenience)) * ratio)
            other = q2(Decimal(str(pkg_obj.other_allowance)) * ratio)
            days_pay = q2(basic + hra + conv + other)

            ot_rate = Decimal(str(pkg_obj.overtime_rate or "0"))
            total_ot = q2(ot_hours * ot_rate)

            pkg_snapshot = {
                "source": "postgresql",
                "components": {
                    "earnings": {
                        "basic": float(pkg_obj.basic),
                        "hra": float(pkg_obj.hra),
                        "conveyance": float(pkg_obj.convenience),
                        "other_allowance": float(pkg_obj.other_allowance),
                    },
                    "overtime": {
                        "ot_rate_per_hour": float(pkg_obj.overtime_rate),
                    },
                },
            }

            reimb_total = reimb_total_by_driver.get(drv.id, Decimal("0.00"))
            reimb_claim_ids = reimb_ids_by_driver.get(drv.id, [])
            arrear_total = arrear_total_by_driver.get(drv.id, Decimal("0.00"))
            arrear_ids = arrear_ids_by_driver.get(drv.id, [])

            pkg_total = (
                Decimal(str(pkg_obj.basic))
                + Decimal(str(pkg_obj.hra))
                + Decimal(str(pkg_obj.convenience))
                + Decimal(str(pkg_obj.other_allowance))
            )
            one_day_pay = q2(pkg_total / Decimal(days_in_month)) if days_in_month > 0 else Decimal("0.00")
            extra_days_amount = q2(Decimal(extra_days) * one_day_pay) if extra_days > 0 else Decimal("0.00")
            branch_offday_rate = offday_allowance_by_branch.get(drv.branch_id) if drv.branch_id is not None else None
            offday_allowance = (
                q2(Decimal(extra_days) * branch_offday_rate)
                if (extra_days > 0 and branch_offday_rate is not None)
                else Decimal("0.00")
            )

            att_gross_pay = q2(days_pay + att_allowance)
            extra_total = q2(reimb_total + arrear_total + extra_days_amount + offday_allowance)
            total_gross = q2(att_gross_pay + extra_total + total_ot)

            # 1. PF: on Basic, capped by pf_wage_ceiling if set, rounded to nearest rupee
            pf_cap = Decimal(str(tax_rule.pf_wage_ceiling)) if tax_rule.pf_wage_ceiling is not None else None
            pf_base_amt = min(basic, pf_cap) if pf_cap is not None else basic
            pf_emp = (pf_base_amt * Decimal(str(tax_rule.pf_rate)) / Decimal("100")).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
            pf_empr = (
                (pf_base_amt * Decimal(str(tax_rule.pf_empr_rate)) / Decimal("100")).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
                if tax_rule.pf_empr_rate is not None
                else None
            )

            # 2. ESIC working days, wages, coverage & contributions (Apr-Sep / Oct-Mar cycle lock)
            leave_rows = leaves_by_driver.get(drv.id, [])
            esic_wage_info = compute_working_days_and_esic_wages(
                days_in_month=days_in_month,
                month_start=month_start,
                month_end=month_end,
                att_rows=att_rows,
                leave_rows=leave_rows,
                basic=Decimal(str(pkg_obj.basic)),
                hra=Decimal(str(pkg_obj.hra)),
                convenience=Decimal(str(pkg_obj.convenience)),
                other_allowance=Decimal(str(pkg_obj.other_allowance)),
                overtime_and_extra=q2(total_ot + extra_total + att_allowance),
            )
            hist = dict(prof.esic_period_history or {}) if prof else {}
            hist_entry = hist.get(str(cycle_end_ym)) or {}
            if hist_entry:
                already_covered = bool(
                    hist_entry.get("covered")
                    and hist_entry.get("covered_from_ym") is not None
                    and int(hist_entry["covered_from_ym"]) < pay_month
                )
            else:
                already_covered = bool(prof and prof.esic_active_until == cycle_end_ym and prof.esic_is_eligible)
            if not already_covered:
                # Monthly worker: check cycle-start (or joining-month) full monthly salary if not yet evaluated
                cm = driver_check_month.get(drv.id, cycle_start)
                check_pkg = check_pkg_by_month.get(cm, {}).get(drv.id) or pkg_obj
                coverage_test_wages = (
                    Decimal(str(check_pkg.basic))
                    + Decimal(str(check_pkg.hra))
                    + Decimal(str(check_pkg.convenience))
                    + Decimal(str(check_pkg.other_allowance))
                )
            else:
                coverage_test_wages = esic_wage_info["coverage_test_wages"]

            esic_res = compute_esic_contributions(
                basic_wages=esic_wage_info["basic_wages"],
                total_wages=esic_wage_info["total_wages"],
                working_days=esic_wage_info["working_days"],
                coverage_test_wages=coverage_test_wages,
                esic_rate=Decimal(str(tax_rule.esic_rate)),
                esic_empr_rate=Decimal(str(tax_rule.esic_empr_rate)) if tax_rule.esic_empr_rate is not None else None,
                esic_wage_ceiling=Decimal(str(tax_rule.esic_wage_ceiling)) if tax_rule.esic_wage_ceiling is not None else Decimal("21000.00"),
                esic_disabled_ceiling=Decimal(str(tax_rule.esic_disabled_ceiling)) if tax_rule.esic_disabled_ceiling is not None else None,
                esic_min_daily_wage_exempt=Decimal(str(tax_rule.esic_min_daily_wage_exempt)) if tax_rule.esic_min_daily_wage_exempt is not None else Decimal("176.00"),
                is_disabled=bool(prof and prof.is_disabled),
                already_covered_in_period=already_covered,
            )
            esic_eligible = esic_res["covered"]
            esic_emp = esic_res["employee_share"]
            esic_empr = esic_res["employer_share"]
            if prof:
                prev_from = hist_entry.get("covered_from_ym") if hist_entry.get("covered") else None
                if esic_eligible:
                    new_from = min(int(prev_from), pay_month) if prev_from is not None else pay_month
                    hist[str(cycle_end_ym)] = {"covered": True, "covered_from_ym": new_from}
                else:
                    if prev_from is not None and int(prev_from) > pay_month:
                        # Re-running an earlier month that is not covered must not erase later coverage
                        pass
                    else:
                        hist[str(cycle_end_ym)] = {"covered": False, "covered_from_ym": None}
                prof.esic_period_history = hist
                if prof.esic_active_until is None or cycle_end_ym >= prof.esic_active_until:
                    prof.esic_is_eligible = esic_eligible
                    prof.esic_active_until = cycle_end_ym
                profiles_to_update[prof.pk] = prof

            pt = calculate_pt_from_rules(
                total_gross,
                {"pt_slabs": tax_rule.pt_slabs or [], "pt_config": tax_rule.pt_config or {}},
                raw_gender or "all",
                month,
                is_disabled=bool(prof and prof.is_disabled),
            )

            tax_snapshot = {
                "rule_id": tax_rule.id,
                "effective_from": tax_rule.effective_from.isoformat(),
                "pf_rate": float(tax_rule.pf_rate),
                "pf_empr_rate": float(tax_rule.pf_empr_rate) if tax_rule.pf_empr_rate is not None else None,
                "pf_wage_ceiling": float(tax_rule.pf_wage_ceiling) if tax_rule.pf_wage_ceiling is not None else None,
                "esic_rate": float(tax_rule.esic_rate),
                "esic_empr_rate": float(tax_rule.esic_empr_rate) if tax_rule.esic_empr_rate is not None else None,
                "esic_wage_ceiling": float(tax_rule.esic_wage_ceiling) if tax_rule.esic_wage_ceiling is not None else None,
                "esic_disabled_ceiling": float(tax_rule.esic_disabled_ceiling) if tax_rule.esic_disabled_ceiling is not None else None,
                "esic_min_daily_wage_exempt": float(tax_rule.esic_min_daily_wage_exempt) if tax_rule.esic_min_daily_wage_exempt is not None else None,
                "esic_eligible": esic_eligible,
                "esic_cycle_end_ym": cycle_end_ym,
            }

            is_stopped = drv.id in held_driver_ids
            statutory_ded = q2(pf_emp + esic_emp + pt)
            available_after_stat = max(Decimal("0.00"), q2(total_gross - statutory_ded))

            due_insts = loans_by_driver.get(drv.id, [])
            loan_ded = Decimal("0.00")
            deducted_inst_ids: list[int] = []
            if not is_stopped:
                for inst in due_insts:
                    if q2(loan_ded + inst.total_emi) <= available_after_stat:
                        loan_ded = q2(loan_ded + inst.total_emi)
                        deducted_inst_ids.append(inst.id)

            total_ded = q2(statutory_ded + loan_ded)
            net_pay = Decimal("0.00") if is_stopped else max(Decimal("0.00"), q2(total_gross - total_ded))

            breakdown_snapshot = {
                "att_salary": {
                    "basic": float(basic),
                    "hra": float(hra),
                    "conv": float(conv),
                    "other": float(other),
                },
                "allowances": {
                    "reimbursement": float(reimb_total),
                    "reimbursement_claim_ids": reimb_claim_ids,
                    "arrears": float(arrear_total),
                    "arrear_ids": arrear_ids,
                    "extra_days": extra_days,
                    "extra_days_amount": float(extra_days_amount),
                    "offday_allowance": float(offday_allowance),
                },
                "ot": {
                    "current_ot": float(total_ot),
                },
                "deductions": {
                    "pf_emp": float(pf_emp),
                    "pf_empr": float(pf_empr) if pf_empr is not None else None,
                    "esic_emp": float(esic_emp),
                    "esic_empr": float(esic_empr) if esic_empr is not None else None,
                    "pt": float(pt),
                    "loan": float(loan_ded),
                    "loan_installment_ids": deducted_inst_ids,
                    "loan_deferred": bool(due_insts and len(deducted_inst_ids) < len(due_insts)),
                },
                "esic": {
                    "working_days": esic_wage_info["working_days"],
                    "basic_wages": float(esic_wage_info["basic_wages"]),
                    "total_wages": float(esic_wage_info["total_wages"]),
                    "covered": esic_eligible,
                    "employee_share": float(esic_emp),
                    "employer_share": float(esic_empr) if esic_empr is not None else None,
                    "total": float(esic_res["total"]),
                },
            }

            lines_to_create.append(
                PayrollLine(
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
                    package_snapshot={"salary_config": pkg_snapshot, "tax_rules": tax_snapshot, "breakdown": breakdown_snapshot},
                    attendance_snapshot=att_snapshot,
                    is_stopped=is_stopped,
                )
            )

            driver_count += 1
            run_gross += total_gross
            run_ded += total_ded
            run_net += net_pay

        if lines_to_create:
            PayrollLine.objects.bulk_create(lines_to_create)
        if profiles_to_update:
            EmployeeProfile.objects.bulk_update(
                list(profiles_to_update.values()),
                ["esic_period_history", "esic_is_eligible", "esic_active_until"],
            )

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


def recalculate_unlocked_payroll_for_driver_month(driver_id: int, target_date: date) -> None:
    """Auto-recalculate any unlocked (DRAFT/COMPUTED) payroll run for the driver's month."""
    pay_month = target_date.year * 100 + target_date.month
    runs = list(
        PayrollRun.objects.select_related("created_by").filter(
            pay_month=pay_month,
            status__in=[PayrollRunStatus.DRAFT, PayrollRunStatus.COMPUTED],
            lines__driver_id=driver_id,
        ).distinct()
    )
    for run in runs:
        if run.created_by is not None:
            run_monthly_payroll(run.pay_month, run.branch_id, run.payroll_group_id, run.created_by)


def finalize_loan_deductions_for_locked_run(run: PayrollRun) -> None:
    """
    LN-2 / LN-3: Mark scheduled loan installments DEDUCTED and update loan balances
    only when a payroll run is LOCKED (never during COMPUTED draft runs, and never
    for salary_missing, tax_rule_missing, or is_stopped rows).
    """
    year = run.pay_month // 100
    month = run.pay_month % 100
    days_in_month = calendar.monthrange(year, month)[1]
    month_end = date(year, month, days_in_month)

    inst_ids: list[int] = []
    claim_ids: list[int] = []
    arrear_ids: list[int] = []
    for line in run.lines.filter(salary_missing=False, tax_rule_missing=False):
        breakdown = (line.package_snapshot or {}).get("breakdown") or {}
        allowances = breakdown.get("allowances") or {}
        claim_ids.extend(int(i) for i in (allowances.get("reimbursement_claim_ids") or []))
        arrear_ids.extend(int(i) for i in (allowances.get("arrear_ids") or []))
        if not line.is_stopped:
            ids = breakdown.get("deductions", {}).get("loan_installment_ids") or []
            inst_ids.extend(int(i) for i in ids)

    if claim_ids:
        ReimbursementClaim.objects.filter(id__in=claim_ids, status=ClaimStatus.APPROVED).update(status=ClaimStatus.PAID)
    if arrear_ids:
        PayrollArrear.objects.filter(id__in=arrear_ids, status=ArrearStatus.PENDING).update(status=ArrearStatus.DISBURSED)

    if not inst_ids:
        return

    insts = list(
        LoanRepaymentSchedule.objects.select_for_update()
        .select_related("loan")
        .filter(id__in=inst_ids, status=InstallmentStatus.SCHEDULED)
        .order_by("due_month", "installment_no")
    )
    for inst in insts:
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

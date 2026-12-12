from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q

from apps.attendance.models import AttendanceConfig, AttendanceMaster, DriverLeave, HolidayList
from apps.categories.models import parse_working_hours_to_decimal
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus

IST = ZoneInfo("Asia/Kolkata")
CONFIG_CACHE_KEY = "attendance:configs:all"
CONFIG_CACHE_TTL = 120


def ist_today() -> date:
    return datetime.now(IST).date()


def invalidate_attendance_config_cache() -> None:
    cache.delete(CONFIG_CACHE_KEY)


def _get_all_configs() -> list[AttendanceConfig]:
    cached = cache.get(CONFIG_CACHE_KEY)
    if cached is not None:
        return cached
    configs = list(AttendanceConfig.objects.all())
    cache.set(CONFIG_CACHE_KEY, configs, timeout=CONFIG_CACHE_TTL)
    return configs


def _parse_hhmm(val: str | None, fallback: time) -> time:
    if not val:
        return fallback
    try:
        parts = str(val).strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return fallback


def resolve_driver_config(driver: Driver) -> dict:
    """
    Resolve attendance config hierarchy: global -> branch -> category (by ID or name) -> driver.
    Cached via Redis to avoid AttendanceConfig.objects.all() DB hits on every request.
    """
    resolved = {
        "default_shift_start": driver.reporting_from or "09:00",
        "default_shift_end": driver.reporting_to or "18:00",
        "default_duty_hours": (
            driver.category.duty_hours
            if driver.category_id and driver.category.duty_hours is not None
            else (parse_working_hours_to_decimal(driver.working_hours_display) or Decimal("9.00"))
        ),
        "start_window_mins": 10,
        "evaluation_grace_mins": 60,
        "allowed_shortfall_mins": 15,
        "overtime_review_threshold_mins": 120,
        "auto_close_after_shift_end_mins": 300,
        "geofence_radius_m": 100.0,
        "standing_grace_mins": 0,
        "weekly_off_days": [6],
        "supervisor_max_delay_mins": 30,
        "supervisor_max_shortfall_mins": 60,
        "flags_requiring_escalation": [],
        "offday_pay_rule": "extra_duty",
        "r_payroll_treatment": "blocked",
    }

    configs = _get_all_configs()
    by_scope = {(c.scope, str(c.scope_id) if c.scope_id is not None else None): c for c in configs}

    layers = [by_scope.get(("global", None)) or by_scope.get(("global", ""))]
    if driver.branch_id:
        layers.append(by_scope.get(("branch", str(driver.branch_id))))
    if driver.category_id:
        layers.append(by_scope.get(("category", str(driver.category_id))))
    if driver.ride_category:
        layers.append(by_scope.get(("category", driver.ride_category)))
    layers.append(by_scope.get(("driver", str(driver.id))))

    for cfg in layers:
        if not cfg:
            continue
        for k in (
            "default_shift_start",
            "default_shift_end",
            "default_duty_hours",
            "start_window_mins",
            "evaluation_grace_mins",
            "allowed_shortfall_mins",
            "overtime_review_threshold_mins",
            "auto_close_after_shift_end_mins",
            "geofence_radius_m",
            "standing_grace_mins",
            "weekly_off_days",
            "supervisor_max_delay_mins",
            "supervisor_max_shortfall_mins",
            "flags_requiring_escalation",
            "offday_pay_rule",
            "r_payroll_treatment",
        ):
            val = getattr(cfg, k, None)
            if val is not None and val != "":
                resolved[k] = val
    return resolved


def is_weekly_off(target_date: date, cfg: dict) -> bool:
    off_days = cfg.get("weekly_off_days")
    if not isinstance(off_days, list) or not off_days:
        off_days = [6]
    return target_date.weekday() in [int(d) for d in off_days]


def compute_day_allowances(driver: Driver, status_val: str) -> tuple[Decimal, list[dict]]:
    if status_val != "present" or not driver.category_id:
        return Decimal("0.00"), []
    raw = driver.category.allowances or []
    total = Decimal("0.00")
    details = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        amt = Decimal(str(item.get("amount", 0) or 0))
        total += amt
        details.append({"name": item.get("name", "Allowance"), "amount": float(amt)})
    return total.quantize(Decimal("0.01")), details


def inspect_driver_day_constraints(driver: Driver, target_date: date) -> dict:
    """
    9-Rule Configurable Attendance Constraint Engine (strictly READ-ONLY dry-run).
    Never mutates or flushes DB state.

    Rules evaluated:
      1. NO_SHIFT            - No shift punched on a working day
      2. MISSING_PUNCH_OUT   - Open / auto-closed shift without explicit punch-out
      3. MOCK_GPS            - Mocked location detected on punch-in or punch-out
      4. GPS_LOW_ACCURACY    - GPS accuracy exceeds GPS_ACCURACY_LIMIT_M or flagged
      5. LATE_PUNCH_IN       - Punch-in later than reporting_from + start_window_mins
      6. EARLY_PUNCH_OUT     - Punch-out earlier than reporting_to - start_window_mins
      7. SHORTFALL_HOURS     - Worked hours < duty_hours - allowed_shortfall_mins
      8. OFFDAY_WORKED       - Shift punched on weekly off or holiday
      9. ESCALATION_CHECK    - Delay/shortfall exceeds supervisor limits or escalation flags
    """
    cfg = resolve_driver_config(driver)
    shifts = list(
        ShiftPunch.objects.filter(driver=driver, business_date=target_date)
        .exclude(status=ShiftStatus.CANCELLED)
        .order_by("shift_no")
    )
    holiday_q = Q(categories__isnull=True, branch__isnull=True) | Q(branch_id=driver.branch_id)
    if driver.category_id:
        holiday_q |= Q(categories__id=driver.category_id)
    has_holiday = HolidayList.objects.filter(holiday_q, date=target_date).exists()
    has_leave = DriverLeave.objects.filter(driver=driver, date=target_date, status="approved").exists()
    off_day = is_weekly_off(target_date, cfg)

    failures: list[dict] = []
    warnings: list[dict] = []
    total_hours = Decimal("0.00")
    duty_minutes = 0
    overtime_minutes = 0
    before_s_mins = 0
    requires_escalation = False
    gps_limit = float(cfg.get("gps_accuracy_limit_m") or 50.0)
    mock_always_review = bool(cfg.get("mock_gps_always_review", True))
    has_mock_gps = False
    has_low_accuracy = False

    sched_start_t = _parse_hhmm(cfg.get("default_shift_start"), time(9, 0))
    sched_start_dt = datetime.combine(target_date, sched_start_t, tzinfo=IST)
    req_hours = Decimal(str(cfg["default_duty_hours"]))
    required_duty_mins = int(round(float(req_hours) * 60))
    sched_end_duty_dt = sched_start_dt + timedelta(minutes=required_duty_mins)

    start_window = int(cfg.get("start_window_mins") or 10)
    standing_grace = int(cfg.get("standing_grace_mins") or 0)
    sup_max_delay = int(cfg.get("supervisor_max_delay_mins") or 30)
    sup_max_shortfall = int(cfg.get("supervisor_max_shortfall_mins") or 60)
    escalation_flags = set(cfg.get("flags_requiring_escalation") or [])

    if not shifts:
        # Rule 1: NO_SHIFT
        if not has_holiday and not has_leave and not off_day:
            failures.append({"rule": 1, "code": "NO_SHIFT", "message": "No shift punched for this working date.", "hard": True})
    else:
        has_open = False
        for s in shifts:
            # Rule 2: MISSING_PUNCH_OUT / AUTO_CLOSED / OPEN
            if s.status == ShiftStatus.OPEN:
                has_open = True
                warnings.append({"rule": 2, "code": "SHIFT_OPEN", "message": "Shift is still open.", "hard": False})
            elif s.status == ShiftStatus.AUTO_CLOSED:
                failures.append({"rule": 2, "code": "AUTO_CLOSED_SHIFT", "message": "Shift was auto-closed without explicit punch-out.", "hard": True})
            elif not s.punch_out_at:
                failures.append({"rule": 2, "code": "MISSING_PUNCH_OUT", "message": "Shift has no punch-out timestamp.", "hard": True})

            # Rule 3: MOCK_GPS
            if s.in_is_mocked or s.out_is_mocked:
                has_mock_gps = True

            # Rule 4: GPS_LOW_ACCURACY
            in_bad_acc = s.in_accuracy_m is not None and float(s.in_accuracy_m) > gps_limit
            out_bad_acc = s.out_accuracy_m is not None and float(s.out_accuracy_m) > gps_limit
            if (s.in_flagged and not s.in_is_mocked) or (s.out_flagged and not s.out_is_mocked) or in_bad_acc or out_bad_acc:
                has_low_accuracy = True

            expected_cat = driver.category.name if driver.category_id else driver.ride_category
            if s.category and expected_cat and s.category.strip().lower() != expected_cat.strip().lower():
                warnings.append({"rule": 8, "code": "CATEGORY_MISMATCH", "message": f"Shift category '{s.category}' differs from assigned '{expected_cat}'.", "hard": False})

            if s.punch_out_at and s.punch_in_at:
                hrs = Decimal(str((s.punch_out_at - s.punch_in_at).total_seconds() / 3600.0)).quantize(Decimal("0.01"))
                total_hours += hrs

                p_in = (s.punch_in_at if s.punch_in_at.tzinfo else s.punch_in_at.replace(tzinfo=ZoneInfo("UTC"))).astimezone(IST)
                p_out = (s.punch_out_at if s.punch_out_at.tzinfo else s.punch_out_at.replace(tzinfo=ZoneInfo("UTC"))).astimezone(IST)
                eff_in = max(p_in, sched_start_dt)
                if s.status == ShiftStatus.AUTO_CLOSED:
                    eff_out = min(p_out, sched_end_duty_dt)
                    if eff_out > eff_in:
                        duty_minutes += int(round((eff_out - eff_in).total_seconds() / 60.0))
                else:
                    if p_in < sched_start_dt:
                        before_end = min(p_out, sched_start_dt)
                        if before_end > p_in:
                            before_s_mins += int(round((before_end - p_in).total_seconds() / 60.0))
                    if p_out > eff_in:
                        duty_minutes += int(round((p_out - eff_in).total_seconds() / 60.0))

            expected_cat = driver.category.name if driver.category_id else (driver.default_category or driver.ride_category)
            if expected_cat and s.category and s.category.strip().lower() != expected_cat.strip().lower():
                warnings.append({
                    "rule": 8,
                    "code": "CATEGORY_MISMATCH",
                    "message": f"Shift category '{s.category}' differs from assigned category '{expected_cat}'.",
                    "hard": False,
                })

        # Rule 5: LATE_PUNCH_IN (against first shift in IST)
        first_in = shifts[0].punch_in_at
        if first_in:
            first_in_ist = (first_in if first_in.tzinfo else first_in.replace(tzinfo=ZoneInfo("UTC"))).astimezone(IST)
            sched_start_t = _parse_hhmm(cfg.get("default_shift_start"), time(9, 0))
            sched_start_dt = datetime.combine(target_date, sched_start_t, tzinfo=IST)
            delay_mins = (first_in_ist - sched_start_dt).total_seconds() / 60.0
            if delay_mins > (start_window + standing_grace):
                failures.append({
                    "rule": 5,
                    "code": "LATE_PUNCH_IN",
                    "message": f"Punched in {int(delay_mins)}m late (allowed {start_window + standing_grace}m).",
                    "hard": True,
                })
                if delay_mins > sup_max_delay:
                    requires_escalation = True

        # Rule 6: EARLY_PUNCH_OUT (against last closed shift in IST)
        closed_outs = [s.punch_out_at for s in shifts if s.punch_out_at is not None]
        if closed_outs:
            last_out = max(closed_outs)
            last_out_ist = (last_out if last_out.tzinfo else last_out.replace(tzinfo=ZoneInfo("UTC"))).astimezone(IST)
            sched_end_t = _parse_hhmm(cfg.get("default_shift_end"), time(18, 0))
            sched_end_dt = datetime.combine(target_date, sched_end_t, tzinfo=IST)
            # Handle overnight shifts where end < start
            if sched_end_t <= _parse_hhmm(cfg.get("default_shift_start"), time(9, 0)):
                sched_end_dt += timedelta(days=1)
            early_mins = (sched_end_dt - last_out_ist).total_seconds() / 60.0
            if early_mins > start_window:
                failures.append({
                    "rule": 6,
                    "code": "EARLY_PUNCH_OUT",
                    "message": f"Punched out {int(early_mins)}m early (allowed {start_window}m).",
                    "hard": True,
                })

        overtime_minutes = before_s_mins + max(0, duty_minutes - required_duty_mins)

        # Rule 7: SHORTFALL_HOURS (uses duty_minutes)
        allowed_shortfall_mins = int(cfg.get("allowed_shortfall_mins") or 15)
        duty_incomplete = not has_open and duty_minutes < (required_duty_mins - allowed_shortfall_mins)
        if duty_incomplete:
            actual_shortfall_mins = required_duty_mins - duty_minutes
            failures.append({
                "rule": 7,
                "code": "SHORTFALL_HOURS",
                "message": f"Worked {duty_minutes}m duty, required {required_duty_mins}m (allowed shortfall {allowed_shortfall_mins}m).",
                "hard": True,
            })
            if actual_shortfall_mins > sup_max_shortfall:
                requires_escalation = True

        # Rule 3: MOCK_GPS
        if has_mock_gps:
            if mock_always_review or duty_incomplete:
                failures.append({"rule": 3, "code": "MOCK_GPS", "message": "Mock GPS location detected.", "hard": True})
            else:
                warnings.append({"rule": 3, "code": "MOCK_GPS", "message": "Mock GPS location detected.", "hard": False})

        # Rule 4: GPS_LOW_ACCURACY
        if has_low_accuracy:
            if duty_incomplete:
                failures.append({"rule": 4, "code": "GPS_LOW_ACCURACY", "message": f"GPS accuracy exceeded {gps_limit}m limit.", "hard": True})
            else:
                warnings.append({"rule": 4, "code": "GPS_LOW_ACCURACY", "message": f"GPS accuracy exceeded {gps_limit}m limit.", "hard": False})

        # Rule 10: OVERTIME_EXCESS
        overtime_threshold_mins = int(cfg.get("overtime_review_threshold_mins") or 120)
        if overtime_minutes > overtime_threshold_mins:
            failures.append({
                "rule": 10,
                "code": "OVERTIME_EXCESS",
                "message": f"Overtime {overtime_minutes}m exceeded threshold {overtime_threshold_mins}m.",
                "hard": True,
            })

        # Rule 8: OFFDAY_WORKED
        if off_day or has_holiday:
            failures.append({
                "rule": 8,
                "code": "OFFDAY_WORKED",
                "message": f"Worked on off-day/holiday (pay rule: {cfg.get('offday_pay_rule', 'extra_duty')}).",
                "hard": True,
            })

    # Rule 9: ESCALATION_CHECK
    if any(f["code"] in escalation_flags for f in failures):
        requires_escalation = True

    return {
        "driver_id": driver.id,
        "date": target_date.isoformat(),
        "worked_hours": float(total_hours),
        "duty_minutes": duty_minutes,
        "overtime_minutes": overtime_minutes,
        "required_hours": float(cfg["default_duty_hours"]),
        "is_weekly_off": off_day,
        "is_holiday": has_holiday,
        "is_on_leave": has_leave,
        "requires_escalation": requires_escalation,
        "failures": failures,
        "warnings": warnings,
        "can_mark_present": len(failures) == 0,
    }


def evaluate_driver_day_attendance(driver: Driver, target_date: date, force_reevaluate: bool = False) -> AttendanceMaster:
    """Evaluates and persists AttendanceMaster for (driver, target_date) unless locked_by_override."""
    existing = AttendanceMaster.objects.filter(driver=driver, date=target_date).first()
    if existing and existing.locked_by_override and not force_reevaluate:
        return existing

    inspection = inspect_driver_day_constraints(driver, target_date)
    has_open = any(w["code"] == "SHIFT_OPEN" for w in inspection["warnings"])
    worked = Decimal(str(inspection["worked_hours"]))

    if inspection["is_holiday"] and worked == 0:
        new_status = "holiday"
    elif inspection["is_on_leave"] and worked == 0:
        new_status = "absent"
    elif inspection["is_weekly_off"] and worked == 0:
        new_status = "weekly_off"
    elif has_open:
        new_status = "review"
    elif inspection["can_mark_present"] and worked > 0:
        new_status = "present"
    elif worked > 0:
        new_status = "review"
    else:
        new_status = "absent"

    covered_by_leave = bool(new_status == "absent" and inspection["is_on_leave"])
    allowance_amt, allowance_details = compute_day_allowances(driver, new_status)
    reason_codes = [f["code"] for f in inspection["failures"]]

    obj, _ = AttendanceMaster.objects.update_or_create(
        driver=driver,
        date=target_date,
        defaults={
            "status": new_status,
            "covered_by_leave": covered_by_leave,
            "worked_on_offday": bool((inspection["is_weekly_off"] or inspection["is_holiday"]) and worked > 0),
            "duty_hours_worked": worked,
            "duty_minutes": inspection["duty_minutes"],
            "overtime_minutes": inspection["overtime_minutes"],
            "allowance_amount": allowance_amt,
            "allowance_details": allowance_details,
            "reason_codes": reason_codes,
            "flags": inspection["failures"],
            "auto_marked": True,
            "is_in_progress": has_open,
            "evaluated_at": datetime.now(IST),
        },
    )
    return obj

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from django.db.models import Q
from pymongo.errors import PyMongoError

from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.categories.models import parse_working_hours_to_decimal
from apps.core.mongo import DEFAULT_ATTENDANCE_RULES, invalidate_attendance_config_cache, resolve_attendance_config
from apps.drivers.models import Driver
from apps.chauffeur_management.leave.models import DriverLeave
from apps.shifts.models import ShiftPunch, ShiftStatus

IST = ZoneInfo("Asia/Kolkata")

# Bitmask constants for AttendanceMaster.flag_mask
FLAG_LATE_IN = 1 << 0
FLAG_EARLY_OUT = 1 << 1
FLAG_SHORTFALL = 1 << 2
FLAG_MOCK_GPS = 1 << 3
FLAG_LOW_ACCURACY = 1 << 4
FLAG_MISSING_PUNCH_OUT = 1 << 5
FLAG_OVERTIME = 1 << 6
FLAG_WORKED_ON_OFFDAY = 1 << 7

REVIEW_FLAG_MASK = FLAG_MOCK_GPS | FLAG_MISSING_PUNCH_OUT | FLAG_SHORTFALL


def ist_today() -> date:
    return datetime.now(IST).date()


def _parse_hhmm(val: str | None, fallback: time) -> time:
    if not val:
        return fallback
    try:
        parts = str(val).strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return fallback


def resolve_driver_config(driver: Driver) -> dict:
    """Resolve MongoDB hierarchical attendance_configs + RideCategory/Driver overrides."""
    try:
        cfg = resolve_attendance_config(driver)
    except PyMongoError:
        cfg = dict(DEFAULT_ATTENDANCE_RULES)

    cat = getattr(driver, "ride_category", None)
    if cat:
        if cat.reporting_from:
            cfg["default_shift_start"] = cat.reporting_from
        if cat.reporting_to:
            cfg["default_shift_end"] = cat.reporting_to
        if cat.duty_hours is not None:
            cfg["default_duty_hours"] = float(cat.duty_hours)
        elif cat.working_hours_display:
            parsed = parse_working_hours_to_decimal(cat.working_hours_display)
            if parsed is not None:
                cfg["default_duty_hours"] = float(parsed)

    if driver.custom_reporting_from:
        cfg["default_shift_start"] = driver.custom_reporting_from
    if driver.custom_reporting_to:
        cfg["default_shift_end"] = driver.custom_reporting_to
    if driver.custom_reporting_from and driver.custom_reporting_to:
        start_t = _parse_hhmm(driver.custom_reporting_from, time(9, 0))
        end_t = _parse_hhmm(driver.custom_reporting_to, time(18, 0))
        start_mins = start_t.hour * 60 + start_t.minute
        end_mins = end_t.hour * 60 + end_t.minute
        if end_mins <= start_mins:
            end_mins += 24 * 60
        cfg["default_duty_hours"] = round((end_mins - start_mins) / 60.0, 4)

    cfg.setdefault("default_shift_start", "09:00")
    cfg.setdefault("default_shift_end", "18:00")
    cfg.setdefault("default_duty_hours", 9.0)
    return cfg


def compute_day_allowances(driver: Driver, target_date: date, duty_minutes: int, worked_on_offday: bool) -> tuple[Decimal, list[dict]]:
    cat = getattr(driver, "ride_category", None)
    if not cat or not isinstance(cat.allowances, list):
        return Decimal("0.00"), []
    total = Decimal("0.00")
    details = []
    for item in cat.allowances:
        if not isinstance(item, dict):
            continue
        amt = Decimal(str(item.get("amount") or "0"))
        if amt <= 0:
            continue
        total += amt
        details.append({"name": item.get("name", "Allowance"), "amount": float(amt)})
    return total.quantize(Decimal("0.01")), details


def evaluate_driver_day_attendance(
    driver: Driver,
    target_date: date,
    force_reevaluate: bool = False,
    punch_changed: bool = False,
) -> AttendanceMaster:
    existing = AttendanceMaster.objects.filter(driver=driver, date=target_date).first()
    had_decision = bool(
        existing and (existing.locked_by_override or existing.flag_resolution in ("approved", "rejected"))
    )
    if had_decision and not punch_changed:
        return existing

    cfg = resolve_driver_config(driver)
    shifts = list(
        ShiftPunch.objects.filter(driver=driver, business_date=target_date)
        .exclude(status=ShiftStatus.CANCELLED)
        .order_by("shift_no")
    )

    has_holiday = HolidayList.objects.filter(date=target_date).filter(
        Q(is_national=True)
        | Q(branch_id=driver.branch_id, ride_category__isnull=True)
        | Q(branch_id=driver.branch_id, ride_category_id=driver.ride_category_id)
    ).exists()

    has_leave = DriverLeave.objects.filter(
        driver=driver,
        from_date__lte=target_date,
        to_date__gte=target_date,
        status__in=["approved", "availed"],
    ).exists()

    is_weekly_off = target_date.weekday() in (cfg.get("weekly_off_days") or [6])
    is_offday = has_holiday or is_weekly_off

    flag_mask = 0
    duty_mins = 0
    ot_mins = 0
    worked_on_offday = False

    if not shifts:
        if has_leave:
            status_val = "holiday"
            covered_by_leave = True
        elif is_offday:
            status_val = "holiday"
            covered_by_leave = False
        else:
            status_val = "absent"
            covered_by_leave = False
    else:
        covered_by_leave = False
        req_mins = int(round(float(cfg.get("default_duty_hours") or 9.0) * 60))
        grace_mins = int(cfg.get("evaluation_grace_mins") or 60)
        shortfall_allowed = int(cfg.get("allowed_shortfall_mins") or 15)
        sched_start = datetime.combine(target_date, _parse_hhmm(cfg.get("default_shift_start"), time(9, 0)), tzinfo=IST)

        has_auto_closed = False
        for s in shifts:
            if s.in_is_mocked or s.out_is_mocked:
                flag_mask |= FLAG_MOCK_GPS
            if s.in_flagged or s.out_flagged:
                flag_mask |= FLAG_LOW_ACCURACY
            if s.punch_in_at.astimezone(IST) > sched_start + timedelta(minutes=grace_mins):
                flag_mask |= FLAG_LATE_IN
            if s.status == ShiftStatus.AUTO_CLOSED:
                has_auto_closed = True
                flag_mask |= FLAG_MISSING_PUNCH_OUT
            if s.punch_out_at:
                duty_mins += max(0, int((s.punch_out_at - s.punch_in_at).total_seconds() // 60))
            else:
                flag_mask |= FLAG_MISSING_PUNCH_OUT

        if has_auto_closed:
            ot_mins = 0
        elif duty_mins > req_mins:
            ot_mins = duty_mins - req_mins
            flag_mask |= FLAG_OVERTIME
        elif not is_offday and duty_mins < max(0, req_mins - shortfall_allowed) and (flag_mask & FLAG_MISSING_PUNCH_OUT) == 0:
            flag_mask |= FLAG_SHORTFALL

        if is_offday:
            worked_on_offday = True
            flag_mask |= FLAG_WORKED_ON_OFFDAY

        status_val = "review" if (flag_mask & REVIEW_FLAG_MASK) else (
            "overtime" if ot_mins > 0 else "present"
        )

    duty_hours = (Decimal(duty_mins) / Decimal("60")).quantize(Decimal("0.01"))
    ot_hours = (Decimal(ot_mins) / Decimal("60")).quantize(Decimal("0.01"))
    allowance_amt, allowance_details = compute_day_allowances(driver, target_date, duty_mins, worked_on_offday)

    defaults = {
        "branch_id": driver.branch_id,
        "status": status_val,
        "covered_by_leave": covered_by_leave,
        "worked_on_offday": worked_on_offday,
        "duty_hours_worked": duty_hours,
        "overtime_hours": ot_hours,
        "allowance_amount": allowance_amt if allowance_amt > 0 else Decimal("0.00"),
        "allowance_details": allowance_details if allowance_amt > 0 else None,
        "is_flagged": flag_mask != 0,
        "flag_mask": flag_mask,
        "flag_resolution": "pending" if status_val == "review" else None,
        "auto_marked": True,
        "evaluated_at": datetime.now(IST),
    }

    if punch_changed and had_decision:
        defaults["status"] = "review"
        defaults["is_flagged"] = True
        defaults["flag_resolution"] = "pending"
        defaults["locked_by_override"] = False
        defaults["resolved_by"] = None
        defaults["resolved_at"] = None
        defaults["resolution_reason"] = None

    master, _ = AttendanceMaster.objects.update_or_create(
        driver=driver,
        date=target_date,
        defaults=defaults,
    )
    from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month
    recalculate_unlocked_payroll_for_driver_month(driver.id, target_date)
    return master

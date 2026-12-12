from datetime import datetime, time, timedelta, timezone as dt_timezone
from decimal import Decimal

from apps.attendance.rulebook import IST, _parse_hhmm, evaluate_driver_day_attendance, resolve_driver_config
from apps.shifts.models import ShiftPunch, ShiftStatus


def get_scheduled_shift_end_and_cutoff(shift: ShiftPunch, cfg: dict | None = None) -> tuple[datetime, datetime]:
    """Return (scheduled_shift_end, auto_close_cutoff) in IST for a shift."""
    if cfg is None:
        cfg = resolve_driver_config(shift.driver)
    sched_start_t = _parse_hhmm(cfg.get("default_shift_start"), time(9, 0))
    sched_start_dt = datetime.combine(shift.business_date, sched_start_t, tzinfo=IST)
    req_hours = Decimal(str(cfg.get("default_duty_hours") or "9.00"))
    required_duty_mins = int(round(float(req_hours) * 60))
    sched_end_dt = sched_start_dt + timedelta(minutes=required_duty_mins)
    raw_grace = cfg.get("auto_close_after_shift_end_mins")
    grace_mins = int(raw_grace) if raw_grace is not None else 300
    return sched_end_dt, sched_end_dt + timedelta(minutes=grace_mins)


def auto_close_shift_if_stale(shift: ShiftPunch, now_utc: datetime | None = None) -> bool:
    """
    Auto-close an OPEN shift once now > scheduled shift end + auto_close_after_shift_end_mins.
    Sets punch_out_at to scheduled shift end (no overtime) and re-evaluates attendance.
    """
    if shift.status != ShiftStatus.OPEN:
        return False
    if now_utc is None:
        now_utc = datetime.now(dt_timezone.utc)
    sched_end_dt, cutoff_dt = get_scheduled_shift_end_and_cutoff(shift)
    if now_utc <= cutoff_dt:
        return False
    shift.punch_out_at = sched_end_dt.astimezone(dt_timezone.utc)
    shift.status = ShiftStatus.AUTO_CLOSED
    shift.version += 1
    shift.save(update_fields=["punch_out_at", "status", "version"])
    evaluate_driver_day_attendance(shift.driver, shift.business_date)
    return True


def auto_close_stale_shifts(branch_ids: list[int] | None = None, now_utc: datetime | None = None) -> int:
    """Auto-close all stale OPEN shifts (optionally scoped by branch_ids) and return count."""
    if now_utc is None:
        now_utc = datetime.now(dt_timezone.utc)
    qs = ShiftPunch.objects.select_related("driver", "driver__branch", "driver__category").filter(
        status=ShiftStatus.OPEN
    )
    if branch_ids is not None:
        qs = qs.filter(driver__branch_id__in=branch_ids)
    closed = 0
    for shift in qs:
        if auto_close_shift_if_stale(shift, now_utc=now_utc):
            closed += 1
    return closed

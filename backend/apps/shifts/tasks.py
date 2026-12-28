from datetime import date, timedelta
import logging
from celery import shared_task
from django.conf import settings
from django.utils import timezone

from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.chauffeur_management.attendance.rulebook import evaluate_driver_day_attendance
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus

logger = logging.getLogger(__name__)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def evaluate_attendance_task(driver_id: int, business_date_iso: str) -> None:
    """Recompute AttendanceMaster for a driver/date asynchronously with automatic retries."""
    driver = Driver.objects.select_related("branch", "ride_category").get(id=driver_id)
    evaluate_driver_day_attendance(driver, date.fromisoformat(business_date_iso))


def enqueue_evaluate_attendance(driver: Driver, business_date: date) -> None:
    """Dispatch attendance evaluation via Celery, falling back to sync if broker is unavailable."""
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        evaluate_driver_day_attendance(driver, business_date)
        return
    try:
        evaluate_attendance_task.delay(driver.id, business_date.isoformat())
    except Exception as exc:
        logger.warning("Celery dispatch failed (%s); running attendance evaluation synchronously.", exc)
        evaluate_driver_day_attendance(driver, business_date)


@shared_task(name="shifts.reconcile_recent_attendance")
def reconcile_recent_attendance_task() -> int:
    """Reconcile recent ShiftPunch rows that lack an updated AttendanceMaster record."""
    since = timezone.now() - timedelta(hours=24)
    recent_shifts = list(
        ShiftPunch.objects.select_related("driver", "driver__branch", "driver__ride_category")
        .filter(punch_in_at__gte=since)
        .exclude(status=ShiftStatus.CANCELLED)
        .order_by("-punch_in_at")[:200]
    )
    reconciled = 0
    seen: set[tuple[int, date]] = set()
    for s in recent_shifts:
        key = (s.driver_id, s.business_date)
        if key in seen:
            continue
        seen.add(key)
        att = AttendanceMaster.objects.filter(
            driver_id=s.driver_id,
            date=s.business_date,
        ).first()
        if att is None or (s.punch_out_at is not None and att.updated_at < s.punch_out_at):
            evaluate_driver_day_attendance(s.driver, s.business_date)
            reconciled += 1
    return reconciled

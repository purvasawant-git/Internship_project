from celery import shared_task
from apps.shifts.services import auto_close_stale_shifts


@shared_task(name="shifts.auto_close_stale_shifts")
def auto_close_stale_shifts_task() -> dict:
    closed = auto_close_stale_shifts()
    return {"closed_count": closed}

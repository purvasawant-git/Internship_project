from datetime import date, timedelta
from celery import shared_task
from apps.chauffeur_management.attendance.rulebook import evaluate_driver_day_attendance
from apps.core.mongo import invalidate_attendance_config_cache
from apps.drivers.models import Driver


@shared_task(name="attendance.run_auto_marking_for_date")
def run_auto_marking_for_date_task(target_date_iso: str, branch_id: int | None = None, force_reevaluate: bool = False) -> dict:
    target_date = date.fromisoformat(target_date_iso)
    qs = Driver.objects.select_related("ride_category", "branch").filter(is_active=True)
    if branch_id is not None:
        qs = qs.filter(branch_id=branch_id)
    processed = 0
    for drv in qs.iterator(chunk_size=200):
        evaluate_driver_day_attendance(drv, target_date, force_reevaluate=force_reevaluate)
        processed += 1
    return {"date": target_date_iso, "processed": processed}


@shared_task(name="attendance.reevaluate_on_config_change")
def reevaluate_on_config_change_task(scope: str, scope_id: str | None = None, days_back: int = 7) -> dict:
    invalidate_attendance_config_cache()
    today = date.today()
    qs = Driver.objects.select_related("ride_category", "branch").filter(is_active=True)
    if scope == "branch" and scope_id:
        qs = qs.filter(branch_id=int(scope_id))
    elif scope == "driver" and scope_id:
        qs = qs.filter(id=int(scope_id))

    count = 0
    for drv in qs.iterator(chunk_size=200):
        for offset in range(days_back):
            evaluate_driver_day_attendance(drv, today - timedelta(days=offset), force_reevaluate=False)
            count += 1
    return {"scope": scope, "evaluations": count}

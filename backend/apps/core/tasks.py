from datetime import timedelta
from celery import shared_task
from django.utils import timezone

from apps.core.models import OutboxEvent, OutboxStatus
from apps.core.mongo import write_attendance_audit, write_time_series_metric


@shared_task(name="core.process_outbox_event")
def process_outbox_event_task(event_id: int) -> None:
    event = OutboxEvent.objects.filter(id=event_id, status=OutboxStatus.PENDING).first()
    if not event:
        return

    try:
        if event.event_type in ("SHIFT_ADJUSTED", "FLAG_RESOLVED"):
            write_attendance_audit({
                "event_type": event.event_type,
                "aggregate_type": event.aggregate_type,
                "aggregate_id": event.aggregate_id,
                **event.payload,
            })
        elif event.event_type in ("PUNCH_IN", "PUNCH_OUT"):
            write_time_series_metric("duty_analytics", {
                "shift_id": event.aggregate_id,
                "event_type": event.event_type,
                **event.payload,
            })
        elif event.event_type == "LOCATION_PING":
            write_time_series_metric("driver_location_history", event.payload)
        elif event.event_type == "DASHBOARD_SNAPSHOT":
            write_time_series_metric("dashboard_metrics", event.payload)

        event.status = OutboxStatus.PROCESSED
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "processed_at"])
    except Exception:
        event.retry_count += 1
        if event.retry_count >= 5:
            event.status = OutboxStatus.FAILED
        event.save(update_fields=["retry_count", "status"])
        raise


@shared_task(name="core.replay_pending_outbox_events")
def replay_pending_outbox_events_task() -> int:
    """Periodic sweep to replay PENDING OutboxEvent rows left behind during transient outages."""
    cutoff = timezone.now() - timedelta(minutes=1)
    pending_ids = list(
        OutboxEvent.objects.filter(status=OutboxStatus.PENDING, created_at__lt=cutoff)
        .order_by("id")
        .values_list("id", flat=True)[:100]
    )
    replayed = 0
    for event_id in pending_ids:
        try:
            process_outbox_event_task(event_id)
            replayed += 1
        except Exception:
            continue
    return replayed

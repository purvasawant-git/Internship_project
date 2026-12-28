import logging
from django.db import transaction
from apps.core.models import OutboxEvent

logger = logging.getLogger(__name__)


def emit_outbox_event(aggregate_type: str, aggregate_id: int, event_type: str, payload: dict) -> OutboxEvent:
    """
    Write an OutboxEvent inside the caller's transaction.atomic() block,
    and schedule Celery delivery only after PostgreSQL commits.
    """
    event = OutboxEvent.objects.create(
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=payload,
    )

    def _enqueue():
        from apps.core.tasks import process_outbox_event_task

        try:
            process_outbox_event_task.delay(event.id)
        except Exception as exc:
            logger.warning("Outbox Celery dispatch failed for event %s (%s); row kept PENDING.", event.id, exc)

    transaction.on_commit(_enqueue)
    return event

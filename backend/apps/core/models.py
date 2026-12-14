from django.db import models


class OutboxAggregateType(models.TextChoices):
    SHIFT = "SHIFT", "Shift"
    ATTENDANCE = "ATTENDANCE", "Attendance"
    PAYROLL = "PAYROLL", "Payroll"


class OutboxStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PROCESSED = "PROCESSED", "Processed"
    FAILED = "FAILED", "Failed"


class OutboxEvent(models.Model):
    aggregate_type = models.CharField(max_length=30, choices=OutboxAggregateType.choices, db_index=True)
    aggregate_id = models.BigIntegerField(db_index=True)
    event_type = models.CharField(max_length=50, db_index=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=OutboxStatus.choices, default=OutboxStatus.PENDING, db_index=True)
    retry_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "outbox_events"
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_outbox_status_created"),
        ]

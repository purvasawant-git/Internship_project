from django.db import models
from django.db.models import Q
from apps.accounts.models import Branch
from apps.drivers.models import Driver


class ShiftStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    CLOSED = "CLOSED", "Closed"
    ADJUSTED = "ADJUSTED", "Adjusted"
    AUTO_CLOSED = "AUTO_CLOSED", "Auto Closed"
    CANCELLED = "CANCELLED", "Cancelled"


class ShiftPunch(models.Model):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="shifts",
        db_column="driver_id",
        db_index=True,
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="shifts",
        db_column="branch_id",
        db_index=True,
    )
    business_date = models.DateField(db_index=True)
    shift_no = models.SmallIntegerField(default=1)
    punch_in_at = models.DateTimeField()
    punch_out_at = models.DateTimeField(null=True, blank=True)

    in_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    in_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    in_accuracy_m = models.FloatField(null=True, blank=True)
    in_is_mocked = models.BooleanField(default=False)
    in_flagged = models.BooleanField(default=False)

    out_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    out_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    out_accuracy_m = models.FloatField(null=True, blank=True)
    out_is_mocked = models.BooleanField(default=False)
    out_flagged = models.BooleanField(default=False)

    status = models.CharField(
        max_length=20,
        choices=ShiftStatus.choices,
        default=ShiftStatus.OPEN,
        db_index=True,
    )
    category = models.CharField(max_length=255, null=True, blank=True)
    version = models.IntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    class Meta:
        db_table = "shift_punches"
        default_permissions = ()
        permissions = [
            ("view_shifts", "Can view shift punches"),
            ("edit_shifts", "Can create, edit, and adjust shift punches"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["driver", "business_date", "shift_no"],
                name="uq_driver_date_shift",
            ),
            models.CheckConstraint(
                condition=Q(shift_no__in=[1, 2]),
                name="chk_shift_no",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=["CLOSED", "AUTO_CLOSED"]) | Q(punch_out_at__isnull=False),
                name="chk_closed_shift_punch_out",
            ),
        ]
        indexes = [
            models.Index(fields=["driver", "business_date"], name="idx_shift_driver_date"),
            models.Index(fields=["driver", "status"], name="idx_shift_driver_status"),
        ]

    def __str__(self):
        return f"Shift {self.id} (Driver {self.driver_id}, {self.business_date})"

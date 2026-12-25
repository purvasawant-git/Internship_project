from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.accounts.models import Branch
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


class AttendanceMaster(models.Model):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="attendance_records",
        db_column="driver_id",
        db_index=True,
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="attendance_records",
        db_column="branch_id",
        db_index=True,
    )
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=20)
    covered_by_leave = models.BooleanField(default=False)
    worked_on_offday = models.BooleanField(default=False)
    duty_hours_worked = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    overtime_hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    allowance_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), null=True, blank=True)
    allowance_details = models.JSONField(null=True, blank=True)
    is_flagged = models.BooleanField(default=False, db_index=True)
    flag_mask = models.IntegerField(default=0)
    flag_resolution = models.CharField(max_length=20, null=True, blank=True, db_index=True)
    resolution_reason = models.CharField(max_length=255, null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_flag_resolutions",
    )
    resolved_at = models.DateTimeField(null=True, blank=True, db_index=True)
    auto_marked = models.BooleanField(default=False)
    locked_by_override = models.BooleanField(default=False)
    note = models.CharField(max_length=255, null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_updates",
        db_column="updated_by",
    )
    evaluated_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "attendance_master"
        default_permissions = ()
        permissions = [
            ("view_attendance", "Can view attendance matrix"),
            ("edit_attendance", "Can override and waive attendance flags"),
            ("approve_flagged_attendance", "Can approve or reject flagged attendance days"),
            ("view_live", "Can view live driver map and list"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["driver", "date"], name="uq_master_driver_date"),
        ]
        indexes = [
            models.Index(fields=["driver", "date"], name="idx_master_driver_date"),
            models.Index(fields=["date", "status"], name="idx_master_date_status"),
        ]


class HolidayList(models.Model):
    date = models.DateField(db_index=True)
    name = models.CharField(max_length=100)
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="holidays",
        db_column="branch_id",
        db_index=True,
    )
    ride_category = models.ForeignKey(
        RideCategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="holidays",
        db_column="ride_category_id",
        db_index=True,
    )
    is_national = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_holidays",
    )

    class Meta:
        db_table = "holiday_list"
        default_permissions = ()
        permissions = [
            ("manage_holidays", "Can create and delete holidays"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["date", "branch", "ride_category"],
                nulls_distinct=False,
                name="uq_holiday_date_branch_category",
            ),
            models.CheckConstraint(
                condition=Q(is_national=False) | (Q(branch__isnull=True) & Q(ride_category__isnull=True)),
                name="chk_holiday_national_null_scope",
            ),
        ]

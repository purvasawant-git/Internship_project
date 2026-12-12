from decimal import Decimal
from django.db import models
from apps.accounts.models import AdminUser, Branch
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


class AttendanceMaster(models.Model):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.CASCADE,
        related_name="attendance_records",
        db_column="driver_id",
        db_index=True,
    )
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=20)
    covered_by_leave = models.BooleanField(default=False)
    worked_on_offday = models.BooleanField(default=False)
    duty_hours_worked = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    duty_minutes = models.IntegerField(default=0)
    overtime_minutes = models.IntegerField(default=0)
    allowance_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), null=True, blank=True)
    allowance_details = models.JSONField(null=True, blank=True)
    reason_codes = models.JSONField(null=True, blank=True)
    flags = models.JSONField(null=True, blank=True)
    auto_marked = models.BooleanField(default=False)
    previous_status = models.CharField(max_length=20, null=True, blank=True)
    locked_by_override = models.BooleanField(default=False)
    is_in_progress = models.BooleanField(default=False)
    evaluated_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, null=True, blank=True)

    corrected_punch_in_at = models.DateTimeField(null=True, blank=True)
    corrected_punch_out_at = models.DateTimeField(null=True, blank=True)
    corrected_in_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    corrected_in_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    corrected_out_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    corrected_out_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    updated_by = models.ForeignKey(
        AdminUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_updates",
        db_column="updated_by",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "attendance_master"
        constraints = [
            models.UniqueConstraint(fields=["driver", "date"], name="uq_master_driver_date"),
        ]
        indexes = [
            models.Index(fields=["driver", "date"], name="idx_master_driver_date"),
            models.Index(fields=["date", "status"], name="idx_master_date_status"),
        ]


class HolidayList(models.Model):
    id = models.AutoField(primary_key=True)
    date = models.DateField(db_index=True)
    name = models.CharField(max_length=100)
    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="holidays",
        db_column="branch_id",
        db_index=True,
    )
    categories = models.ManyToManyField(RideCategory, blank=True, related_name="holidays")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "holiday_list"
        constraints = [
            models.UniqueConstraint(fields=["date", "branch"], name="uq_holiday_date_branch"),
        ]


class DriverLeave(models.Model):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.CASCADE,
        related_name="leave_records",
        db_column="driver_id",
        db_index=True,
    )
    date = models.DateField(db_index=True)
    leave_type = models.CharField(max_length=50, default="casual")
    status = models.CharField(max_length=20, default="approved")
    reason = models.CharField(max_length=255, null=True, blank=True)
    approved_by = models.ForeignKey(
        AdminUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_leaves",
        db_column="approved_by",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "driver_leave"
        constraints = [
            models.UniqueConstraint(fields=["driver", "date"], name="uq_leave_driver_date"),
        ]
        indexes = [
            models.Index(fields=["driver", "date"], name="idx_driver_leave_date"),
        ]


class AttendanceConfig(models.Model):
    scope = models.CharField(max_length=20, default="global")
    scope_id = models.CharField(max_length=50, null=True, blank=True)
    default_shift_start = models.CharField(max_length=8, null=True, blank=True)
    default_shift_end = models.CharField(max_length=8, null=True, blank=True)
    default_duty_hours = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    start_window_mins = models.IntegerField(default=10)
    evaluation_grace_mins = models.IntegerField(default=60)
    allowed_shortfall_mins = models.IntegerField(default=15)
    geofence_radius_m = models.FloatField(default=100.0)
    standing_grace_mins = models.IntegerField(default=0)
    overtime_review_threshold_mins = models.IntegerField(default=120)
    gps_accuracy_limit_m = models.FloatField(default=50.0)
    auto_close_after_shift_end_mins = models.IntegerField(default=300)
    mock_gps_always_review = models.BooleanField(default=True)
    weekly_off_days = models.JSONField(default=list)
    supervisor_max_delay_mins = models.IntegerField(default=30)
    supervisor_max_shortfall_mins = models.IntegerField(default=60)
    flags_requiring_escalation = models.JSONField(default=list)
    offday_pay_rule = models.CharField(max_length=50, default="extra_duty")
    r_payroll_treatment = models.CharField(max_length=50, default="blocked")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        AdminUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="config_updates",
        db_column="updated_by",
    )

    class Meta:
        db_table = "attendance_configs"
        constraints = [
            models.UniqueConstraint(fields=["scope", "scope_id"], name="uq_attendance_config_scope_id"),
        ]
        indexes = [
            models.Index(fields=["scope", "scope_id"], name="idx_attendance_config_scope"),
        ]


class AttendanceFlagResolution(models.Model):
    attendance_day = models.ForeignKey(
        AttendanceMaster,
        on_delete=models.CASCADE,
        related_name="flag_resolutions",
        db_column="attendance_day_id",
        db_index=True,
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.CASCADE,
        related_name="flag_resolutions",
        db_column="driver_id",
        db_index=True,
    )
    date = models.DateField(db_index=True)
    flag_type = models.CharField(max_length=50)
    action = models.CharField(max_length=50)
    admin = models.ForeignKey(
        AdminUser,
        on_delete=models.CASCADE,
        related_name="flag_resolutions",
        db_column="admin_id",
    )
    reason = models.CharField(max_length=500)
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "attendance_flag_resolutions"

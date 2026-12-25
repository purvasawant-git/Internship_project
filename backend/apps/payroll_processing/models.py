from decimal import Decimal
from django.conf import settings
from django.db import models
from apps.accounts.models import Branch
from apps.categories.models import RideCategory
from apps.drivers.models import Driver
from apps.payroll_inputs.models import PayrollGroup


class PayrollRunStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    COMPUTED = "COMPUTED", "Computed"
    VERIFIED = "VERIFIED", "Verified"
    LOCKED = "LOCKED", "Locked"
    PUBLISHED = "PUBLISHED", "Published"
    PAID = "PAID", "Paid"


class PaymentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PAID = "PAID", "Paid"
    HOLD = "HOLD", "Hold"


class PayrollRun(models.Model):
    pay_month = models.IntegerField(db_index=True)  # YYYYMM
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_runs",
        db_column="branch_id",
    )
    payroll_group = models.ForeignKey(
        PayrollGroup,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_runs",
        db_column="payroll_group_id",
    )
    status = models.CharField(
        max_length=20,
        choices=PayrollRunStatus.choices,
        default=PayrollRunStatus.DRAFT,
        db_index=True,
    )
    total_drivers = models.IntegerField(default=0)
    total_gross = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_net_pay = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    locked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="locked_payroll_runs",
        db_column="locked_by",
    )
    locked_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_payroll_runs",
        db_column="created_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_runs"
        default_permissions = ()
        permissions = [
            ("process_payroll", "Can compute/process monthly payroll runs"),
            ("verify_payroll", "Can verify computed payroll runs"),
            ("lock_publish_payroll", "Can lock and publish verified payroll runs"),
            ("export_payroll", "Can export payroll statements and reports"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["pay_month", "branch", "payroll_group"],
                nulls_distinct=False,
                name="uq_payroll_month_branch_group",
            ),
        ]


class PayrollLine(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="lines", db_column="run_id")
    pay_month = models.IntegerField(db_index=True)  # YYYYMM
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="payroll_lines", db_column="driver_id")
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_lines",
        db_column="branch_id",
    )
    ride_category = models.ForeignKey(
        RideCategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_lines",
        db_column="ride_category_id",
    )
    days_pay = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    att_gross_pay = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    extra_allowances_total = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    total_ot = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    total_gross_payout = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    total_deductions = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    net_pay = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("0.00"))
    salary_missing = models.BooleanField(default=False, db_index=True)
    tax_rule_missing = models.BooleanField(default=False, db_index=True)
    package_snapshot = models.JSONField(default=dict)
    attendance_snapshot = models.JSONField(default=dict)
    is_stopped = models.BooleanField(default=False)
    is_manually_edited = models.BooleanField(default=False)
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
        db_index=True,
    )
    utr_reference = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payroll_lines"
        constraints = [
            models.UniqueConstraint(fields=["run", "driver"], name="uq_payroll_run_driver"),
        ]


class PayrollExtraAllowance(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="extra_allowances", db_column="run_id")
    pay_month = models.IntegerField(db_index=True)
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="extra_allowances", db_column="driver_id")
    allowance_code = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    remarks = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_extra_allowances",
        db_column="created_by",
    )

    class Meta:
        db_table = "payroll_extra_allowances"


class PayrollDeductionEntry(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="deduction_entries", db_column="run_id")
    pay_month = models.IntegerField(db_index=True)
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="deduction_entries", db_column="driver_id")
    deduction_type = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_deduction_entries",
        db_column="created_by",
    )

    class Meta:
        db_table = "payroll_deduction_entries"


class PayrollStageLog(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="stage_logs", db_column="run_id")
    from_stage = models.CharField(max_length=20)
    to_stage = models.CharField(max_length=20)
    admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payroll_stage_logs",
        db_column="admin_id",
    )
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_stage_log"

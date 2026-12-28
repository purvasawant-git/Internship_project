from datetime import date
from decimal import Decimal
from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Func, Q, Value
from django.db.models.functions import Coalesce
from apps.accounts.models import Branch
from apps.categories.models import RideCategory
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch


class LoanStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    CLOSED = "CLOSED", "Closed"


class InstallmentStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Scheduled"
    DEDUCTED = "DEDUCTED", "Deducted"
    SKIPPED = "SKIPPED", "Skipped"


class ExpenseType(models.TextChoices):
    TOLL = "TOLL", "Toll"
    PARKING = "PARKING", "Parking"
    FUEL = "FUEL", "Fuel"
    OTHER = "OTHER", "Other"


class OCRStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"


class ClaimStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    PAID = "PAID", "Paid"
    REJECTED = "REJECTED", "Rejected"


class HoldStatus(models.TextChoices):
    HELD = "HELD", "Held"
    RESUMED = "RESUMED", "Resumed"


class ArrearStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    CALCULATED = "CALCULATED", "Calculated"
    DISBURSED = "DISBURSED", "Disbursed"


class PayrollGroup(models.Model):
    name = models.CharField(max_length=100, unique=True)
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_groups",
        db_column="branch_id",
    )
    category = models.ForeignKey(
        RideCategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payroll_groups",
        db_column="category_id",
    )
    pay_cycle_day = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "payroll_groups"
        default_permissions = ()
        permissions = [
            ("view_payroll_inputs", "Can view payroll inputs (salary, loans, arrears, claims)"),
            ("edit_payroll_inputs", "Can create and edit payroll inputs"),
        ]

    def __str__(self):
        return self.name


class AllowanceType(models.Model):
    code = models.CharField(max_length=50, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    is_taxable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "allowance_types"

    def __str__(self):
        return self.name


class DriverLoan(models.Model):
    loan_code = models.CharField(max_length=32, unique=True, db_index=True)
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="loans", db_column="driver_id")
    principal = models.DecimalField(max_digits=12, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    installments = models.PositiveSmallIntegerField()
    monthly_emi = models.DecimalField(max_digits=12, decimal_places=2)
    repaid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    balance_amount = models.DecimalField(max_digits=12, decimal_places=2)
    granter_1_driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="guaranteed_loans_1",
        db_column="granter_1_driver_id",
    )
    granter_2_driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="guaranteed_loans_2",
        db_column="granter_2_driver_id",
    )
    status = models.CharField(max_length=20, choices=LoanStatus.choices, default=LoanStatus.ACTIVE, db_index=True)
    disbursed_at = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "driver_loans"
        ordering = ["-created_at"]


class LoanRepaymentSchedule(models.Model):
    loan = models.ForeignKey(DriverLoan, on_delete=models.PROTECT, related_name="schedule", db_column="loan_id")
    installment_no = models.PositiveSmallIntegerField()
    due_month = models.IntegerField(db_index=True)  # YYYYMM
    deduction_date = models.DateField(null=True, blank=True)
    principal_paid = models.DecimalField(max_digits=12, decimal_places=2)
    interest_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_emi = models.DecimalField(max_digits=12, decimal_places=2)
    remaining_balance = models.DecimalField(max_digits=12, decimal_places=2)
    # Decoupled ID reference to payroll_processing.PayrollRun to preserve one-way dependency
    payroll_run_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=InstallmentStatus.choices,
        default=InstallmentStatus.SCHEDULED,
        db_index=True,
    )

    class Meta:
        db_table = "loan_repayment_schedule"
        ordering = ["installment_no"]
        constraints = [
            models.UniqueConstraint(fields=["loan", "installment_no"], name="uq_loan_installment_no"),
        ]


class ReimbursementClaim(models.Model):
    claim_code = models.CharField(max_length=32, unique=True)
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="reimbursements", db_column="driver_id")
    shift = models.ForeignKey(
        ShiftPunch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reimbursements",
        db_column="shift_id",
    )
    expense_type = models.CharField(max_length=20, choices=ExpenseType.choices, default=ExpenseType.OTHER)
    bill_date = models.DateField()
    description = models.CharField(max_length=255, null=True, blank=True)
    claimed_amount = models.DecimalField(max_digits=12, decimal_places=2)
    approved_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    ocr_extracted_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    ocr_status = models.CharField(max_length=20, choices=OCRStatus.choices, default=OCRStatus.PENDING)
    ocr_mismatch_flag = models.BooleanField(default=False)
    receipt_object_key = models.CharField(max_length=255, null=True, blank=True)
    image_sha256 = models.CharField(max_length=64, unique=True, null=True, blank=True)
    payout_pay_month = models.IntegerField(db_index=True)  # YYYYMM
    status = models.CharField(max_length=20, choices=ClaimStatus.choices, default=ClaimStatus.PENDING, db_index=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_reimbursements",
        db_column="approved_by",
    )

    class Meta:
        db_table = "reimbursement_claims"


class SalaryHold(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="salary_holds", db_column="driver_id")
    effective_pay_month = models.IntegerField(db_index=True)  # YYYYMM
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=HoldStatus.choices, default=HoldStatus.HELD, db_index=True)
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="added_salary_holds",
        db_column="added_by",
    )
    added_at = models.DateTimeField(auto_now_add=True)
    resumed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resumed_salary_holds",
        db_column="resumed_by",
    )
    resumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "salary_holds"


class PayrollArrear(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.PROTECT, related_name="arrears", db_column="driver_id")
    arrear_for_month = models.IntegerField(db_index=True)  # YYYYMM
    payout_pay_month = models.IntegerField(db_index=True)  # YYYYMM
    basic_diff = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    hra_diff = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    conv_diff = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    other_diff = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=ArrearStatus.choices, default=ArrearStatus.PENDING, db_index=True)

    class Meta:
        db_table = "payroll_arrears"


class FinalSettlement(models.Model):
    driver = models.OneToOneField(Driver, on_delete=models.PROTECT, related_name="final_settlement", db_column="driver_id")
    leaving_date = models.DateField()
    settlement_date = models.DateField(null=True, blank=True)
    earned_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    gratuity = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    leave_encashment = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    deductions = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    net_pay = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    is_locked = models.BooleanField(default=False)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_settlements",
        db_column="processed_by",
    )
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "final_settlements"


class DriverSalaryPackage(models.Model):
    """PostgreSQL effective-dated salary packages per driver (source of truth; synced to Mongo salary_configs)."""

    driver = models.ForeignKey(
        Driver,
        on_delete=models.CASCADE,
        related_name="salary_packages",
        db_column="driver_id",
    )
    effective_from = models.DateField(default=date(2025, 1, 1), db_index=True)
    effective_to = models.DateField(null=True, blank=True, db_index=True)
    wage_type = models.CharField(
        max_length=10,
        choices=[("monthly", "Monthly"), ("daily", "Daily")],
        default="monthly",
    )
    basic = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("12000.00"))
    hra = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("2500.00"))
    convenience = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("1600.00"))
    other_allowance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("5500.00"))
    overtime_rate = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salary_package_updates",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "driver_salary_packages"
        default_permissions = ()
        ordering = ["-effective_from", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(overtime_rate__gte=Decimal("0.00")),
                name="chk_salary_pkg_ot_rate_non_neg",
            ),
            models.CheckConstraint(
                condition=Q(effective_to__isnull=True) | Q(effective_to__gt=F("effective_from")),
                name="chk_salary_pkg_eff_range",
            ),
            ExclusionConstraint(
                name="excl_salary_pkg_no_overlap",
                expressions=[
                    (F("driver"), RangeOperators.EQUAL),
                    (
                        Func(
                            F("effective_from"),
                            Coalesce(F("effective_to"), Value(date(9999, 12, 31))),
                            Value("[)"),
                            function="daterange",
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]


class TaxRegimeSettings(models.Model):
    """Global table header & custom column definitions for Statutory / Income Tax rules."""

    pf_header = models.CharField(max_length=100, default="PF (Provident Fund)")
    esic_header = models.CharField(max_length=100, default="ESIC")
    pt_header = models.CharField(max_length=100, default="PT (Professional Tax)")
    custom_columns = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tax_regime_settings"
        default_permissions = ()


class TaxRegimeRule(models.Model):
    """PostgreSQL persistence for branch/state statutory & tax rules (synced with Mongo tax_regime_rules)."""

    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tax_rules",
        db_column="branch_id",
    )
    branch_state = models.CharField(max_length=120, db_index=True)
    regime = models.CharField(max_length=120, default="New Regime (Sec 115BAC)")
    pf_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("12.00"))
    pf_empr_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    pf_wage_ceiling = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    pf_base = models.CharField(max_length=20, default="Gross")
    esic_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.75"))
    esic_empr_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    esic_wage_ceiling = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=Decimal("21000.00"))
    esic_disabled_ceiling = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    esic_min_daily_wage_exempt = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, default=Decimal("176.00"))
    esic_base = models.CharField(max_length=20, default="Gross")
    pt_config = models.JSONField(default=dict)
    pt_slabs = models.JSONField(default=list)
    custom_cols = models.JSONField(default=dict)
    effective_from = models.DateField(default=date(2025, 1, 1), db_index=True)
    effective_to = models.DateField(null=True, blank=True, db_index=True)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tax_rule_updates",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tax_regime_rules_pg"
        default_permissions = ()
        ordering = ["-effective_from", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(effective_to__isnull=True) | Q(effective_to__gt=F("effective_from")),
                name="chk_tax_rule_eff_range",
            ),
            ExclusionConstraint(
                name="excl_tax_rule_branch_no_overlap",
                condition=Q(is_active=True, branch__isnull=False),
                expressions=[
                    (F("branch"), RangeOperators.EQUAL),
                    (
                        Func(
                            F("effective_from"),
                            Coalesce(F("effective_to"), Value(date(9999, 12, 31))),
                            Value("[)"),
                            function="daterange",
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]

from decimal import Decimal
from django.db import models
from apps.accounts.models import AdminUser, Branch
from apps.drivers.models import Driver


class ComponentType(models.TextChoices):
    EARNING = "EARNING", "Earning"
    DEDUCTION = "DEDUCTION", "Deduction"
    EMPLOYER_CONTRIBUTION = "EMPLOYER_CONTRIBUTION", "Employer Contribution"


class CalcType(models.TextChoices):
    FIXED = "FIXED", "Fixed"
    PERCENT_OF_BASIC = "PERCENT_OF_BASIC", "Percent of Basic"
    PER_DAY = "PER_DAY", "Per Day"
    PER_HOUR = "PER_HOUR", "Per Hour"
    ATTENDANCE_RULE = "ATTENDANCE_RULE", "Attendance Rule"


class InterestType(models.TextChoices):
    NONE = "NONE", "Zero Interest"
    FLAT = "FLAT", "Flat Rate"
    REDUCING = "REDUCING", "Reducing Balance"


class LoanStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ACTIVE = "ACTIVE", "Active"
    PAUSED = "PAUSED", "Paused"
    CLOSED = "CLOSED", "Closed"
    WRITTEN_OFF = "WRITTEN_OFF", "Written Off"


class PayrollRunStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    PROCESSED = "PROCESSED", "Processed"
    LOCKED = "LOCKED", "Locked"
    PUBLISHED = "PUBLISHED", "Published"


class SalaryComponent(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=50, unique=True, db_index=True)
    component_type = models.CharField(max_length=30, choices=ComponentType.choices, default=ComponentType.EARNING)
    calc_type = models.CharField(max_length=30, choices=CalcType.choices, default=CalcType.FIXED)
    default_value = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    is_taxable = models.BooleanField(default=True)
    is_statutory = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_salary_components"
        ordering = ["component_type", "name"]


class DriverSalaryProfile(models.Model):
    driver = models.OneToOneField(Driver, on_delete=models.CASCADE, related_name="salary_profile")
    state = models.CharField(max_length=50, default="Maharashtra")
    gender = models.CharField(max_length=20, default="Male")
    overtime_rate = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("95.00"))
    pf_applicable = models.BooleanField(default=True)
    esic_applicable = models.BooleanField(default=True)
    pt_applicable = models.BooleanField(default=True)
    effective_from = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payroll_driver_profiles"


class DriverSalaryComponent(models.Model):
    profile = models.ForeignKey(DriverSalaryProfile, on_delete=models.CASCADE, related_name="components")
    component = models.ForeignKey(SalaryComponent, on_delete=models.PROTECT, related_name="driver_values")
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        db_table = "payroll_driver_components"
        constraints = [
            models.UniqueConstraint(fields=["profile", "component"], name="uq_profile_component"),
        ]


class Loan(models.Model):
    loan_code = models.CharField(max_length=32, unique=True, db_index=True)
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name="loans", db_index=True)
    principal = models.DecimalField(max_digits=12, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    interest_type = models.CharField(max_length=20, choices=InterestType.choices, default=InterestType.NONE)
    installments = models.PositiveSmallIntegerField()
    monthly_emi = models.DecimalField(max_digits=12, decimal_places=2)
    repaid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    balance = models.DecimalField(max_digits=12, decimal_places=2)
    granter_1 = models.ForeignKey(Driver, on_delete=models.SET_NULL, null=True, blank=True, related_name="guaranteed_loans_1")
    granter_2 = models.ForeignKey(Driver, on_delete=models.SET_NULL, null=True, blank=True, related_name="guaranteed_loans_2")
    granter_1_name = models.CharField(max_length=150, blank=True, default="")
    granter_2_name = models.CharField(max_length=150, blank=True, default="")
    status = models.CharField(max_length=20, choices=LoanStatus.choices, default=LoanStatus.ACTIVE, db_index=True)
    disbursed_date = models.DateField()
    created_by = models.ForeignKey(AdminUser, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_loans"
        ordering = ["-created_at"]


class PayrollRun(models.Model):
    month = models.DateField(db_index=True)  # Always 1st of month (e.g. 2026-10-01)
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="payroll_runs")
    status = models.CharField(max_length=20, choices=PayrollRunStatus.choices, default=PayrollRunStatus.DRAFT, db_index=True)
    total_gross = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_net = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    processed_by = models.ForeignKey(AdminUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="processed_payrolls")
    locked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_runs"
        constraints = [
            models.UniqueConstraint(fields=["month", "branch"], name="uq_payroll_month_branch"),
        ]


class PayrollLineItem(models.Model):
    payroll_run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="line_items")
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name="payroll_lines")
    days_in_month = models.PositiveSmallIntegerField(default=30)
    paid_days = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    ot_hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    ot_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    attendance_allowance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    earnings_breakdown = models.JSONField(default=dict)
    deductions_breakdown = models.JSONField(default=dict)
    gross_pay = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    pf_employee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    pf_employer = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    esic_employee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    esic_employer = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    professional_tax = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    loan_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_deductions = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    net_pay = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    is_stopped = models.BooleanField(default=False)

    class Meta:
        db_table = "payroll_line_items"
        constraints = [
            models.UniqueConstraint(fields=["payroll_run", "driver"], name="uq_payroll_run_driver"),
        ]


class LoanInstallment(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="schedule")
    installment_no = models.PositiveSmallIntegerField()
    due_date = models.DateField(db_index=True)
    principal_component = models.DecimalField(max_digits=12, decimal_places=2)
    interest_component = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_emi = models.DecimalField(max_digits=12, decimal_places=2)
    remaining_balance = models.DecimalField(max_digits=12, decimal_places=2)
    payroll_line_item = models.ForeignKey(PayrollLineItem, on_delete=models.SET_NULL, null=True, blank=True, related_name="loan_installments")
    status = models.CharField(max_length=20, default="PENDING", db_index=True)

    class Meta:
        db_table = "payroll_loan_installments"
        ordering = ["installment_no"]
        constraints = [
            models.UniqueConstraint(fields=["loan", "installment_no"], name="uq_loan_installment_no"),
        ]


class Reimbursement(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name="reimbursements")
    claim_code = models.CharField(max_length=32, unique=True)
    expense_type = models.CharField(max_length=100)
    bill_date = models.DateField()
    claimed_amount = models.DecimalField(max_digits=12, decimal_places=2)
    payout_month = models.DateField(db_index=True)
    status = models.CharField(max_length=20, default="APPROVED", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_reimbursements"


class Arrear(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name="arrears")
    payout_month = models.DateField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=20, default="PENDING", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_arrears"


class StopSalary(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name="stop_salaries")
    effective_month = models.DateField(db_index=True)
    reason = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(AdminUser, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_stop_salaries"


class FinalSettlement(models.Model):
    driver = models.OneToOneField(Driver, on_delete=models.CASCADE, related_name="final_settlement")
    last_working_date = models.DateField()
    earned_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    gratuity = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    leave_encashment = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    deductions = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    net_pay = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, default="DRAFT")
    is_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_final_settlements"

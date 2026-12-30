from django.conf import settings
from django.db import models
from apps.accounts.models import Branch
from apps.categories.models import RideCategory


class EmploymentType(models.TextChoices):
    REGULAR = "regular", "Regular"
    CONTRACTUAL = "contractual", "Contractual"
    ADHOC = "adhoc", "Adhoc"


class Driver(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="driver_profile",
    )
    name = models.CharField(max_length=150, db_index=True)
    mobile = models.CharField(max_length=15, unique=True, db_index=True)
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="drivers",
        db_column="branch_id",
        db_index=True,
    )
    ride_category = models.ForeignKey(
        RideCategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="allotted_drivers",
        db_column="ride_category_id",
        db_index=True,
    )
    source_company = models.CharField(max_length=100, null=True, blank=True)
    employment_type = models.CharField(
        max_length=20,
        choices=EmploymentType.choices,
        default=EmploymentType.REGULAR,
    )
    custom_reporting_from = models.CharField(max_length=10, null=True, blank=True)
    custom_reporting_to = models.CharField(max_length=10, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    deactivated_by_branch = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "drivers"
        default_permissions = ()
        permissions = [
            ("view_drivers", "Can view driver registry"),
            ("edit_drivers", "Can create, edit, and deactivate drivers"),
        ]
        indexes = [
            models.Index(fields=["branch", "is_active"], name="idx_drivers_branch_active"),
        ]

    @property
    def reporting_from(self):
        return self.custom_reporting_from or (self.ride_category.reporting_from if self.ride_category_id else None)

    @property
    def reporting_to(self):
        return self.custom_reporting_to or (self.ride_category.reporting_to if self.ride_category_id else None)

    @property
    def working_hours_display(self):
        return self.ride_category.working_hours_display if self.ride_category_id else None

    def __str__(self):
        return f"{self.name} ({self.mobile})"


class EmployeeProfile(models.Model):
    """Sensitive 1:1 HR, KYC & banking profile restricted to SA and PM."""
    driver = models.OneToOneField(
        Driver,
        on_delete=models.PROTECT,
        primary_key=True,
        related_name="sensitive_profile",
        db_column="driver_id",
    )
    dob = models.DateField(null=True, blank=True)
    doj = models.DateField(null=True, blank=True)
    leaving_date = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, default="Male")
    is_disabled = models.BooleanField(default=False)
    disability_details = models.CharField(max_length=255, null=True, blank=True)
    blood_group = models.CharField(max_length=10, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    esic_is_eligible = models.BooleanField(default=False)
    esic_active_until = models.IntegerField(null=True, blank=True)  # YYYYMM
    esic_period_history = models.JSONField(default=dict, blank=True)
    dl_number = models.CharField(max_length=50, null=True, blank=True)
    dl_expiry = models.DateField(null=True, blank=True)
    pan_number_enc = models.CharField(max_length=255, null=True, blank=True)
    bank_name = models.CharField(max_length=100, null=True, blank=True)
    bank_account_no_enc = models.CharField(max_length=255, null=True, blank=True)
    bank_ifsc = models.CharField(max_length=20, null=True, blank=True)
    pf_number_enc = models.CharField(max_length=255, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "employee_profiles"
        default_permissions = ()
        permissions = [
            ("view_sensitive_profile", "Can view sensitive PAN, bank, PF, and KYC fields"),
        ]

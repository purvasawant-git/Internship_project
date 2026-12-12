from django.db import models
from apps.accounts.models import Branch
from apps.categories.models import RideCategory


class Driver(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=150, db_index=True)
    mobile = models.CharField(max_length=15, db_index=True)
    login_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    login_type = models.CharField(max_length=20, default="mobile", null=True, blank=True)
    password_hash = models.CharField(max_length=255)
    must_change_password = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    source_company = models.CharField(max_length=100, null=True, blank=True)
    token_version = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="drivers",
        db_column="branch_id",
        db_index=True,
    )
    category = models.ForeignKey(
        RideCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="allotted_drivers",
        db_column="ride_category_id",
        db_index=True,
    )
    ride_category = models.CharField(max_length=255, null=True, blank=True)
    default_category = models.CharField(max_length=255, null=True, blank=True)

    dob = models.DateField(null=True, blank=True)
    dl_number = models.CharField(max_length=50, null=True, blank=True)
    dl_expiry = models.DateField(null=True, blank=True)
    custom_reporting_from = models.CharField(max_length=10, null=True, blank=True)
    custom_reporting_to = models.CharField(max_length=10, null=True, blank=True)

    # HR, Bank & Statutory Metadata
    emp_code = models.CharField(max_length=50, unique=True, null=True, blank=True)
    doj = models.DateField(null=True, blank=True)
    designation = models.CharField(max_length=100, default="Driver", null=True, blank=True)
    employment_type = models.CharField(max_length=20, default="regular", null=True, blank=True)
    pan_number = models.CharField(max_length=255, null=True, blank=True)
    bank_name = models.CharField(max_length=100, null=True, blank=True)
    bank_account_no = models.CharField(max_length=255, null=True, blank=True)
    bank_ifsc = models.CharField(max_length=20, null=True, blank=True)
    pf_number = models.CharField(max_length=50, null=True, blank=True)
    esic_number = models.CharField(max_length=50, null=True, blank=True)
    uan_number = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        db_table = "drivers"
        indexes = [
            models.Index(fields=["branch", "is_active"], name="idx_drivers_branch_active"),
        ]

    @property
    def reporting_from(self):
        return self.custom_reporting_from or (self.category.reporting_from if self.category_id else None)

    @property
    def reporting_to(self):
        return self.custom_reporting_to or (self.category.reporting_to if self.category_id else None)

    @property
    def working_hours_display(self):
        return self.category.working_hours_display if self.category_id else None

    @property
    def is_authenticated(self):
        return True

    def __str__(self):
        return f"{self.name} ({self.mobile})"

from datetime import date
from decimal import Decimal
from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Func, Q
from apps.accounts.models import Branch
from apps.drivers.models import Driver


class LeaveDurationType(models.TextChoices):
    FULL_DAY = "full_day", "Full Day"
    FIRST_HALF = "first_half", "First Half"
    SECOND_HALF = "second_half", "Second Half"


class LeaveStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    AVAILED = "availed", "Availed"


class DriverLeave(models.Model):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="leave_records",
        db_column="driver_id",
        db_index=True,
    )
    leave_type = models.CharField(max_length=50, default="CL")
    from_date = models.DateField(db_index=True)
    to_date = models.DateField(db_index=True)
    days = models.DecimalField(max_digits=4, decimal_places=1, default=Decimal("1.0"))
    duration_type = models.CharField(
        max_length=20,
        choices=LeaveDurationType.choices,
        default=LeaveDurationType.FULL_DAY,
    )
    status = models.CharField(
        max_length=20,
        choices=LeaveStatus.choices,
        default=LeaveStatus.PENDING,
        db_index=True,
    )
    reason = models.CharField(max_length=255, null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_leaves",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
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
        default_permissions = ()
        permissions = [
            ("view_leave", "Can view driver leave records"),
            ("approve_leave", "Can grant, approve, and reject driver leaves"),
        ]
        indexes = [
            models.Index(fields=["driver", "from_date", "to_date"], name="idx_driver_leave_dates"),
        ]


class LeavePolicySetting(models.Model):
    """Single global leave policy setting controlled from Admin Tools > Leave."""

    leave_granted_per_month = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=Decimal("2.50"),
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leave_policy_updates",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "leave_policy_settings"
        default_permissions = ()

    @classmethod
    def get_monthly_rate(cls) -> Decimal:
        obj = cls.objects.order_by("id").first()
        return obj.leave_granted_per_month if obj else Decimal("2.50")


class OffdayAllowanceRule(models.Model):
    """Effective-dated off-day special allowance per branch (OT-3)."""

    branch = models.ForeignKey(
        Branch,
        on_delete=models.CASCADE,
        related_name="offday_allowance_rules",
        db_column="branch_id",
    )
    offday_special_allowance = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    effective_from = models.DateField(default=date(2025, 1, 1), db_index=True)
    effective_to = models.DateField(null=True, blank=True, db_index=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="offday_allowance_updates",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "offday_allowance_rules"
        default_permissions = ()
        ordering = ["-effective_from", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(offday_special_allowance__gte=Decimal("0.00")),
                name="chk_offday_allowance_non_neg",
            ),
            models.CheckConstraint(
                condition=Q(effective_to__isnull=True) | Q(effective_to__gt=F("effective_from")),
                name="chk_offday_allowance_eff_range",
            ),
            ExclusionConstraint(
                name="excl_offday_allowance_branch_no_overlap",
                expressions=[
                    ("branch", RangeOperators.EQUAL),
                    (
                        Func(
                            F("effective_from"),
                            Func(F("effective_to"), models.Value(date(9999, 12, 31)), function="COALESCE"),
                            models.Value("[)"),
                            function="daterange",
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]

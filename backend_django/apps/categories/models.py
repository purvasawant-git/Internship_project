import re
from decimal import Decimal
from django.db import models
from apps.accounts.models import Branch


def parse_working_hours_to_decimal(display: str | None) -> Decimal | None:
    if not display:
        return None
    text = str(display).strip().lower()
    if not text:
        return None
    m = re.match(r"^(\d+(?:\.\d+)?)\s*h(?:\s*(\d+)\s*m)?$", text)
    if m:
        hrs = Decimal(m.group(1))
        mins = Decimal(m.group(2) or "0") / Decimal("60")
        return (hrs + mins).quantize(Decimal("0.01"))
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except Exception:
        return None


class RideCategory(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255)
    type = models.CharField(max_length=50, default="Corporate")
    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ride_categories",
        db_column="branch_id",
        db_index=True,
    )
    branches = models.ManyToManyField(Branch, related_name="multi_categories", blank=True)
    is_global = models.BooleanField(default=False)
    reporting_from = models.CharField(max_length=10, null=True, blank=True)
    reporting_to = models.CharField(max_length=10, null=True, blank=True)
    working_hours_display = models.CharField(max_length=50, null=True, blank=True)
    duty_hours = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    allowances = models.JSONField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "ride_categories"
        indexes = [
            models.Index(fields=["branch", "is_active"], name="idx_category_branch_active"),
        ]

    def __str__(self):
        return self.name

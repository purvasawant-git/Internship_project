import calendar
from datetime import date
from django.db.models import Q, QuerySet
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.rbac import get_allowed_branches, get_allowed_categories, is_branch_allowed


def apply_branch_and_category_scope(
    qs: QuerySet,
    admin,
    branch_field: str = "branch_id",
    category_field: str | None = "category_id",
    requested_branch_id: int | str | None = None,
    allow_null_branch: bool = False,
) -> QuerySet:
    """
    Reusable queryset scoping helper used across all feature modules
    (drivers, shifts, attendance, live, dashboard, leaves, payroll).
    Enforces admin's allowed_branches and allowed_categories uniformly.
    """
    allowed_branches = get_allowed_branches(admin)
    if allowed_branches is not None:
        if allow_null_branch:
            qs = qs.filter(Q(**{f"{branch_field}__in": allowed_branches}) | Q(**{f"{branch_field}__isnull": True}))
        else:
            qs = qs.filter(**{f"{branch_field}__in": allowed_branches})

    if requested_branch_id is not None and str(requested_branch_id).strip() not in ("", "all"):
        try:
            bid = int(requested_branch_id)
        except (TypeError, ValueError):
            raise ValidationError("Invalid branch_id.")
        if not is_branch_allowed(admin, bid):
            raise PermissionDenied("Branch not permitted.")
        qs = qs.filter(**{branch_field: bid})

    if category_field:
        allowed_cats = get_allowed_categories(admin)
        if allowed_cats is not None:
            qs = qs.filter(**{f"{category_field}__in": allowed_cats})

    return qs


def parse_pagination(request, default_limit: int = 50, max_limit: int = 500) -> tuple[int, int, int]:
    """Returns (page, limit, offset) safely validated."""
    try:
        page = max(1, int(request.query_params.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        limit = min(max_limit, max(1, int(request.query_params.get("limit", default_limit))))
    except (TypeError, ValueError):
        limit = default_limit
    return page, limit, (page - 1) * limit


def parse_month_param(month_str: str | None, fallback_date: date) -> tuple[int, int, date, date]:
    """Parse YYYY-MM into (year, month, first_day, last_day)."""
    if not month_str:
        y, m = fallback_date.year, fallback_date.month
    else:
        try:
            parts = str(month_str).strip().split("-")
            y, m = int(parts[0]), int(parts[1])
            if not (1 <= m <= 12):
                raise ValueError("Month out of range")
        except (ValueError, IndexError):
            raise ValidationError("Invalid month format. Expected YYYY-MM.")
    last_day = calendar.monthrange(y, m)[1]
    return y, m, date(y, m, 1), date(y, m, last_day)


def parse_iso_date(val: str | None, field_name: str = "date") -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val).strip()[:10])
    except ValueError:
        raise ValidationError(f"Invalid {field_name} format. Expected YYYY-MM-DD.")

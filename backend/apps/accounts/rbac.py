from rest_framework.permissions import BasePermission
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import AdminBranchScope, AdminCategoryScope, UserType

ROLE_SLUGS = ("super_admin", "branch_admin", "operator", "payroll_manager", "viewer")
SCOPED_ROLES = ("branch_admin", "operator", "payroll_manager", "viewer")

RESOURCE_ACTION_TO_CODENAME = {
    ("shifts", "view"): "view_shifts",
    ("shifts", "create"): "edit_shifts",
    ("shifts", "edit"): "edit_shifts",
    ("shifts", "delete"): "edit_shifts",
    ("shifts", "export"): "export_data",
    ("operations", "view"): "view_shifts",
    ("operations", "edit"): "edit_shifts",
    ("operations", "export"): "export_data",
    ("attendance", "view"): "view_attendance",
    ("attendance", "create"): "edit_attendance",
    ("attendance", "edit"): "edit_attendance",
    ("attendance", "delete"): "edit_attendance",
    ("attendance", "approve_flagged"): "approve_flagged_attendance",
    ("attendance", "export"): "export_data",
    ("drivers", "view"): "view_drivers",
    ("drivers", "create"): "edit_drivers",
    ("drivers", "edit"): "edit_drivers",
    ("drivers", "delete"): "edit_drivers",
    ("drivers", "export"): "export_data",
    ("drivers", "view_sensitive"): "view_sensitive_profile",
    ("categories", "view"): "view_categories",
    ("categories", "create"): "edit_categories",
    ("categories", "edit"): "edit_categories",
    ("categories", "delete"): "edit_categories",
    ("categories", "export"): "export_data",
    ("branches", "view"): "view_categories",
    ("branches", "create"): "edit_categories",
    ("branches", "edit"): "edit_categories",
    ("branches", "delete"): "edit_categories",
    ("admins", "view"): "manage_admins",
    ("admins", "create"): "manage_admins",
    ("admins", "edit"): "manage_admins",
    ("admins", "delete"): "manage_admins",
    ("admins", "export"): "export_data",
    ("roles", "view"): "manage_admins",
    ("leaves", "view"): "view_leave",
    ("leaves", "approve"): "approve_leave",
    ("holidays", "manage"): "manage_holidays",
    ("live", "view"): "view_live",
    ("payroll", "view"): "view_payroll_inputs",
    ("payroll", "edit"): "edit_payroll_inputs",
    ("payroll", "run"): "process_payroll",
    ("payroll", "verify"): "verify_payroll",
    ("payroll", "lock"): "lock_publish_payroll",
    ("payroll", "export"): "export_payroll",
    ("loans", "view"): "view_payroll_inputs",
    ("loans", "create"): "edit_payroll_inputs",
    ("loans", "edit"): "edit_payroll_inputs",
    ("loans", "delete"): "edit_payroll_inputs",
    ("audit_logs", "view"): "view_audit_logs",
}


class LoginRateThrottle(ScopedRateThrottle):
    scope = "login"


def is_super_admin(user) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    cached = getattr(user, "_rbac_is_super", None)
    if cached is not None:
        return cached
    val = user.groups.filter(name="super_admin").exists()
    setattr(user, "_rbac_is_super", val)
    return val


def get_user_role(user) -> str | None:
    if not user or not getattr(user, "is_authenticated", False):
        return None
    names = list(user.groups.filter(name__in=ROLE_SLUGS).values_list("name", flat=True))
    for slug in ROLE_SLUGS:
        if slug in names:
            return slug
    return names[0] if names else None


def get_allowed_branches(user) -> list[int] | None:
    """Returns None for unrestricted super_admin, or list of allowed branch IDs ([] = no access)."""
    if is_super_admin(user):
        return None
    if hasattr(user, "_rbac_branches"):
        return getattr(user, "_rbac_branches")
    profile = getattr(user, "admin_profile", None)
    if not profile:
        res: list[int] | None = []
    else:
        res = list(AdminBranchScope.objects.filter(admin_profile=profile).values_list("branch_id", flat=True))
    setattr(user, "_rbac_branches", res)
    return res


def get_allowed_categories(user) -> list[int] | None:
    """Returns None for unrestricted super_admin or when no category scope rows exist (all within allowed branches)."""
    if is_super_admin(user):
        return None
    if hasattr(user, "_rbac_categories"):
        return getattr(user, "_rbac_categories")
    profile = getattr(user, "admin_profile", None)
    if not profile:
        res: list[int] | None = None
    else:
        ids = list(AdminCategoryScope.objects.filter(admin_profile=profile).values_list("ride_category_id", flat=True))
        res = ids if ids else None
    setattr(user, "_rbac_categories", res)
    return res


def is_branch_allowed(user, branch_id: int | None) -> bool:
    allowed = get_allowed_branches(user)
    if allowed is None:
        return True
    if branch_id is None:
        return False
    return int(branch_id) in allowed


def is_category_allowed(user, category_id: int | None) -> bool:
    allowed = get_allowed_categories(user)
    if allowed is None:
        return True
    if category_id is None:
        return False
    return int(category_id) in allowed


def has_perm(user, codename: str, context: dict | None = None) -> bool:
    """
    Central RBAC check reading Groups & Permissions from DB per request.
    super_admin bypasses all permission and scope checks before any lookup.
    """
    if not user or not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    if getattr(user, "user_type", None) != UserType.ADMIN:
        return False

    if is_super_admin(user):
        return True

    if context:
        if "branch_id" in context and not is_branch_allowed(user, context.get("branch_id")):
            return False
        if "category_id" in context and not is_category_allowed(user, context.get("category_id")):
            return False

    return (
        user.groups.filter(permissions__codename=codename).exists()
        or user.user_permissions.filter(codename=codename).exists()
    )


def can(user, action: str, resource: str, context: dict | None = None) -> bool:
    """Compatibility wrapper mapping (action, resource) to canonical permission codenames."""
    if is_super_admin(user) and user and user.is_active:
        return True
    codename = RESOURCE_ACTION_TO_CODENAME.get((resource, action))
    if not codename:
        return False
    return has_perm(user, codename, context=context)


class RBACPermission(BasePermission):
    """DRF permission class checking `required_permission` or (`required_resource`, `required_action`)."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not getattr(user, "is_authenticated", False) or not user.is_active:
            return False
        if getattr(user, "user_type", None) != UserType.ADMIN:
            return False

        codename = getattr(view, "required_permission", None)
        if codename:
            return has_perm(user, codename)

        resource = getattr(view, "required_resource", None)
        action = getattr(view, "required_action", None)
        if resource and action:
            return can(user, action, resource)
        return True

from rest_framework.permissions import BasePermission
from apps.accounts.models import AdminRole, AdminUser, Permission, Role, ScopeType

STANDARD_PERMISSIONS = [
    ("admins", "view"), ("admins", "create"), ("admins", "edit"), ("admins", "delete"), ("admins", "export"),
    ("roles", "view"), ("roles", "create"), ("roles", "edit"), ("roles", "delete"),
    ("drivers", "view"), ("drivers", "create"), ("drivers", "edit"), ("drivers", "delete"), ("drivers", "export"),
    ("shifts", "view"), ("shifts", "create"), ("shifts", "edit"), ("shifts", "delete"), ("shifts", "export"),
    ("operations", "view"), ("operations", "edit"), ("operations", "export"),
    ("attendance", "view"), ("attendance", "create"), ("attendance", "edit"), ("attendance", "delete"), ("attendance", "export"),
    ("categories", "view"), ("categories", "create"), ("categories", "edit"), ("categories", "delete"), ("categories", "export"),
    ("branches", "view"), ("branches", "create"), ("branches", "edit"), ("branches", "delete"),
    ("payroll", "view"), ("payroll", "run"), ("payroll", "edit"), ("payroll", "lock"), ("payroll", "export"),
    ("loans", "view"), ("loans", "create"), ("loans", "edit"), ("loans", "delete"),
    ("audit_logs", "view"),
]

LEGACY_KEY_MAP = {
    "can_manage_admins": [("admins", "view"), ("admins", "create"), ("admins", "edit"), ("admins", "delete"), ("roles", "view")],
    "can_view_drivers": [("drivers", "view")],
    "can_edit_drivers": [("drivers", "view"), ("drivers", "create"), ("drivers", "edit"), ("drivers", "delete")],
    "can_view_shifts": [("shifts", "view"), ("operations", "view")],
    "can_edit_shifts": [("shifts", "view"), ("shifts", "create"), ("shifts", "edit"), ("operations", "view"), ("operations", "edit")],
    "can_view_attendance": [("attendance", "view")],
    "can_edit_attendance": [("attendance", "view"), ("attendance", "create"), ("attendance", "edit")],
    "can_view_categories": [("categories", "view"), ("branches", "view")],
    "can_edit_categories": [("categories", "view"), ("categories", "create"), ("categories", "edit"), ("categories", "delete"), ("branches", "view"), ("branches", "create"), ("branches", "edit"), ("branches", "delete")],
    "can_export": [("admins", "export"), ("drivers", "export"), ("shifts", "export"), ("operations", "export"), ("attendance", "export"), ("categories", "export"), ("payroll", "export")],
}


def ensure_default_roles() -> None:
    """Idempotently seed standard Permissions and system Roles."""
    perm_objs = {}
    for resource, action in STANDARD_PERMISSIONS:
        code = f"{resource}:{action}"
        obj, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"resource": resource, "action": action, "description": f"{action} {resource}"},
        )
        perm_objs[code] = obj

    system_roles = [
        (AdminRole.SUPER_ADMIN, "Super Admin", ScopeType.GLOBAL, list(perm_objs.values())),
        (AdminRole.ADMIN, "Admin", ScopeType.BRANCH, [p for c, p in perm_objs.items() if not c.startswith("roles:")]),
        (AdminRole.BRANCH_ADMIN, "Branch Admin", ScopeType.BRANCH, [p for c, p in perm_objs.items() if not c.startswith("roles:")]),
        (AdminRole.OPERATOR, "Operator", ScopeType.BRANCH, [perm_objs[c] for c in ("drivers:view", "shifts:view", "shifts:edit", "operations:view", "operations:edit", "attendance:view", "attendance:edit", "categories:view", "branches:view")]),
        (AdminRole.BRANCH_OPERATOR, "Branch Operator", ScopeType.BRANCH, [perm_objs[c] for c in ("drivers:view", "shifts:view", "shifts:edit", "operations:view", "operations:edit", "attendance:view", "attendance:edit", "categories:view", "branches:view")]),
    ]
    for slug, name, scope, perms in system_roles:
        role_obj, created = Role.objects.get_or_create(
            slug=slug,
            defaults={"name": name, "scope_type": scope, "is_system": True},
        )
        if created:
            role_obj.permissions.set(perms)


def get_allowed_branches(admin: AdminUser) -> list[int] | None:
    """Returns None for unrestricted global access, or a list of allowed branch IDs."""
    if admin.role == AdminRole.SUPER_ADMIN:
        return None
    m2m_ids = list(admin.allowed_branches.values_list("id", flat=True))
    if m2m_ids:
        return m2m_ids
    if isinstance(admin.allowed_branch_ids, list) and admin.allowed_branch_ids:
        return [int(b) for b in admin.allowed_branch_ids]
    if admin.branch_id:
        return [int(admin.branch_id)]
    if admin.role in (AdminRole.BRANCH_ADMIN, AdminRole.BRANCH_OPERATOR):
        return []
    return None


def get_allowed_categories(admin: AdminUser) -> list[int] | None:
    """Returns None for unrestricted category access, or a list of allowed category IDs."""
    if admin.role == AdminRole.SUPER_ADMIN:
        return None
    m2m_ids = list(admin.allowed_categories.values_list("id", flat=True))
    if m2m_ids:
        return m2m_ids
    if isinstance(admin.allowed_category_ids, list) and admin.allowed_category_ids:
        return [int(c) for c in admin.allowed_category_ids]
    return None


def is_branch_allowed(admin: AdminUser, branch_id: int | None) -> bool:
    allowed = get_allowed_branches(admin)
    if allowed is None:
        return True
    if branch_id is None:
        return False
    return int(branch_id) in allowed


def is_category_allowed(admin: AdminUser, category_id: int | None) -> bool:
    allowed = get_allowed_categories(admin)
    if allowed is None:
        return True
    if category_id is None:
        return False
    return int(category_id) in allowed


def can(admin: AdminUser, action: str, resource: str, context: dict | None = None) -> bool:
    """
    Unified dynamic RBAC check:
    1. super_admin has full access.
    2. Checks branch & category scope in context for ALL scoped admins.
    3. Checks custom_role Permissions M2M, falling back to legacy permissions JSON dict.
    """
    if not admin or not admin.is_active:
        return False

    if admin.role == AdminRole.SUPER_ADMIN:
        return True

    if context:
        if "branch_id" in context and not is_branch_allowed(admin, context.get("branch_id")):
            return False
        if "category_id" in context and not is_category_allowed(admin, context.get("category_id")):
            return False

    code = f"{resource}:{action}"

    # 1. Dynamic Role M2M permissions
    if admin.custom_role_id:
        if admin.custom_role.permissions.filter(code=code).exists():
            return True

    # 2. Legacy permissions JSON dict (100% compatible with admin-web)
    perms = admin.permissions or {}
    if isinstance(perms, dict) and perms:
        for legacy_key, pairs in LEGACY_KEY_MAP.items():
            if (resource, action) in pairs and bool(perms.get(legacy_key)):
                return True
        return False

    # 3. Role-level defaults when no explicit JSON overrides are set
    if admin.role in (AdminRole.ADMIN, AdminRole.BRANCH_ADMIN):
        return resource != "roles"
    if admin.role in (AdminRole.OPERATOR, AdminRole.BRANCH_OPERATOR):
        return (resource, action) in {
            ("drivers", "view"), ("shifts", "view"), ("shifts", "edit"),
            ("operations", "view"), ("operations", "edit"),
            ("attendance", "view"), ("attendance", "edit"),
            ("categories", "view"), ("branches", "view"),
        }
    return False


class RBACPermission(BasePermission):
    """DRF Permission class reading `required_resource` & `required_action` from the view."""

    def has_permission(self, request, view):
        user = request.user
        if not isinstance(user, AdminUser):
            return False
        resource = getattr(view, "required_resource", None)
        action = getattr(view, "required_action", None)
        if not resource or not action:
            return user.is_active
        return can(user, action, resource)

from django.apps import apps as global_apps
from django.contrib.auth.hashers import make_password
from django.contrib.auth.management import create_permissions
from django.db import migrations


ROLE_MATRIX = {
    "super_admin": [
        "view_shifts", "edit_shifts", "view_attendance", "edit_attendance",
        "view_drivers", "edit_drivers", "view_categories", "edit_categories",
        "manage_admins", "export_data", "export_payroll", "view_leave",
        "approve_leave", "view_live", "view_payroll_inputs", "edit_payroll_inputs",
        "process_payroll", "verify_payroll", "lock_publish_payroll",
        "view_sensitive_profile", "view_audit_logs", "manage_holidays",
    ],
    "branch_admin": [
        "view_shifts", "edit_shifts", "view_attendance", "edit_attendance",
        "view_drivers", "edit_drivers", "view_categories", "edit_categories",
        "manage_admins", "export_data", "export_payroll", "view_leave",
        "approve_leave", "view_live", "view_payroll_inputs",
        "verify_payroll", "lock_publish_payroll",
        "view_audit_logs", "manage_holidays",
    ],
    "operator": [
        "view_shifts", "edit_shifts", "view_attendance",
        "view_drivers", "view_categories", "view_leave", "view_live",
    ],
    "payroll_manager": [
        "view_attendance", "view_drivers", "view_categories",
        "export_data", "export_payroll", "view_leave",
        "view_payroll_inputs", "edit_payroll_inputs",
        "process_payroll", "verify_payroll", "lock_publish_payroll",
        "view_sensitive_profile",
    ],
    "viewer": [
        "view_shifts", "view_attendance", "view_drivers", "view_categories",
        "export_data", "export_payroll", "view_leave", "view_live",
        "view_payroll_inputs",
    ],
}


def seed_rbac_and_super_admin(apps, schema_editor):
    for app_config in global_apps.get_app_configs():
        create_permissions(app_config, verbosity=0)

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    User = apps.get_model("accounts", "User")
    AdminProfile = apps.get_model("accounts", "AdminProfile")

    perm_map = {p.codename: p for p in Permission.objects.all()}

    groups = {}
    for role_name, codenames in ROLE_MATRIX.items():
        grp, _ = Group.objects.get_or_create(name=role_name)
        grp.permissions.set([perm_map[c] for c in codenames if c in perm_map])
        groups[role_name] = grp

    if not User.objects.filter(username="admin@autoriders.in").exists():
        sa_user = User.objects.create(
            username="admin@autoriders.in",
            email="admin@autoriders.in",
            password=make_password("Admin@2026"),
            user_type="ADMIN",
            is_active=True,
            is_staff=False,
            is_superuser=False,
            must_change_password=False,
        )
        sa_user.groups.add(groups["super_admin"])
        AdminProfile.objects.create(user=sa_user, name="Super Admin")


def unseed_rbac(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=list(ROLE_MATRIX.keys())).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("categories", "0001_initial"),
        ("drivers", "0001_initial"),
        ("shifts", "0001_initial"),
        ("attendance", "0001_initial"),
        ("leaves", "0001_initial"),
        ("audit", "0001_initial"),
        ("payroll_inputs", "0001_initial"),
        ("payroll_processing", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_rbac_and_super_admin, reverse_code=unseed_rbac),
    ]

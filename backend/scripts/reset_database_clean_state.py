r"""
Cleanly reset the AutoRiders PostgreSQL database, re-seed the 5 RBAC Groups
and the primary Super Admin (admin@autoriders.in), reset sequences to 1,
and clear all Redis/cache memory.

Usage:
  cd backend
  python scripts/reset_database_clean_state.py --dry-run
  python scripts/reset_database_clean_state.py --execute
"""
import argparse
import importlib
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Group, Permission  # noqa: E402
from django.core.cache import cache  # noqa: E402
from django.db import connection, transaction  # noqa: E402
from apps.accounts.models import AdminProfile, User, UserType  # noqa: E402

TABLES_TO_TRUNCATE = [
    "payroll_stage_log",
    "payroll_deduction_entries",
    "payroll_extra_allowances",
    "payroll_lines",
    "payroll_runs",
    "loan_repayment_schedule",
    "driver_loans",
    "reimbursement_claims",
    "salary_holds",
    "payroll_arrears",
    "final_settlements",
    "payroll_groups",
    "allowance_types",
    "attendance_master",
    "holiday_list",
    "driver_leave",
    "shift_punches",
    "employee_profiles",
    "drivers",
    "ride_categories",
    "accounts_admincategoryscope",
    "accounts_adminbranchscope",
    "accounts_adminprofile",
    "branches",
    "audit_log",
    "outbox_events",
    "token_blacklist_blacklistedtoken",
    "token_blacklist_outstandingtoken",
    "accounts_user_groups",
    "accounts_user_user_permissions",
    "accounts_user",
]


def main():
    parser = argparse.ArgumentParser(description="Reset AutoRiders PostgreSQL database to clean initial state.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Print actions without modifying the database.")
    group.add_argument("--execute", action="store_true", help="Execute TRUNCATE RESTART IDENTITY CASCADE and re-seed.")
    args = parser.parse_args()

    if connection.vendor != "postgresql":
        print(f"ERROR: Expected PostgreSQL backend, got {connection.vendor}.")
        sys.exit(1)

    quoted_tables = ", ".join(connection.ops.quote_name(t) for t in TABLES_TO_TRUNCATE)
    sql = f"TRUNCATE TABLE {quoted_tables} RESTART IDENTITY CASCADE;"

    if args.dry_run:
        print("[DRY-RUN] Would execute:")
        print(sql)
        print("[DRY-RUN] Would re-seed 5 RBAC Groups and admin@autoriders.in (super_admin), then clear cache.")
        return

    ROLE_MATRIX = importlib.import_module("apps.accounts.migrations.0003_seed_rbac_and_super_admin").ROLE_MATRIX

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql)

        perm_map = {p.codename: p for p in Permission.objects.all()}
        groups = {}
        for role_name, codenames in ROLE_MATRIX.items():
            grp, _ = Group.objects.get_or_create(name=role_name)
            grp.permissions.set([perm_map[c] for c in codenames if c in perm_map])
            groups[role_name] = grp

        sa_user = User.objects.create_user(
            username="admin@autoriders.in",
            email="admin@autoriders.in",
            password=os.getenv("INITIAL_SUPER_ADMIN_PASSWORD", "Admin@2026"),
            user_type=UserType.ADMIN,
            is_active=True,
            is_staff=False,
            is_superuser=False,
            must_change_password=False,
        )
        sa_user.groups.add(groups["super_admin"])
        AdminProfile.objects.create(user=sa_user, name="Super Admin")

    cache.clear()
    print("Database reset complete. Seeded 5 RBAC Groups and admin@autoriders.in (ID=1). Cache cleared.")


if __name__ == "__main__":
    main()

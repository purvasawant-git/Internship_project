r"""
Cleanly reset the AutoRiders database, keep only the primary Super Admin (reset to ID=1),
reset AUTO_INCREMENT / sequence counters to 1, and clear all cache memory.

Usage:
  cd backend_django
  .\.venv\Scripts\python.exe scripts/reset_database_clean_state.py --dry-run
  .\.venv\Scripts\python.exe scripts/reset_database_clean_state.py --execute
"""
import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

import django  # noqa: E402

django.setup()

from django.core.cache import cache  # noqa: E402
from django.db import connection, transaction  # noqa: E402
from apps.accounts.models import AdminRole, AdminUser, Branch  # noqa: E402
from apps.accounts.rbac import ensure_default_roles  # noqa: E402
from apps.attendance.models import (  # noqa: E402
    AttendanceConfig,
    AttendanceFlagResolution,
    AttendanceMaster,
    HolidayList,
)
from apps.leaves.models import DriverLeave  # noqa: E402
from apps.audit.models import AuditLog  # noqa: E402
from apps.categories.models import RideCategory  # noqa: E402
from apps.drivers.models import Driver  # noqa: E402
from apps.payroll_inputs.models import (  # noqa: E402
    Arrear,
    DriverSalaryComponent,
    DriverSalaryProfile,
    FinalSettlement,
    Loan,
    LoanInstallment,
    Reimbursement,
    SalaryComponent,
    StopSalary,
)
from apps.payroll_processing.models import PayrollLineItem, PayrollRun  # noqa: E402
from apps.shifts.models import AttendanceAdjustment, ShiftPunch  # noqa: E402

TABLES_TO_RESET = [
    "payroll_loan_installments",
    "payroll_line_items",
    "payroll_runs",
    "payroll_loans",
    "payroll_driver_components",
    "payroll_driver_profiles",
    "payroll_salary_components",
    "payroll_reimbursements",
    "payroll_arrears",
    "payroll_stop_salaries",
    "payroll_final_settlements",
    "attendance_flag_resolutions",
    "attendance_adjustments",
    "attendance_master",
    "shift_punches",
    "driver_leave",
    "holiday_list",
    "attendance_configs",
    "audit_log",
    "drivers",
    "ride_categories",
    "branches",
]


def _reset_auto_increment(cursor, table: str, next_id: int = 1) -> None:
    vendor = connection.vendor
    if vendor == "mysql":
        cursor.execute(f"ALTER TABLE `{table}` AUTO_INCREMENT = %s", [next_id])
    elif vendor == "postgresql":
        cursor.execute(
            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), %s, false)",
            [next_id],
        )
    elif vendor == "sqlite":
        cursor.execute("DELETE FROM sqlite_sequence WHERE name = %s", [table])


def main():
    parser = argparse.ArgumentParser(description="Reset database, keep Super Admin, reset IDs to 1, and clear cache.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Preview counts without modifying the database.")
    group.add_argument("--execute", action="store_true", help="Execute the full database and cache reset.")
    args = parser.parse_args()

    super_admin = (
        AdminUser.objects.filter(role=AdminRole.SUPER_ADMIN, is_active=True)
        .order_by("id")
        .first()
    )
    if not super_admin:
        print("[ERROR] No active Super Admin found. Aborting to prevent locking out all admins.")
        sys.exit(1)

    print(f"Preserving Super Admin: id={super_admin.id}, email={super_admin.email}")
    print(f"Drivers to delete: {Driver.objects.count()}")
    print(f"Other Admins to delete: {AdminUser.objects.exclude(id=super_admin.id).count()}")
    print(f"Shifts to delete: {ShiftPunch.objects.count()}")
    print(f"Attendance records to delete: {AttendanceMaster.objects.count()}")
    print(f"Audit logs to delete: {AuditLog.objects.count()}")

    if args.dry_run:
        print("\n[DRY-RUN] No changes were made. Pass --execute to apply.")
        return

    with transaction.atomic():
        # 1. Delete Payroll & Loans
        LoanInstallment.objects.all().delete()
        PayrollLineItem.objects.all().delete()
        PayrollRun.objects.all().delete()
        Loan.objects.all().delete()
        DriverSalaryComponent.objects.all().delete()
        DriverSalaryProfile.objects.all().delete()
        SalaryComponent.objects.all().delete()
        Reimbursement.objects.all().delete()
        Arrear.objects.all().delete()
        StopSalary.objects.all().delete()
        FinalSettlement.objects.all().delete()

        # 2. Delete Attendance, Shifts & Audit
        AttendanceFlagResolution.objects.all().delete()
        AttendanceAdjustment.objects.all().delete()
        AttendanceMaster.objects.all().delete()
        ShiftPunch.objects.all().delete()
        DriverLeave.objects.all().delete()
        HolidayList.objects.all().delete()
        AttendanceConfig.objects.all().delete()
        AuditLog.objects.all().delete()

        # 3. Delete Drivers, Categories & Branches
        Driver.objects.all().delete()
        RideCategory.objects.all().delete()
        Branch.objects.all().delete()

        # 4. Delete all non-Super-Admin users and normalize Super Admin to ID = 1
        super_admin.allowed_branches.clear()
        super_admin.allowed_categories.clear()
        AdminUser.objects.exclude(id=super_admin.id).update(created_by=None)
        AdminUser.objects.exclude(id=super_admin.id).delete()

        with connection.cursor() as cursor:
            if connection.vendor == "mysql":
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0")

            for tbl in TABLES_TO_RESET:
                _reset_auto_increment(cursor, tbl, 1)

            if super_admin.id != 1:
                cursor.execute("UPDATE admin_users SET id = 1 WHERE id = %s", [super_admin.id])
            cursor.execute(
                "UPDATE admin_users SET branch_id = NULL, created_by_id = NULL, token_version = token_version + 1 WHERE id = 1"
            )
            _reset_auto_increment(cursor, "admin_users", 2)

            if connection.vendor == "mysql":
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

        # 5. Re-seed default RBAC roles & permissions
        ensure_default_roles()

    # 6. Clear cache memory (Django cache + Redis if configured)
    cache.clear()
    try:
        from django_redis import get_redis_connection

        get_redis_connection("default").flushdb()
    except Exception:
        pass

    print("\n[SUCCESS] Database reset complete. Only Super Admin (ID=1) remains, all IDs start at 1, and cache is cleared.")


if __name__ == "__main__":
    main()

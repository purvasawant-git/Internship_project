1. MySQL Table & Column Mismatches (01_mysql_attendance.sql vs. Django ORM)

Django's ORM builds SQL queries using the exact table and column names in backend_django/apps/*/models.py. If you point Django straight at a database created from 01_mysql_attendance.sql:

Missing tables: Queries to Django-only tables (rbac_roles, rbac_permissions, attendance_configs, attendance_adjustments, payroll_line_items, payroll_loans, etc.) fail immediately with Table 'attendance.<name>' doesn't exist.
Missing columns: Even on shared tables, Django expects columns that don't exist in the SQL file (e.g., drivers.emp_code, attendance_master.duty_minutes, driver_leave.date, payroll_runs.month, admin_users.token_version), causing Unknown column errors.
Migrations collide: Because every Django model currently has managed = True (the default), running manage.py migrate on top of 01_mysql_attendance.sql will fail on CREATE TABLE because tables like audit_log, branches, and drivers already exist.

2. MongoDB (mongo_init.js) Is Not Supported by Django's ORM
Django's built-in ORM (django.db) only speaks SQL—it cannot query or migrate MongoDB collections (autoriders_docs).
Using the collections in mongo_init.js (attendance_configs, attendance_audits, salary_configs, tax_regime_rules, expense_ocr_results, and the 5 time-series collections) requires adding pymongo to requirements.txt and writing explicit Python service calls instead of Django models.

3. Single DATABASE_URL vs. 3 Restricted MySQL Users
base.py connects with a single DATABASE_URL (plus an optional READ_REPLICA_URL).
If you plug in svc_operations, svc_attendance, or svc_payroll as DATABASE_URL, Django will get command denied errors whenever another app's endpoint runs (unless db_router.py routes each app to its own DB alias, or you use a combined app user).

4. Redis (redis.conf) Already Works Directly
Unlike MySQL and MongoDB, Redis has no fixed table schema, so Django already uses redis.conf directly for caching, login rate-limiting, JWT token-version checks, and Celery.


# AutoRiders — Project Context (read this first, every session)

## Business
AutoRiders is a chauffeur/driver company with 17 branches across India.
Drivers punch in/out via the Flutter driver-app. Admins manage everything in admin-web.
Backend: Django REST (backend_django/), recently migrated from FastAPI. Frontend: React+TS (admin-web/).

## Hierarchy
Branch (17) → Ride Category → Shift(s) → Drivers
- Each branch has two category TYPES:
  - CORPORATE: clients who contract AutoRiders directly.
  - STR: cars supplied to partner companies (e.g., Uber, Novotel, Shell). Many STR categories per branch, e.g., "STR - Novotel".
- Each ride category defines its own shift timings and duty hours. All drivers in a category inherit that shift unless overridden per driver.

## Attendance rules (FIRST PRIORITY)
Moved to `backend_django/apps/attendance/README.md` (read before editing attendance).

## Leaves & Holidays
Moved to `backend_django/apps/leaves/README.md` (read before editing leaves or holidays).

## Access control (RBAC)
Fully dynamic, checkbox-based: a super admin can grant/hide any module or action for any role.
Data is also scoped by branch and category.
Two main operator types:
- Accounts/Billing operator: payroll.
- HR/Normal operator: shifts, duties, daily attendance, leaves.

## Current scope
IN SCOPE NOW: Attendance (priority 1), Shifts/Duties, Leave, Masters (drivers, admins, categories, branches, RBAC).
LATER: Payroll, Dashboard, Live, Verify, Published Info, Admin Tools — currently demo/frontend-only.
Driver app is working; do not change its API contract unless explicitly told.

## Rules for the AI agent
- Do not read whole files when grep or a line range is enough.
- Make the smallest change that solves the task. No refactors unless asked.
- Show changes as diffs; do not re-explain unchanged code.
- Never modify migrations that are already applied; create new ones.
- The old FastAPI code is reference only; do not copy it in unless asked.
- Before editing code in apps/<x>, read apps/<x>/README.md. If your change alters endpoints, rules, or status, update that README in the same change and keep it under 60 lines.
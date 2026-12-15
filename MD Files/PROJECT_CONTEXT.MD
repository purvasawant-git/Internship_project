# AutoRiders — Project Context (read this first, every session)

## Business
AutoRiders is a chauffeur/driver company with 17 branches across India.
Drivers punch in/out via the Flutter `driver-app/`. Admins manage everything in `admin-web/`.
Backend: Django REST (`backend/`) on PostgreSQL 16 + MongoDB + Redis + Celery, using SimpleJWT auth. Frontend: React+TS (`admin-web/`).

## Hierarchy
Branch (17) → Ride Category → Shift(s) → Drivers
- Each branch has two category TYPES:
  - CORPORATE: clients who contract AutoRiders directly.
  - STR: cars supplied to partner companies (e.g., Uber, Novotel, Shell). Many STR categories per branch, e.g., "STR - Novotel".
- Each ride category belongs to a single branch (`branch` FK) and defines its own shift timings and duty hours. Drivers inherit that shift unless overridden per driver.

## Attendance, Leaves & Holidays
- `backend/apps/attendance/README.md`: Attendance evaluation (`flag_mask` bitmask), `HolidayList` (`branch`/`ride_category` NULL FKs, PostgreSQL `nulls_distinct=False`), and hierarchical `attendance_configs` in MongoDB (`apps/core/mongo.py`).
- `backend/apps/leaves/README.md`: `DriverLeave` (`from_date`–`to_date`, `days`, `duration_type`, `approve_leave` restricted to `SA`/`BA`).

## Access control (RBAC)
Code-managed 5-role Django Group system (`accounts.User` with `AUTH_USER_MODEL = "accounts.User"`):
- Roles: `super_admin` (`SA`), `branch_admin` (`BA`), `operator` (`OP`), `payroll_manager` (`PM`), `viewer` (`VW`).
- Exact 22-permission matrix: `MD Files/ROLE_PERMISSION_MATRIX.md` (no UI permission checkboxes).
- Scoping: `SA` bypasses scope; `BA`, `OP`, `PM`, and `VW` are branch/category-scoped (`AdminBranchScope` / `AdminCategoryScope`; empty scope = no access).
- `view_sensitive_profile` (`PAN`, `bank_account_no`, `IFSC`, `PF`) is restricted to `SA` and `PM` and stripped from exports for other roles.

## Payroll Architecture
One-way 3-app split (`payroll_inputs` ← `payroll_processing` ← `payroll_published`):
- `PL/pgSQL` triggers enforce immutability on locked/published/paid runs and `payroll_stage_log`.
- Maker-Checker enforced: the admin who computes a payroll run cannot verify, lock, or publish it.
- Flexible `salary_configs` and `tax_regime_rules` are versioned in MongoDB and snapshotted into `payroll_lines.package_snapshot`.

## Current scope
- Backend models, PostgreSQL 16 migrations, SimpleJWT auth, RBAC, MongoDB/Outbox services, and core endpoints are implemented and tested.
- `admin-web` auth, RBAC, core operational pages, Live, and Who Is In are wired (`MD Files/FRONTEND_BACKEND_INTEGRATION_STATUS.md`); remaining UI/backend tasks are tracked in `MD Files/PROJECT_TODO.md`.
- `driver-app` uses SimpleJWT (`access_token` + `refresh_token` rotation) and `{"detail": "..."}` error contracts; do not break its API contract.

## Rules for the AI agent
- Do not read whole files when grep or a line range is enough.
- Make the smallest change that solves the task. No refactors unless asked.
- Show changes as diffs; do not re-explain unchanged code.
- Never modify migrations that are already applied; create new ones (PostgreSQL 16 + Django migrations are the single schema source of truth).
- Before editing code in `backend/apps/<x>`, read `backend/apps/<x>/README.md` if present. If your change alters endpoints, rules, or status, update that README and keep it under 60 lines.

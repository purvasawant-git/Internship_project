# Django Architecture & Database Design Decisions

> **Purpose:** Single combined tracker of all architectural, database, auth, and app-boundary decisions from `DATABASE_TABLE_CLASSIFICATION_DJANGO.md` and our engineering review.
>
> - **ACCEPTED:** Approved (either already implemented in `backend_django` / `admin-web` or ready to follow as-is).
> - **REJECTED:** Contains a technical flaw, contradiction, or risk. Each item lists the exact issue and the recommended fix so we can resolve them one by one.

---

## 1. ACCEPTED Design Decisions

### A. App Boundaries & Codebase Structure (Already Implemented)
| # | Decision | Status | Details |
|---|---|---|---|
| A1 | **One-way Payroll Split** (`payroll_inputs` ← `payroll_processing` ← `payroll_published`) | Implemented | Decoupled `LoanInstallment.payroll_line_item` into `payroll_line_item_id` (`PositiveBigIntegerField`) to eliminate circular coupling; preserved all DB tables via `SeparateDatabaseAndState` migrations. |
| A2 | **Consolidate Dashboard Endpoints in `apps.dashboard`** | Implemented | Moved `AdminDashboardSummaryView` (`/v1/admin/dashboard/summary`) and `AdminOnDutyView` (`/v1/admin/dashboard/on-duty`) from `apps.shifts` into `apps.dashboard`. |
| A3 | **Consolidate `HolidayList` in `apps.attendance` & `DriverLeave` in `apps.leaves`** | Implemented | Moved `DriverLeave` model + leave endpoints into `apps.leaves` (`SeparateDatabaseAndState`); moved `HolidayDetailView` (`DELETE /v1/admin/holidays/<id>`) into `apps.attendance` alongside `GET`/`POST`. |
| A4 | **DRF Exception Handler** | Implemented | Replaced `fastapi_compatible_exception_handler` with `drf_flat_detail_exception_handler` in `apps/core/exceptions.py`, preserving `{"detail": "<string>"}` for Flutter/React. |
| A5 | **Remove FastAPI Leftovers** | Implemented | Removed `uvicorn` from `requirements.txt`, commented `fastapi_backend` from `nginx/default.conf`, `alembic_version` from `db_init/01_mysql_attendance.sql`, and stale FastAPI comments. |
| A6 | **Clean Attendance Route & Label in `admin-web`** | Implemented | Renamed sidebar sub-tab `Overview` → `Attendance` in `AppLayout.tsx`; removed duplicate `/chauffeur/attendance` route in `App.tsx` (`/attendance` is canonical). |

### B. Target Database, Auth & Storage Decisions (Accepted for Target Design)
| # | Decision | Status | Details |
|---|---|---|---|
| B1 | **Single Custom User Model (`accounts.User`)** | Accepted | `AUTH_USER_MODEL = "accounts.User"` for both admins (`username = email`) and drivers (`username = mobile`), with 1:1 `AdminProfile` and `Driver` tables. |
| B2 | **5 Mandatory Roles via Django Groups** | Accepted | `super_admin` (`SA`), `branch_admin` (`BA`), `operator` (`OP`), `payroll_manager` (`PM`), `viewer` (`VW`) mapped to `auth_group` + custom `Meta.permissions`. Branch/category scope applies to **BA, OP, PM, and VW**; only **SA** bypasses scope. Finalized matrix in `ROLE_PERMISSION_MATRIX.md`. |
| B3 | **Empty DB Cutover (Skip Legacy Data Migration)** | Accepted | Start with an empty database and seed 1 `super_admin` login, avoiding `legacy_id_map`, dirty hash cleanup, and ID remapping. |
| B4 | **Django Migrations as Single Schema Source of Truth** | Accepted | Retire Alembic; use `makemigrations` / `migrate` only. Set explicit `Meta.db_table` on business tables. |
| B5 | **Split `drivers` and `employee_profiles`** | Accepted | Keeps high-frequency punch queries lean and isolates sensitive KYC/bank/PAN/PF fields (`*_enc` via `apps/core/crypto.py`) for DPDP Act 2023 compliance. |
| B6 | **Flexible Configs in MongoDB (`attendance_configs`, `salary_configs`, `tax_regime_rules`)** | Accepted *(with safeguards in Rejected #7)* | Per-branch/per-driver dynamic rules live in MongoDB; `AttendanceConfig` Django model is to be removed via `DeleteModel` migration. |
| B7 | **Unified Audit Split (`audit_log` vs Mongo `attendance_audits`)** | Accepted | PostgreSQL `audit_log` for security/master events (logins, role/scope changes, resets); MongoDB `attendance_audits` (via `outbox_events`) for shift/attendance edits & waivers. |
| B8 | **PostgreSQL Optimistic Locking & Financial Protections** | Accepted | `version` column with `UPDATE ... WHERE version = x` on `shift_punches`; `DecimalField` for all money; `on_delete=PROTECT` on financial/historical FKs. |
| B9 | **Redis Ephemeral & Geo Keys** | Accepted | Keep `driver:geo:live`, `driver:location:{id}`, `location:updates:{branch_id}`, `idem:{request_id}`, `lock:{job_name}`, `config:att:{driver_id}`, `geo:addr:{lat3}:{lng3}`. Retire `session:driver:*` / `session:admin:*`. |
| B10 | **Required Python Packages (To Install Later)** | Accepted | Add `pymongo>=4.10,<5.0` and `djangorestframework-simplejwt>=5.4,<6.0` to `requirements.txt` (keep `psycopg[binary]>=3.2,<4.0`; drop `PyMySQL` and `influxdb-client`). |
| B11 | **1 Runtime DB User (`svc_app`) + 1 Migration User (`svc_migrate`)** | Accepted | *(Fixed R1, R5)* Single runtime DB user (`svc_app`: `SELECT, INSERT, UPDATE, DELETE` + `USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public`) for the Django monolith so ORM FKs, `select_related()`, and `transaction.atomic()` work across all apps; `svc_migrate` handles DDL/triggers only. |
| B12 | **Fresh Initial Migrations with `AUTH_USER_MODEL = "accounts.User"`** | Accepted | *(Fixed R2)* Drop the DB, delete old migrations (keep `__init__.py`), set `AUTH_USER_MODEL = "accounts.User"`, repoint FKs, run fresh `makemigrations` + `migrate`, and call `create_permissions()` before seeding the 5 Groups in `RunPython`. |
| B13 | **SimpleJWT `token_blacklist` + Short Access Tokens (5–15 min)** | Accepted | *(Fixed R3)* Single revocation system (no `token_version` + Redis). Blacklist `OutstandingToken`s on logout, deactivation, and ownership transfer; SimpleJWT checks `User.is_active` per request; sync `Driver.is_active` with `User.is_active`. |
| B14 | **Protected `super_admin` Group & Atomic Transfer Ownership** | Accepted | *(Fixed R4)* Central RBAC helper returns `True` for `super_admin`; lock `PUT`/`PATCH`/`DELETE` on `super_admin` Group in APIs; never use `DjangoModelPermissions` without the custom RBAC helper; Transfer Ownership promotes new `SA`, demotes old `SA`, blacklists old refresh tokens, and writes `audit_log`. |
| B15 | **`holiday_list` Native NULL Uniqueness & `is_national` Check** | Accepted | *(Fixed R6)* Use PostgreSQL 15+ native `UniqueConstraint(fields=["date", "branch", "ride_category"], nulls_distinct=False)` (single `ride_category` FK, no generated columns needed), plus `is_national` `CheckConstraint` and `transaction.atomic()`. |
| B16 | **MongoDB Config Validation, Atomic Versioning & Postgres Snapshots** | Accepted | *(Fixed R7)* Validate PostgreSQL IDs + Pydantic/dataclass schema before writing Mongo; version atomically (Mongo transaction, insert-new-before-closing-old, or single-doc version array); fail runs on missing rules; snapshot resolved rules into `payroll_lines.package_snapshot` (`JSONB`). |
| B17 | **PostgreSQL Triggers for Locked Payroll Immutability** | Accepted | *(Fixed R8)* Raw-SQL PostgreSQL `PL/pgSQL` `BEFORE UPDATE` / `BEFORE DELETE` triggers (`RAISE EXCEPTION` using `IS DISTINCT FROM`), allowing only forward run transitions (`VERIFIED -> LOCKED -> PUBLISHED -> PAID`) and `payment_status`, `utr_reference`, `updated_at` on `payroll_lines`. Trigger tests run on PostgreSQL. |
| B18 | **Strip Sensitive Fields on Export Without `view_sensitive_profile`** | Accepted | Export endpoints (`export_data` / `export_payroll`) must strip `PAN`, `bank_account_no`, `IFSC`, and `PF_number` whenever the caller lacks `view_sensitive_profile` (e.g., `VW` and `BA`). |
| B19 | **PostgreSQL 16 as Primary RDBMS** | Accepted | Switch from MySQL 8.0 to **PostgreSQL 16** (`postgres:16-alpine` in `db_init/docker-compose.yml`). Gives transactional DDL, native `JSONB`, MVCC row locks, and `nulls_distinct=False` on `UniqueConstraint`. |

---

## 2. Pending Implementation (Next Stage)

| # | Item | Details | Next Step | Status |
|---|---|---|---|---|
| **R9** | **Schema & Model Mismatch: Doc vs. Current `backend_django`** | Current `backend_django` models/tables (`payroll_salary_components`, `payroll_line_items`, `DriverLeave` single `date`, `HolidayList` M2M, no `employee_profiles` or `outbox_events`) differ from the doc's final schema (`payroll_lines`, `payroll_groups`, `payroll_stage_log`, etc.). | Rewrite `backend_django` models/migrations to match the doc's final schema. | Next Stage |

---

## 3. Confirmed Business Decisions
1. **`payroll_manager` scope:** Always **branch/category-scoped** (same as `BA`, `OP`, `VW`; only `SA` bypasses scope).
2. **Payroll maker-checker:** **Enforced** — the user who processes a run cannot verify or lock that same run; another `PM`, a `BA` of that branch, or `SA` must verify/lock it.
3. **Django Admin site:** **Disabled in production**; enabled only locally/staging/testing for developers using `is_superuser`.
4. **Role-permission matrix:** Finalized in [ROLE_PERMISSION_MATRIX.md](file:///c:/Autoriders_Group/Automations/Internship_project/ROLE_PERMISSION_MATRIX.md) (`view_sensitive_profile` = `SA`/`PM` only; `approve_leave` = `SA`/`BA` only; `export_data`/`export_payroll` = `SA`/`BA`/`PM`/`VW`, stripping sensitive fields when caller lacks `view_sensitive_profile`; `view_audit_logs` & `manage_holidays` = `SA`/`BA`).
5. **Time-series store:** **Always MongoDB Time Series** (`driver_location_history`, `duty_analytics`, `dashboard_metrics`, `api_metrics`, `server_metrics`).

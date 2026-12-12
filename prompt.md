Analyzed DATABASE_TABLE_CLASSIFICATION.md:L1-210
Ran list db_init and backend_django files
Analyzed 01_mysql_attendance.sql:L1-800
Analyzed README.md:L1-15
Analyzed mongo_init.js:L1-143
Analyzed docker-compose.yml:L1-23
Analyzed 01_mysql_attendance.sql:L801-1007
Analyzed base.py:L1-173
Analyzed db_router.py:L1-25
Ran check Django model Meta options · Exited with code 1
Ran search Django model classes and Meta options
Analyzed requirements.txt:L1-17
Ran check for MongoDB, outbox, and employee_profiles in Django
Analyzed models.py:L1-70
Analyzed models.py:L1-120

No — the current database in `db_init` is **not** ready for Django as-is. While the database design itself (`MySQL` + `MongoDB` + `Redis`) is solid, there are **Django framework requirements** missing from `db_init` and **major schema mismatches** between `db_init` and `backend_django`.

---

### 1. Django Framework Requirements (Missing in `db_init`)

* **Django System Tables Missing in [01_mysql_attendance.sql](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/db_init/01_mysql_attendance.sql)**
  * [base.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/config/settings/base.py#L17-L40) enables `django.contrib.admin`, `auth`, `contenttypes`, `sessions`, and `messages`.
  * `01_mysql_attendance.sql` only has FastAPI's `alembic_version` table and lacks Django's required tables (`django_migrations`, `django_content_type`, `auth_permission`, `auth_group`, `auth_user`, `django_session`, `django_admin_log`, plus their M2M join tables).
  * **Requirement**: Either run `migrate` with a privileged user to create them, or strip unused `django.contrib.*` apps from `INSTALLED_APPS` if using pure DRF + custom JWT (note: `django_migrations` is still needed if using Django migrations).
* **Service User Privileges (`svc_operations`, `svc_attendance`, `svc_payroll`)**
  * [01_mysql_attendance.sql](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/db_init/01_mysql_attendance.sql#L963-L1005) only grants row-level `SELECT`/`INSERT`/`UPDATE`/`DELETE` on specific domain tables.
  * **Requirements**:
    * None of these users have DDL (`CREATE`, `ALTER`, `DROP`, `INDEX`, `REFERENCES`) or access to `django_migrations` / `django_*` / `auth_*` tables — you need a separate privileged migration user for `manage.py migrate` and test database creation.
    * `backend_django` currently configures only a single `default` DB (plus optional `replica` in [db_router.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/config/db_router.py)). Using `svc_operations`, `svc_attendance`, and `svc_payroll` separately requires multiple `DATABASES` entries and a custom `DATABASE_ROUTERS` router; using just one of them for the whole Django app will fail on tables outside its grants (e.g., `svc_payroll` cannot read `admin_users` or write `audit_log`).
* **Migration Ownership (`managed = False` vs `--fake-initial`)**
  * Because `01_mysql_attendance.sql` already creates and seeds all domain tables, Django models targeting existing tables must either set `managed = False` in `Meta` or use `--fake-initial` so Django does not attempt to recreate existing tables.
* **MySQL Driver & Charset/Timezone Wiring**
  * [requirements.txt](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/requirements.txt#L9) lists `PyMySQL` (not `mysqlclient`), which requires `pymysql.install_as_MySQLdb()` at Django startup to work with `django.db.backends.mysql`.
  * `01_mysql_attendance.sql` uses `utf8mb4_unicode_ci` and `TIME_ZONE='+00:00'`, while [base.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/config/settings/base.py#L124-L126) sets `TIME_ZONE = "Asia/Kolkata"` and `USE_TZ = True`. Ensure `OPTIONS: {"charset": "utf8mb4"}` is configured and MySQL timezone tables are populated if using DB-level timezone conversions.

---

### 2. Schema & Architecture Gaps Between `db_init` and `backend_django`

`db_init` (and [DATABASE_TABLE_CLASSIFICATION.md](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/DATABASE_TABLE_CLASSIFICATION.md)) reflects the redesigned hybrid **MySQL + MongoDB + Outbox** architecture, whereas `backend_django` models still reflect the older monolithic SQL schema:

* **Tables in `backend_django` that do NOT exist in `01_mysql_attendance.sql`**:
  * `rbac_permissions`, `rbac_roles`, and M2M tables (`admin_users_allowed_branches`, `admin_users_allowed_categories`, `rbac_roles_permissions`) in [apps/accounts/models.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/apps/accounts/models.py).
  * `attendance_configs`, `attendance_flag_resolutions` in `apps/attendance/models.py` (moved to MongoDB in [mongo_init.js](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/db_init/mongo_init.js)).
  * `attendance_adjustments` in `apps/shifts/models.py` (moved to MongoDB `attendance_audits`).
  * `payroll_salary_components`, `payroll_driver_profiles`, `payroll_driver_components`, `payroll_loans`, `payroll_line_items`, `payroll_loan_installments`, `payroll_reimbursements`, `payroll_stop_salaries`, `payroll_final_settlements` in `apps/payroll/models.py`.
* **Tables in `01_mysql_attendance.sql` missing from `backend_django` models**:
  * `employee_profiles` (1:1 KYC/bank/ESIC table split from `drivers`)
  * `outbox_events` (transactional outbox for async MongoDB sync)
  * `persistent_sessions` (Remember Me / refresh tokens)
  * `payroll_groups`, `allowance_types`, `payroll_lines`, `payroll_extra_allowances`, `payroll_deduction_entries`, `driver_loans`, `loan_repayment_schedule`, `reimbursement_claims`, `salary_holds`, `final_settlements`, `payroll_stage_log`
* **Column Mismatches on Shared Tables**:
  * `branches`: `01_mysql_attendance.sql` has `state` and no `created_at`; [Branch](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/apps/accounts/models.py#L20-L28) has `created_at` and no `state`.
  * `admin_users`: [AdminUser](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/apps/accounts/models.py#L65-L115) defines `custom_role` (`custom_role_id`) and `token_version`, neither of which exists in `01_mysql_attendance.sql`.
  * `drivers`: [Driver](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/apps/drivers/models.py#L6-L63) still includes `login_type`, `emp_code`, `designation`, `custom_reporting_from`/`to`, and KYC/bank fields (`dob`, `doj`, `dl_number`, `pan_number`, `bank_*`, `pf_number`, `esic_number`, `uan_number`), which were removed or moved to `employee_profiles` in `01_mysql_attendance.sql`.
* **MongoDB Integration Missing in `backend_django`**:
  * [mongo_init.js](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/db_init/mongo_init.js) sets up `autoriders_docs` with 5 document collections (`attendance_audits`, `attendance_configs`, `salary_configs`, `tax_regime_rules`, `expense_ocr_results`) and 5 time-series collections (`driver_location_history`, `duty_analytics`, `dashboard_metrics`, `api_metrics`, `server_metrics`), but `pymongo` is not in [requirements.txt](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/requirements.txt) and there is no MongoDB client or `outbox_events` consumer in `backend_django`.

---

### Summary
If you want to keep `db_init` untouched:
1. **Add/provision Django's internal tables** (`django_migrations`, `auth_*`, `django_session`, etc., or disable unused `django.contrib.*` apps) using a migration-capable DB user.
2. **Update `backend_django` models, `requirements.txt` (`pymongo`, `PyMySQL` hook), and `DATABASES`/router config** to match `01_mysql_attendance.sql` + `mongo_init.js` rather than the older SQL schema.

To keep all **`db_init`** tables as the single source of truth while running **`backend_django`** with full **ACID** compliance and **zero table duplication**, here is the exact fix:

---

### 1. Add Only Django's Framework Tables (Zero Overlap with `db_init`)
Django's internal tables do not collide with your `db_init` business tables (`drivers`, `admin_users`, `persistent_sessions`, etc.) as long as you do not use `auth_user` for your app's drivers/admins:

* **Minimum required**:
  * `django_migrations` — required if you use Django's migration runner.
* **Only if you use Django Admin (`/admin/`) or Django's built-in session/permission system**:
  * `django_content_type`, `auth_permission`, `auth_group`, `auth_group_permissions`, `auth_user`, `auth_user_groups`, `auth_user_user_permissions`, `django_session`, `django_admin_log`.
* **Recommended (cleanest)**: Since your API uses custom JWT + Redis + `persistent_sessions` (`admin_users` / `drivers`), remove `django.contrib.admin`, `auth`, `sessions`, and `messages` from `INSTALLED_APPS` in [base.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/config/settings/base.py#L17-L23) if `/admin/` is not needed. That leaves only `django_migrations` (and `django_content_type` if kept), preventing unused `auth_user` / `django_session` tables from existing alongside `admin_users` / `persistent_sessions`.

---

### 2. Eliminate Duplicate / Conflicting Models in `backend_django`
Right now, `backend_django` defines older table names that would create **duplicate parallel tables** if `migrate` ran. Fix this in Django without changing `db_init`:

1. **Map models 1-to-1 to `db_init` tables with `managed = False`** (so Django reads/writes the exact `db_init` tables and never alters or duplicates them):
   * `drivers` + new `EmployeeProfile` model → `employee_profiles` (1:1 PK/FK `driver_id`; remove the duplicated HR/KYC/bank fields from `Driver`).
   * `branches` (add `state`, remove `created_at`).
   * `admin_users` (remove `custom_role`, `token_version`, and M2M tables `allowed_branches`/`allowed_categories`, since `01_mysql_attendance.sql` uses `allowed_branch_ids` and `allowed_category_ids` JSON columns).
   * Replace legacy `payroll_*` models in `apps/payroll/models.py` with models pointing to `db_init` tables: `payroll_groups`, `allowance_types`, `payroll_runs`, `payroll_lines`, `payroll_extra_allowances`, `payroll_deduction_entries`, `driver_loans`, `loan_repayment_schedule`, `reimbursement_claims`, `salary_holds`, `payroll_arrears`, `final_settlements`, `payroll_stage_log`.
   * Add `OutboxEvent` (`db_table = "outbox_events"`) and `PersistentSession` (`db_table = "persistent_sessions"`).
2. **Remove MySQL models for MongoDB-offloaded tables**:
   * Remove `attendance_configs`, `attendance_flag_resolutions`, and `attendance_adjustments` from Django MySQL models and route them to MongoDB (`autoriders_docs` in [mongo_init.js](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/db_init/mongo_init.js)) via `pymongo`.
3. **Avoid dual RBAC sources**:
   * Drop `rbac_permissions` and `rbac_roles` from [apps/accounts/models.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/backend_django/apps/accounts/models.py#L34-L62) and use `admin_users.role` + `admin_users.permissions` (JSON) from `db_init` — otherwise you maintain two separate permission systems.

---

### 3. Guarantee Uniqueness & ACID Properties
* **Engine & Charset**: Ensure all newly created Django-only tables (`django_migrations`, etc.) are created with `ENGINE=InnoDB` (MySQL 8.0 default, matching all `db_init` tables) and `utf8mb4_unicode_ci` so transactions, row-level locking, and foreign keys are fully **ACID**-compliant.
* **Atomic Transactions**: Wrap multi-table writes (especially `shift_punches` + `outbox_events`, and payroll run + `payroll_lines` + `payroll_stage_log`) in `transaction.atomic()` (or set `ATOMIC_REQUESTS = True` in `DATABASES`) so MySQL commits or rolls back all related changes together.
* **Uniqueness**: Keep all `UNIQUE KEY` constraints from [01_mysql_attendance.sql](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Driver-copy/db_init/01_mysql_attendance.sql) (`uq_driver_day_shift`, `uq_attendance_day_driver_date`, `uq_payroll_run_scope`, `uq_pl_run_driver`, `uq_claim_code`, `uq_claim_image_sha256`, `uq_persistent_token_hash`) as the DB-level guard, and mirror them with `unique=True` / `Meta.constraints` in Django models for ORM-level validation.
* **DB Privileges Split (Deploy vs. Runtime)**:
  * Use a **migration/admin MySQL user** (with `CREATE`, `ALTER`, `INDEX`, `REFERENCES`) only when running `manage.py migrate` for Django's own tables.
  * For runtime, either configure `svc_operations`, `svc_attendance`, and `svc_payroll` as separate `DATABASES` entries with a custom `DATABASE_ROUTERS` router (plus `SELECT` on any needed `django_*` tables), or use a dedicated runtime app user with `SELECT/INSERT/UPDATE/DELETE` (no DDL) across the required tables.
  
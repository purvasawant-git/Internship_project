# Database Table Classification (Based on UI Usage)

> 🔶 **Django edition.** This is the original FastAPI-era classification with all previous content and design notes preserved. Django changes are added and marked. Search for `🔶` to find every change.
>
> **Marker legend:** `🔶 [DJANGO CHANGE]` schema or design change · `🔶 [DJANGO NOTE]` design note, no schema change · `🔶 [NEW]` new table · `🔶 [REPLACED]` / `🔶 [DROPPED]` table retired · `🔶 [CONFIRM]` needs a business decision.

## 🔶 Django Decisions (FINAL)
| # | Decision | Outcome |
|---|---|---|
| 1 | User model | One custom user model (`accounts.User`) for admins and drivers; admin and driver details live in profile tables linked 1:1. Login identifier is `username` (email for admins, mobile for drivers). |
| 2 | Roles | Five mandatory roles: `super_admin`, `branch_admin`, `operator`, `payroll_manager`, `viewer`. |
| 3 | Authentication | JWT for both the React admin portal and the Flutter driver app (short-lived 5–15 min access token + rotating refresh token with SimpleJWT `token_blacklist` for logout/revocation; `User.is_active` checked per request). |
| 4 | Schema source of truth | Django migrations only (targeting **PostgreSQL 16**). The SQL dump in `db_init` is retired; Alembic is retired. |
| 5 | Attendance configuration | MongoDB only. The Django `AttendanceConfig` model is removed by a new migration. |
| 6 | Table naming (proposed) | Set explicit `Meta.db_table` on legacy business tables so names stay stable (for example `shift_punches`, not `shifts_shiftpunch`). This keeps table-level GRANTs and reports unchanged. New auth tables use Django defaults. |

## 🔶 PostgreSQL 16 Change Summary
| Table | Action |
|---|---|
| `accounts_user` | **NEW** (replaces auth columns of `admin_users` and `drivers`) |
| `accounts_adminprofile` | **NEW** (replaces `admin_users`) |
| `accounts_adminbranchscope`, `accounts_admincategoryscope` | **NEW** (replace JSON scope columns) |
| Groups / permissions / user-group / user-permission tables | **NEW** (Django built-in) |
| Refresh-token blacklist tables | **NEW** (replace `persistent_sessions`) |
| `legacy_id_map` | **NEW, TEMPORARY** (migration only) |
| `drivers` | **CHANGED**: add `user` 1:1; move out password, must_change_password, token_version, login_id; drop `default_category`, `ride_category` text |
| `holiday_list` | **CHANGED**: sentinels (`0`, `'ALL'`) become NULL FKs; `created_by` repointed |
| `audit_log` | **CHANGED**: `admin_id` repointed; new action values |
| `attendance_master`, `attendance_adjustments`, `attendance_flag_resolutions`, `driver_leave` | **FK REPOINTED** to `accounts_user` |
| `payroll_runs`, `payroll_stage_log`, `payroll_extra_allowances`, `payroll_deduction_entries`, `reimbursement_claims`, `salary_holds`, `final_settlements` | **FK REPOINTED** to `accounts_user` |
| `admin_users` | **REPLACED** |
| `persistent_sessions` | **REPLACED** |
| `alembic_version` | **DROPPED** |
| `shift_punches`, `employee_profiles`, `payroll_lines`, `payroll_groups`, `allowance_types`, `payroll_arrears`, `driver_loans`, `loan_repayment_schedule`, `branches`, `ride_categories`, `outbox_events` | No schema change (Django notes only) |

### Shifts (Duties → Shifts)
* **shift_punches** — Stores raw driver punch-in/out timestamps, GPS coordinates, and shift status shown in the Shifts table.
  * **Updated SQL**: id (BIGINT), driver_id (FK drivers.id), branch_id (FK branches.id), business_date, shift_no (1 or 2), punch_in_at, punch_out_at, in_lat, in_lng, in_accuracy_m, in_is_mocked, in_flagged, out_lat, out_lng, out_accuracy_m, out_is_mocked, out_flagged, status (OPEN | CLOSED | ADJUSTED | AUTO_CLOSED | CANCELLED), category, version, updated_at *(removed client_request_id_in, client_request_id_out; deduplication via Redis + UNIQUE driver_id, business_date, shift_no)*.
  * **Frontend Connection**:
    * **Managed in**: Duties → Shifts (Shifts table, Shift Review / Correction modals, Manual Add Shift) and Driver Mobile App (Punch In / Out, Records).
  * 🔶 **[DJANGO NOTE]** No column changes. Model it with an explicit `Meta.db_table = "shift_punches"`, `UniqueConstraint(driver, business_date, shift_no)` and `BigAutoField` PK. `version` is not automatic in Django, so implement optimistic locking in the service layer (update ... WHERE version = x).
  * 🔶 **[DJANGO CHANGE]** `driver_id` / `branch_id` FKs keep their ids; Django `ForeignKey(on_delete=PROTECT)` on both (history must never cascade-delete).
* **attendance_adjustments** *(Legacy — Replaced by MongoDB attendance_audits)* — Logs manual punch-in/out edits made from the Shift Correction and Shift Review modals on the Shifts page.
  * **Current SQL**: id (BIGINT), shift_id (FK shift_punches.id), admin_id (FK admin_users.id), old_values (JSON), new_values (JSON), reason, created_at.
  * **Frontend Connection**:
    * **Managed in**: Duties → Shifts (Shift Review & Shift Correction modals).
  * **Design Note**: Offloaded to MongoDB attendance_audits (via outbox_events) to unify with flag resolutions into one variable-shape audit trail.
  * 🔶 **[DJANGO CHANGE]** `admin_id` FK repointed from `admin_users.id` to `accounts_user.id` (see Data Migration). Table stays legacy; new writes go to Mongo `attendance_audits`.

### Attendance (Chauffeur Management → Attendance / Leave / Holiday List)
* **attendance_master** — Powers the daily Present/Absent/Holiday/Review matrix on the Attendance Overview page.
  * **Updated SQL (Optimal Redesign)**: id (BIGINT), driver_id (FK drivers.id), branch_id (FK branches.id), date, status (present | absent | holiday | overtime | review), worked_on_offday, duty_hours_worked, overtime_hours, allowance_amount, allowance_details (JSON, NULL unless > 0), is_flagged (BOOLEAN, indexed), flag_mask (SMALLINT UNSIGNED bitmask), flag_resolution (pending | approved | rejected, NULL), resolution_reason, resolved_by (FK accounts_user.id), resolved_at, auto_marked, locked_by_override, note, updated_by (FK accounts_user.id), evaluated_at, updated_at *(removed is_in_progress, previous_status, flags/reason_codes JSON, and 6 corrected_* columns)*.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Attendance (Monthly matrix, Waiver modal, Batch save) and Payroll → Process.
  * 🔶 **[DJANGO CHANGE]** `updated_by` and `resolved_by` FKs repointed to `accounts_user.id`. `POST /v1/admin/attendance/resolve-flag` (gated by `approve_flagged_attendance` or `edit_attendance` within branch/category scope) approves/rejects flagged days with a mandatory reason; `PUT /v1/admin/attendance/day` requires `edit_attendance`. Manual edits to `absent`, or `holiday` with no worked shift, zero `overtime_hours`, `duty_hours_worked`, `worked_on_offday`, and `allowance_amount`.
  * 🔶 **[DJANGO NOTE]** `FLAG_SHORTFALL` never applies on holidays or weekly offs; `AUTO_CLOSED` shifts go to `review` with `FLAG_MISSING_PUNCH_OUT` and `0.00` OT. Re-evaluation does not overwrite decisions unless punch times change.
  * 🔶 **[DJANGO NOTE]** `flag_mask` is a bitmask; define the bit meanings as an `IntegerChoices`/constants module in `attendance/rulebook.py` so the frontend and Django agree.
* **attendance_flag_resolutions** *(Legacy — Replaced by MongoDB attendance_audits)* — Records supervisor waivers and allowance overrides submitted through the Attendance Waiver modal.
  * **Current SQL**: id (BIGINT), attendance_day_id (FK attendance_master.id), driver_id (FK drivers.id), date, flag_type, action, admin_id (FK admin_users.id), reason, old_values (JSON), new_values (JSON), created_at.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Attendance (Attendance Waiver modal).
  * **Design Note**: Offloaded to MongoDB attendance_audits (via outbox_events) so all attendance interventions live in one append-only collection.
  * 🔶 **[DJANGO CHANGE]** `admin_id` FK repointed to `accounts_user.id`. Legacy; new writes go to Mongo `attendance_audits`.
* **attendance_configs** *(Legacy — Replaced by MongoDB attendance_configs)* — Previously held flat grace windows, geofence radius, and weekly-off rules in PostgreSQL.
  * **Design Note**: Offloaded to MongoDB attendance_configs (hierarchical driver > category > branch > global, cached 5 min in Redis config:att:{driver_id}). Do not read/write to PostgreSQL attendance_configs once MongoDB is active.
  * 🔶 **[DJANGO CHANGE]** **FINAL: attendance config lives in MongoDB only.** The Django `AttendanceConfig` model (added by `attendance/0002_attendanceconfig_...`) must be removed with a NEW migration (`DeleteModel`). Do not edit or delete the old migration files.
* **driver_leave** — Tracks driver leave requests, senior approvals, and deductions displayed under Chauffeur Management → Leave.
  * **Updated SQL**: id (BIGINT), driver_id (FK drivers.id), leave_type (CL | SL | EL | LWP | adjusted), from_date, to_date, days (DECIMAL 4,1), duration_type (full_day | first_half | second_half), status (pending | approved | rejected | availed), reason, created_by, approved_by (FK admin_users.id), approved_at, created_at.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Leave (Leave Calendar, Employee Leave, Senior Approval), Driver Mobile App (Leave Request), and Payroll → Process.
  * 🔶 **[DJANGO CHANGE]** `created_by` and `approved_by` FKs repointed to `accounts_user.id`. `created_by` may now be a driver (mobile request) or an admin, which is why it points to the shared user table.
* **attendance_holidays (holiday_list)** — Stores branch-scoped, category-scoped, and national holidays managed in Chauffeur Management → Admin Tools → Holiday List.
  * **Updated SQL**: id, date, name, branch_id (0 = all branches / national), category_scope (ALL or category), is_national, created_by (FK admin_users.id) *(removed created_at; UNIQUE date, branch_id, category_scope)*.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Admin Tools → Holiday List and referenced in Attendance evaluation and Payroll → Process.
  * 🔶 **[DJANGO CHANGE]** `branch_id = 0` (meaning all branches) and `category_scope = 'ALL'` are sentinel values that cannot be real FKs. Replace with `branch` = NULL FK and `ride_category` = NULL FK, and use `is_national` (with a `CheckConstraint` requiring both FKs NULL when `is_national=True`). Enforce uniqueness natively in PostgreSQL 15+ via `UniqueConstraint(fields=["date", "branch", "ride_category"], nulls_distinct=False)`, wrapped in `transaction.atomic()`.
  * 🔶 **[DJANGO CHANGE]** `created_by` FK repointed to `accounts_user.id`.

### Driver Master (Master → Driver)
* **drivers** — Core chauffeur registry backing the Drivers Master table, Add/Edit Driver modals, and mobile app authentication.
  * **Updated SQL**: id, name (UK normalized), mobile (UK), login_id, password_hash, branch_id (FK branches.id), ride_category_id (FK ride_categories.id), source_company, employment_type (regular | contractual | adhoc), must_change_password, is_active, token_version, created_at *(removed login_type, emp_code)*.
  * **Frontend Connection**:
    * **Managed in**: Master → Driver (Drivers Registry, Add/Edit Driver modals)
    * **Referenced in**: Duties → Shifts, Live, Chauffeur Management → Attendance / Leave, Payroll, and Driver Mobile App.
  * 🔶 **[DJANGO CHANGE]** **Auth columns move to `accounts_user`:** `password_hash`, `must_change_password`, `token_version`, and the login identifier (the mobile number becomes `accounts_user.username`). `drivers` gets `user` = `OneToOneField(accounts_user)`.
  * 🔶 **[DJANGO CHANGE]** **Dropped as redundant:** `login_id`, `default_category` and `ride_category` (text copies of `ride_category_id`; found in the SQL dump). Only the `ride_category` FK remains.
  * 🔶 **[DJANGO CHANGE]** `is_active` stays on `drivers` as the *employment* status (used by the `(branch_id, is_active)` index and payroll filters). `accounts_user.is_active` is the *login allowed* flag. Deactivating a driver must set both in one service method.
  * 🔶 **[DJANGO NOTE]** `drivers.id` does NOT change, so `shift_punches`, `attendance_master`, payroll and loan FKs need no remapping.
* **employee_profiles** — Sensitive 1:1 HR, KYC, and banking profile restricted strictly to super_admin and payroll_manager.
  * **Updated SQL**: driver_id (PK/FK drivers.id), dob, doj, leaving_date, gender, is_disabled, esic_is_eligible, esic_active_until (YYYYMM), dl_number, dl_expiry, pan_number_enc, bank_name, bank_account_no_enc, bank_ifsc, pf_number_enc, updated_at *(removed designation, esic_number_enc, uan_number_enc; added gender, is_disabled, esic_is_eligible, esic_active_until)*.
  * **Frontend Connection**:
    * **Managed in**: Master → Driver (Driver Profile modal sensitive fields) and Payroll → Process / Published Payslips (PAN, Bank, PF, Gender for PT).
  * 🔶 **[DJANGO NOTE]** No column changes. Model `driver` as `OneToOneField(Driver, primary_key=True)`. The `*_enc` columns need a custom encrypted field backed by `apps/core/crypto.py`, so values are encrypted/decrypted in one place and never appear in logs, admin or serializers by default.
  * 🔶 **[DJANGO NOTE]** Access to this table is gated by the `view_sensitive_profile` permission (super_admin and payroll_manager only), in addition to DB-level GRANTs.
* **Design Notes (Drivers & Auth)**:
  * **Why split drivers and employee_profiles**: Enables PostgreSQL table-level GRANT isolation (DPDP Act 2023) so only svc_payroll reads PAN, Bank Account, IFSC, PF, and DOB while svc_operations/svc_attendance only read drivers; also keeps drivers lean for high-frequency punches. Keeping them together loses this DB-level isolation.
  * **created_at**: Kept on drivers to track app account creation (separate from HR doj); employee_profiles only needs updated_at to audit KYC/bank edits.
  * 🔶 **[DJANGO CHANGE]** The "separate login for drivers vs admins" design is replaced by one `accounts_user` table (see "Django Auth & RBAC"). The reasons for splitting `drivers` and `employee_profiles` (DB-level GRANT isolation under DPDP Act 2023) still stand and are unchanged.

### Admin Master (Master → Admins)
* **admin_users** — Stores portal admin accounts, RBAC roles, and branch/category permissions managed in the Admins Registry page.
  * **Final SQL**: id, name, email (UK), mobile, password_hash, role, branch_id (FK branches.id), allowed_branch_ids (JSON), allowed_category_ids (JSON), permissions (JSON), is_active, must_change_password, last_login_at, created_by_id (FK admin_users.id), created_at.
  * **Frontend Connection**:
    * **Managed in**: Master → Admins
    * **Used in**: Login and Header Profile / Change Password modals.
  * 🔶 **[REPLACED]** by `accounts_user` + `accounts_adminprofile` + `accounts_adminbranchscope` + `accounts_admincategoryscope` + Django Groups/Permissions. The original definition above is kept for reference and migration mapping.
  * 🔶 **[DJANGO CHANGE]** Column mapping: `email` → `accounts_user.username` and `.email`; `password_hash` → `accounts_user.password` (bcrypt, prefix converted); `role` → Django Group; `permissions` JSON → Group permissions + per-user overrides; `allowed_branch_ids` / `allowed_category_ids` JSON → scope tables; `name`, `mobile`, `branch_id`, `created_by_id` → `accounts_adminprofile`; `is_active`, `must_change_password`, `last_login_at` → `accounts_user`.

### 🔶 Django Auth & RBAC (NEW — Django framework)
* **accounts_user** 🔶 **[NEW]** — Single Django custom user model (`AUTH_USER_MODEL = "accounts.User"`) for every login: admins and drivers. Must be set before the first `migrate` on a clean database.
  * **SQL**: id (BIGINT), username (UK; login identifier: email for admins, mobile for drivers), email (nullable, UK), mobile (nullable, UK), password (Django hash), user_type (ADMIN | DRIVER), is_active, is_superuser (reserved for developers/Django admin site in local/staging only; disabled in production), must_change_password, last_login, created_at.
  * **Frontend Connection**: Login (admin portal and driver app), Change Password, Header Profile.
  * **Design Note**: Login identifier is `username`, not `mobile` alone. In the sample data, Super Admin and one branch admin have no mobile number, and admins sign in with email, so mobile cannot be the universal login. `is_superuser` is NOT used for business RBAC; `super_admin` is a protected Group (central RBAC helper returns `True` for `super_admin`, `PUT`/`PATCH`/`DELETE` on the Group is blocked in APIs, and Transfer Ownership is atomic).
* **accounts_adminprofile** 🔶 **[NEW]** — Admin-only details, 1:1 with `accounts_user`. Replaces the non-auth columns of `admin_users`.
  * **SQL**: id, user (1:1 FK accounts_user), name, mobile, branch_id (FK branches.id, home branch), created_by (FK accounts_user.id), created_at, legacy_admin_id (temporary, for migration traceability).
  * **Frontend Connection**: Master → Admins (Admins Registry, Add/Edit Admin, Admin Profile modal, Transfer Ownership).
* **accounts_adminbranchscope** 🔶 **[NEW]** — Which branches an admin may access. Replaces `allowed_branch_ids` JSON.
  * **SQL**: id, admin_profile (FK), branch (FK branches.id), UNIQUE (admin_profile, branch).
* **accounts_admincategoryscope** 🔶 **[NEW]** — Which ride categories an admin may access. Replaces `allowed_category_ids` JSON.
  * **SQL**: id, admin_profile (FK), ride_category (FK ride_categories.id), UNIQUE (admin_profile, ride_category).
  * **Design Note (scope rule)**: `super_admin` bypasses branch/category scope. For every other role, an **empty scope means no access**, never "all". (Legacy `[]` on the super admin row meant "all"; do not carry that meaning over.)
* **Django built-in tables** 🔶 **[NEW]** — `auth_group`, `auth_permission`, `accounts_user_groups`, `accounts_user_user_permissions`, `django_content_type`, `django_migrations` (and `django_session` / `django_admin_log` only if the Django admin site is enabled).
  * **Design Note**: Roles are Groups; business actions are custom permissions declared in each model's `Meta.permissions`. Per-user exceptions use `accounts_user_user_permissions`.
* **token_blacklist_outstandingtoken / token_blacklist_blacklistedtoken** 🔶 **[NEW]** — SimpleJWT refresh-token tracking for logout and revocation. Replaces `persistent_sessions`.
* **legacy_id_map** 🔶 **[NEW, TEMPORARY]** — Used only during data migration: (legacy_table, legacy_id, new_user_id). Keep until the audit sign-off, then drop.

#### 🔶 Final Roles (all 5 mandatory)
Django Groups: `super_admin` (`SA`), `branch_admin` (`BA`), `operator` (`OP`), `payroll_manager` (`PM`), `viewer` (`VW`).

| Django permission | SA | BA | OP | PM | VW |
|---|---|---|---|---|---|
| view_shifts | ✔ | ✔ | ✔ | — | ✔ |
| edit_shifts | ✔ | ✔ | ✔ | — | — |
| view_attendance | ✔ | ✔ | ✔ | ✔ | ✔ |
| edit_attendance | ✔ | ✔ | — | — | — |
| approve_flagged_attendance | ✔ | ✔ | ✔ | — | — |
| view_drivers | ✔ | ✔ | ✔ | ✔ | ✔ |
| edit_drivers | ✔ | ✔ | — | — | — |
| view_categories | ✔ | ✔ | ✔ | ✔ | ✔ |
| edit_categories | ✔ | ✔ | — | — | — |
| manage_admins | ✔ | ✔ (own branches) | — | — | — |
| export_data | ✔ | ✔ | — | ✔ | ✔ |
| export_payroll | ✔ | ✔ | — | ✔ | ✔ |
| view_leave | ✔ | ✔ | ✔ | ✔ | ✔ |
| approve_leave | ✔ | ✔ | — | — | — |
| view_live | ✔ | ✔ | ✔ | — | ✔ |
| view_payroll_inputs | ✔ | ✔ | — | ✔ | ✔ |
| edit_payroll_inputs | ✔ | — | — | ✔ | — |
| process_payroll | ✔ | — | — | ✔ | — |
| verify_payroll | ✔ | ✔ | — | ✔ | — |
| lock_publish_payroll | ✔ | ✔ | — | ✔ | — |
| view_sensitive_profile | ✔ | — | — | ✔ | — |
| view_audit_logs | ✔ | ✔ | — | — | — |
| manage_holidays | ✔ | ✔ (own branches) | — | — | — |

* Branch/category scope applies to `BA`, `OP`, `PM`, and `VW` (only `SA` bypasses scope).
* Export endpoints (`export_data` / `export_payroll`) must strip sensitive fields (`PAN`, `bank_account_no`, `IFSC`, `PF_number`) whenever the caller lacks `view_sensitive_profile`.

### Payroll (Payroll → Inputs / Process / Verify / Published Info)
* **payroll_groups** — Groups drivers by branch, ride category, and pay-cycle day for batch payroll execution.
  * **Updated SQL**: id, name, branch_id (FK branches.id, NULL = all), category_id (FK ride_categories.id, NULL = all), pay_cycle_day, is_active.
  * **Frontend Connection**: Payroll → Process (batch grouping and filter scope).
* **allowance_types** — Master catalog of variable allowance heads (Mobile, Outstation, Bonus, Travel, Cleaning, STR, Other) and taxability flags.
  * **Updated SQL**: id, code (UK), name, is_taxable, is_active.
  * **Frontend Connection**: Payroll → Process (Extra Allowances columns) and Payroll → Published Info → Payslip.
* **payroll_runs** — Monthly payroll batch header tracking status lifecycle, aggregate totals, and audit lock timestamps.
  * **Updated SQL**: id, pay_month (INT YYYYMM), branch_id (FK branches.id, NULL = all), payroll_group_id (FK payroll_groups.id), status (DRAFT | COMPUTED | VERIFIED | LOCKED | PUBLISHED | PAID), total_drivers, total_gross, total_deductions, total_net_pay, locked_by (FK admin_users.id), locked_at, published_at, created_by (FK admin_users.id), created_at.
  * **Frontend Connection**: Payroll → Process, Payroll → Verify → Quick Salary Statement, and Payroll → Published Info.
  * 🔶 **[DJANGO CHANGE]** `locked_by` and `created_by` FKs repointed to `accounts_user.id`.
  * 🔶 **[DJANGO NOTE]** Immutability: once `status` ≥ LOCKED, block updates/deletes via raw-SQL PostgreSQL `PL/pgSQL` `BEFORE UPDATE` / `BEFORE DELETE` triggers (`RAISE EXCEPTION` using `IS DISTINCT FROM`) on `payroll_runs`, `payroll_lines`, `payroll_extra_allowances`, `payroll_deduction_entries`, `loan_repayment_schedule`, and `payroll_stage_log`. Allow only forward status transitions on `payroll_runs` (`VERIFIED -> LOCKED -> PUBLISHED -> PAID`) and `payment_status`, `utr_reference`, `updated_at` on `payroll_lines`. Use `on_delete=PROTECT` everywhere in payroll.
  * 🔶 **[DJANGO NOTE]** **Maker-checker (Enforced):** The user who processes a payroll run (`created_by`) cannot verify or lock that same run; another `PM`, a `BA` of that branch, or `SA` must verify/lock it.
* **offday_allowance_rules** 🔶 **[NEW — Effective-Dated Per Branch]** — Stores `offday_special_allowance` (non-negative ₹) per branch (`branch_id`, `effective_from`, `effective_to`, `ExclusionConstraint` `excl_offday_allowance_branch_no_overlap`), managed from Chauffeur Management → Admin Tools → Leave (`GET/PUT /v1/admin/leave-config`). Paid once per approved worked holiday or weekly off (if unset for the branch, pays `0` and flags `"Off-day allowance not set"`).
* **payroll_lines** — Lean immutable monthly salary snapshot per driver (avoids 53-column bloat using core totals + JSON snapshots + itemized child tables).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), pay_month (INT YYYYMM), driver_id (FK drivers.id), branch_id (FK branches.id), ride_category_id (FK ride_categories.id), days_pay, att_gross_pay, extra_allowances_total, total_ot, total_gross_payout, total_deductions, net_pay (nullable when `salary_missing=True` or `tax_rule_missing=True`), salary_missing (BOOLEAN), tax_rule_missing (BOOLEAN), package_snapshot (JSON — includes `breakdown.allowances.extra_days`/`extra_days_amount`/`offday_allowance` and display-only `breakdown.deductions.pf_empr`/`esic_empr`), attendance_snapshot (JSON — includes frozen counts, `pending_flagged_count`/`dates`/`held_ot_hours`, `extra_days`, `offday_allowance_missing`, `offday_cap_breach`, `gender_missing`), is_stopped, is_manually_edited, payment_status (PENDING | PAID | HOLD), utr_reference, created_at, updated_at.
  * **Frontend Connection**: Payroll → Process (53-column table), Payroll → Verify → Quick Salary Statement, and Payroll → Published Info (Payslip, CTC Payslip, OT Payslip, IT Statement).
  * 🔶 **[DJANGO NOTE]** No column changes. `package_snapshot` and `attendance_snapshot` become `JSONField`. Money columns must be `DecimalField` (never float).
* **payroll_extra_allowances** — Itemized extra allowance entries per driver per payroll run (Mobile, Outstation, Bonus, Travel, Cleaning, STR, Other).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), pay_month (INT YYYYMM), driver_id (FK drivers.id), allowance_code, amount, remarks, created_by (FK admin_users.id).
  * **Frontend Connection**: Payroll → Process (Extra Allowances group) and Payroll → Published Info → Payslip.
  * 🔶 **[DJANGO CHANGE]** `created_by` FK repointed to `accounts_user.id`.
* **payroll_deduction_entries** — Itemized statutory and custom deduction rows per driver per payroll run (PF Emp/Empr, ESIC Emp/Empr, PT, Fines, Penalty, Loan EMI, Extra Adjustments, TDS).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), pay_month (INT YYYYMM), driver_id (FK drivers.id), deduction_type, amount, reason, created_by (FK admin_users.id).
  * **Frontend Connection**: Payroll → Process (Deductions group) and Payroll → Published Info (Payslip, IT Statement).
  * 🔶 **[DJANGO CHANGE]** `created_by` FK repointed to `accounts_user.id`.
* **driver_loans** — Tracks driver loan/advance principals, EMI counts, repaid balances, and up to two guarantor drivers.
  * **Updated SQL**: id, loan_code (UK), driver_id (FK drivers.id), principal, interest_rate, installments, monthly_emi, repaid_amount, balance_amount, granter_1_driver_id (FK drivers.id), granter_2_driver_id (FK drivers.id), status (ACTIVE | CLOSED), disbursed_at, created_at.
  * **Frontend Connection**: Payroll → Inputs → Loan.
* **loan_repayment_schedule** — Tracks month-by-month EMI installments, principal/interest split, and remaining loan balance per payroll run.
  * **Updated SQL**: id (BIGINT), loan_id (FK driver_loans.id), installment_no, due_month (INT YYYYMM), deduction_date, principal_paid, interest_paid, total_emi, remaining_balance, payroll_run_id (FK payroll_runs.id), status (SCHEDULED | DEDUCTED | SKIPPED).
  * **Frontend Connection**: Payroll → Published Info → Loan Statement and Payroll → Process (Loan / Advance deduction).
* **reimbursement_claims** — Stores driver cash expense claims (toll, parking, fuel), MinIO receipt object keys, SHA-256 duplicate guards, and OCR verification status.
  * **Updated SQL**: id (BIGINT), claim_code (UK), driver_id (FK drivers.id), shift_id (FK shift_punches.id, nullable), expense_type (TOLL | PARKING | FUEL | OTHER), bill_date, claimed_amount, approved_amount, ocr_extracted_amount, ocr_status (PENDING | COMPLETED | FAILED), ocr_mismatch_flag, receipt_object_key, image_sha256 (UK), payout_pay_month (INT YYYYMM), status (PENDING | APPROVED | PAID | REJECTED), approved_by (FK admin_users.id).
  * **Frontend Connection**: Payroll → Inputs → Reimbursement, Driver Mobile App (Expense Photo Upload), and Payroll → Process (Reimbursement Amount).
  * 🔶 **[DJANGO CHANGE]** `approved_by` FK repointed to `accounts_user.id`.
* **salary_holds** — Records active or resumed Stop Salary holds for drivers effective from a target payroll month.
  * **Updated SQL**: id, driver_id (FK drivers.id), effective_pay_month (INT YYYYMM), reason, status (HELD | RESUMED), added_by (FK admin_users.id), added_at, resumed_by (FK admin_users.id), resumed_at.
  * **Frontend Connection**: Payroll → Inputs → Stop Salary and Payroll → Process (is_stopped flag).
  * 🔶 **[DJANGO CHANGE]** `added_by` and `resumed_by` FKs repointed to `accounts_user.id`.
* **payroll_arrears** — Tracks retroactive salary revision differences (Basic, HRA, Conv, Other Allowance) queued for payout in a future payroll month.
  * **Updated SQL**: id, driver_id (FK drivers.id), arrear_for_month (INT YYYYMM), payout_pay_month (INT YYYYMM), basic_diff, hra_diff, conv_diff, other_diff, grand_total, status (PENDING | CALCULATED | DISBURSED).
  * **Frontend Connection**: Payroll → Inputs → Arrears and Payroll → Process.
* **final_settlements** — Stores full-and-final (F&F) exit settlements including earned salary, gratuity, leave encashment, deductions, and lock status.
  * **Updated SQL**: id, driver_id (FK drivers.id), leaving_date, settlement_date, earned_salary, gratuity, leave_encashment, deductions, net_pay, is_locked, processed_by (FK admin_users.id), processed_at.
  * **Frontend Connection**: Payroll → Inputs → Final Settlement.
  * 🔶 **[DJANGO CHANGE]** `processed_by` FK repointed to `accounts_user.id`.
* **payroll_stage_log** — Audit log of every payroll run workflow transition (DRAFT → COMPUTED → VERIFIED → LOCKED → PUBLISHED → PAID).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), from_stage, to_stage, admin_id (FK admin_users.id), note, created_at.
  * **Frontend Connection**: Payroll → Verify → Quick Salary Statement (Lock & Publish audit trail).
  * 🔶 **[DJANGO CHANGE]** `admin_id` FK repointed to `accounts_user.id`.

### Other (Master → Categories/Branches & System)
* **branches** — Managed under Master → Branch Category and used as the depot filter across filter tabs.
  * **Updated SQL**: id, name (UK), state (VARCHAR(100)), is_active *(removed created_at)*.
  * **Frontend Connection**:
    * **Managed in**: Master → Branch Category
    * **Used as filter/scope across**: Filter tabs in Duties, Live, Chauffeur Management, Payroll, and Master.
  * 🔶 **[DJANGO NOTE]** No column changes. It is now also the target of `accounts_adminbranchscope` (branch access control).
* **ride_categories** — Managed under Master → Ride Category to define contract shift timings and allowances *(operational defaults only)*.
  * **Updated SQL**: id, name, type (Corporate | STR), branch_id (FK branches.id), reporting_from, reporting_to, working_hours_display, allowances (JSON), is_active.
  * **Frontend Connection**:
    * **Managed in**: Master → Ride Category
    * **Referenced in**: Master → Driver, Duties → Shifts, Chauffeur Management → Attendance / Leave, and Payroll.
  * 🔶 **[DJANGO NOTE]** The existing Django migration `categories/0003_ridecategory_branches_ridecategory_is_global` adds a `branches` M2M and an `is_global` flag, while this document has a single `branch_id` FK. Decide which is correct and update here (see "Reconcile with existing Django migrations").
* **persistent_sessions** — Stores long-lived refresh / Remember Me tokens and active device sessions for drivers and admins.
  * **Updated SQL**: id (BIGINT), user_type (driver | admin), user_id, token_hash (UK), device_id, ip_address, expires_at, revoked_at, created_at.
  * **Frontend Connection**:
    * **Used in**: Login (Remember Me) and Driver Mobile App persistent authentication (no dedicated UI table).
  * **Design Note**: Optional — not needed for short-lived JWT + token_version + Redis sessions; needed only for 30-day Remember Me tokens surviving a Redis flush or multi-device session revocation.
  * 🔶 **[REPLACED]** by SimpleJWT refresh tokens with rotation and blacklisting (`token_blacklist` tables). Multi-device revocation = blacklist `OutstandingToken`s (and `User.is_active` is checked per request).
* **audit_log** — System-wide security and master-data compliance log (ownership transfers, admin creation/deactivation, driver password resets) — strictly separated from shift/attendance edits, which live in MongoDB attendance_audits.
  * **Updated SQL**: id (BIGINT), admin_id (FK admin_users.id, nullable), action, target_type, target_id (BIGINT), details (JSON), created_at.
  * **Frontend Connection**:
    * **Triggered by**: Master → Admins (Transfer Ownership, Add/Edit/Deactivate Admin), Master → Driver (Reset Password, Deactivate), and Login / Security events.
  * **design note** : Keep attendance_audits strictly for shift/attendance edits & waivers (replacing attendance_adjustments and attendance_flag_resolutions), and keep audit_log strictly for security/master events (ownership transfer, admin/driver resets).  
  * 🔶 **[DJANGO CHANGE]** `admin_id` FK repointed to `accounts_user.id` (may now also record driver-initiated security events). Add `login_success`, `login_failed`, `token_revoked`, `role_changed` and `scope_changed` as `action` values. `target_type` + `target_id` stays a plain pair (no GenericForeignKey needed).
* **alembic_version** — Internal Alembic schema migration tracker with no frontend UI.
  * **SQL**: version_num (VARCHAR(32), PK).
  * **Frontend Connection**: None (internal backend CLI / deployment schema versioning only).
  * 🔶 **[DROPPED]** Django tracks schema in its own `django_migrations` table. Retire Alembic; drop this table after cutover is verified.

### Reliability Infrastructure (System)
* **outbox_events** — Transactional outbox table guaranteeing reliable async sync from PostgreSQL to MongoDB time series without slowing down punch-in.
  * **Updated SQL**: id (BIGINT), aggregate_type (SHIFT | ATTENDANCE | PAYROLL), aggregate_id (BIGINT), event_type (PUNCH_IN | PUNCH_OUT | FLAG_RESOLVED | RUN_LOCKED), payload (JSON), status (PENDING | PROCESSED | FAILED), retry_count (INT), created_at (DATETIME), processed_at (DATETIME).
  * **Frontend Connection**:
    * **Used in**: Internal background reliability (no dedicated UI table); powers async updates behind Duties → Shifts, Chauffeur Management → Attendance, and Live / Analytics.
  * **Design Note**: Punch-in touches only Redis (idempotency, lock, live geo) and PostgreSQL (shift_punches + outbox_events in one ACID transaction). An async worker (Celery/ARQ) consumes outbox_events and writes to MongoDB time series (location_history, duty_analytics).
  * 🔶 **[DJANGO NOTE]** Write the outbox row inside `transaction.atomic()` together with the business row, and trigger the Celery task with `transaction.on_commit()` so a rolled-back transaction never publishes an event.

### MongoDB 6.0+ Collections (Document Store)
* **attendance_audits** — Append-only unified audit trail replacing legacy attendance_adjustments and attendance_flag_resolutions, written asynchronously via outbox_events.
  * **Document Fields**: event_type, driver_id, business_date, target (scope, shift_id, attendance_master_id), action, admin (admin_id, name, role, email), reason, diff (old_values, new_values), metadata, created_at.
  * **Frontend Connection**: Duties → Shifts (Shift Review / Correction history) and Chauffeur Management → Attendance (Waiver audit log).
* **attendance_configs** — Hierarchical attendance policy documents resolved in priority order: driver > category > branch > global (cached 5 min in Redis config:att:{driver_id}).
  * **Document Fields**: scope (global | branch | category | driver), scope_id, rules (start_window_mins, evaluation_grace_mins, allowed_shortfall_mins, geofence_radius_m, weekly_off_days, offday_pay_rule, auto_mark_enabled, auto_close_stale_hours, enforce_mock_gps_block), updated_by, updated_at.
  * **Frontend Connection**: Chauffeur Management → Attendance (9-Rule Engine evaluation) and Driver Mobile App (Punch In / Out validation).
  * 🔶 **[DJANGO CHANGE]** **FINAL owner of attendance configuration.** Django reads it through a service class (PyMongo), not the ORM, so there is no Django model, migration or admin screen for it. Validate `rules` in code before writing.
* **salary_configs** — *(Mirrored from PostgreSQL `driver_salary_packages`)*
  * 🔶 **[DJANGO CHANGE — PostgreSQL Source of Truth]** Effective-dated driver salary packages and overtime rates are now stored in PostgreSQL **`driver_salary_packages`** (`DriverSalaryPackage`: `driver_id`, `effective_from`, `effective_to`, `basic`, `hra`, `convenience`, `other_allowance`, `overtime_rate`, enforced by DB `ExclusionConstraint` `excl_salary_pkg_no_overlap` and `CheckConstraint` `chk_salary_pkg_eff_range`). `Payroll → Inputs → Salary`, `Payroll → Inputs → Over Time`, and `Payroll → Process` read exclusively from PostgreSQL, and edits perform a best-effort one-way sync to Mongo `salary_configs`.
* **tax_regime_rules** — *(Mirrored from PostgreSQL `tax_regime_rules_pg` & `tax_regime_settings`)*
  * 🔶 **[DJANGO CHANGE — PostgreSQL Source of Truth]** Effective-dated branch/state statutory rules are stored in PostgreSQL **`tax_regime_rules_pg`** (`TaxRegimeRule`: `branch_id`, `branch_state`, `effective_from`, `effective_to`, `pf_rate`, `pf_empr_rate`, `pf_wage_ceiling`, `pf_base`, `esic_rate`, `esic_empr_rate`, `esic_wage_ceiling`, `esic_disabled_ceiling`, `esic_min_daily_wage_exempt`, `esic_base`, `pt_slabs` [non-overlapping per gender, `min_inr`, `max_inr`, `amount_inr`, `feb_amount_inr`, `gender`], `custom_cols`, `version`, enforced by DB `ExclusionConstraint` `excl_tax_rule_branch_no_overlap`) and **`tax_regime_settings`**. Only `Gross` or `Basic` are allowed for `pf_base`/`esic_base`; legacy percentage `pt_config` rules without `pt_slabs` and drivers missing `gender` when PT is gender-specific are flagged `tax_rule_missing=True`. PF is computed on `Basic` capped by `pf_wage_ceiling` and rounded (`ROUND_HALF_UP`); ESIC eligibility is checked at `Apr–Sep` / `Oct–Mar` cycle start (or joining month for mid-cycle joiners) excluding OT and locked on `employee_profiles` (`esic_is_eligible`, `esic_active_until`), and ESIC deduction is computed on actual wages incl. OT (`ROUND_CEILING` per share) with employee share `0` when `esic_wages / paid_days <= esic_min_daily_wage_exempt`. Extra worked off-day pay counts in ESIC wages, not in PF base. `Payroll → Inputs → Income Tax` reads/writes PostgreSQL with optimistic `version` locking and best-effort one-way sync to Mongo `tax_regime_rules`.
* **expense_ocr_results** — Variable-shape OCR extraction documents for driver toll, parking, and fuel receipt photos (stored in MinIO), linked by claim_id.
  * **Document Fields**: claim_id, driver_id, shift_id, raw_text, vendor_name, toll_plaza, slip_datetime, extracted_amount, confidence_score, bounding_boxes, processed_at.
  * **Frontend Connection**: Payroll → Inputs → Reimbursement (OCR verification & mismatch flagging).

### Redis (Speed, Live Geo & Ephemeral State)
* **driver:geo:live** — GEO Sorted Set storing active driver coordinates for fast proximity queries and initial Live Map snapshot without blocking KEYS scans.
  * **TTL**: Persistent (pruned when driver telemetry expires).
  * **Frontend Connection**: Live → List and Live → Map (initial fleet pin load).
* **driver:location:{id}** — Hash storing live device state (lat, lng, speed, accuracy_m, is_mocked, shift_id, branch_id, status, last_ping_utc) *(skipped heading and battery)*.
  * **TTL**: 90–120 seconds (auto-expires to mark driver Offline on the map).
  * **Frontend Connection**: Live → List and Live → Map.
* **location:updates:{branch_id}** — Branch-scoped Pub/Sub channel pushing sanitized real-time GPS updates to connected admins per branch RBAC.
  * **TTL**: Ephemeral (Pub/Sub).
  * **Frontend Connection**: Live → Map and Live → List (WebSocket real-time updates).
* **session:driver:{token}** — Hash storing active driver mobile session metadata.
  * **TTL**: 12 hours.
  * **Frontend Connection**: Driver Mobile App authentication.
  * 🔶 **[DJANGO CHANGE]** With JWT, server-side session hashes are no longer required. Keep only if you need an explicit "active devices" list; otherwise retire.
* **session:admin:{token}** — Hash storing active admin portal session and cached RBAC permissions.
  * **TTL**: 8 hours.
  * **Frontend Connection**: Admin Portal Login and protected routes.
  * 🔶 **[DJANGO CHANGE]** With JWT, retire this key. Cache the admin's resolved permissions and branch scope under a user-based key (for example `perm:user:{user_id}`) if needed, invalidated on role or scope change.
* **driver:token_version:{id}** — *(Retired)*
  * 🔶 **[DJANGO CHANGE]** Retired in favor of SimpleJWT `token_blacklist` + `User.is_active` DB check per request.
* **idem:{request_id}** — String preventing duplicate punch-in/out submissions on flaky mobile networks.
  * **TTL**: 24 hours.
  * **Frontend Connection**: Driver Mobile App Punch In / Punch Out.
* **lock:{job_name}** — String distributed mutex preventing multiple workers from running the same cron job (auto-mark, payroll batch) simultaneously.
  * **TTL**: 5 minutes.
  * **Frontend Connection**: Background cron jobs (Attendance evaluation, Payroll processing).
* **config:att:{driver_id}** — String (JSON) caching the resolved 4-level attendance policy (driver > category > branch > global) from MongoDB.
  * **TTL**: 5 minutes.
  * **Frontend Connection**: Driver Mobile App Punch In / Out and Attendance evaluation.
* **geo:addr:{lat3}:{lng3}** — Optional String caching on-demand reverse-geocoded address labels when an admin inspects a driver row.
  * **TTL**: 24 hours.
  * **Frontend Connection**: Live → List (Current Location address display).

### MongoDB Time Series (Time-Series Telemetry & Analytics)
* **driver_location_history** (Bucket: telemetry_raw) — Stores async 30-second GPS breadcrumb pings per active driver shift (tags: driver_id, branch_id, shift_id, is_mocked; fields: lat, lng, speed, accuracy_m).
  * **Retention & Downsampling**: 90 days raw pings → Flux task downsamples to 5-minute averages (730 days) → daily summaries (forever).
  * **Frontend Connection**: Future Route Replay and shift GPS audit.
* **duty_analytics** (Bucket: analytics) — Stores per-shift duration, overtime hours, and driving vs. idle metrics written asynchronously via outbox_events on shift completion.
  * **Retention**: 730 days.
  * **Frontend Connection**: Dashboard → Overview and Chauffeur Management → Attendance / Overtime analytics.
* **dashboard_metrics** (Bucket: analytics) — Stores 5-minute pre-aggregated branch KPI counts (present, absent, flagged, on-duty) so dashboard loads avoid heavy PostgreSQL COUNT queries.
  * **Retention**: 365 days.
  * **Frontend Connection**: Dashboard → Overview (KPI summary cards and charts).
* **api_metrics** (Bucket: observability) — Stores per-request API latency and DB query timings for backend performance monitoring.
  * **Retention**: 90 days.
  * **Frontend Connection**: Internal observability (no frontend UI table).
* **server_metrics** (Bucket: observability) — Stores 10-second host CPU, RAM, disk, and DB connection pool telemetry.
  * **Retention**: 90 days.
  * **Frontend Connection**: Internal observability (no frontend UI table).

### Upcoming Enterprise Features (Planned)
* **indicab_duties** (PostgreSQL) — Stores synced external duties from the Indicab API to cross-verify each driver's 1st duty start time and last duty end time against punch-in/out and overtime claims.
  * **Planned SQL**: id (BIGINT), external_duty_id (UK), driver_id (FK drivers.id), business_date, duty_start_at, duty_end_at, client_name, duty_status, synced_at.
  * **Frontend Connection**: Duties → Shifts and Chauffeur Management → Attendance (flags INDICAB_TIME_MISMATCH in attendance_master.flag_mask when punch/OT timings diverge from actual Indicab duty bounds).
* **indicab_duty_raw** (MongoDB — Optional) — Archives full raw Indicab API JSON payloads (tariff, trip metadata) for dispute audits without cluttering PostgreSQL.
  * **Frontend Connection**: Internal audit / dispute resolution (no dedicated UI table).
* **lock:indicab_sync** (Redis) — Distributed mutex + indicab:last_sync_at timestamp ensuring scheduled Indicab API polling never duplicates across workers.
  * **TTL**: 5 minutes.
  * **Frontend Connection**: Background sync job (no frontend UI).

---

## 🔶 Django Design Conventions (apply to every model)
* **Keys**: `BigAutoField` primary keys; make FK column types match the referenced key (the SQL dump mixes INT and BIGINT).
* **Deletes**: `on_delete=PROTECT` for anything financial or historical (payroll, shifts, attendance, loans). Never `CASCADE` from `drivers` or `branches`.
* **Money**: `DecimalField` only. **Flexible data**: `JSONField` (`JSONB` in PostgreSQL 16). **Booleans**: `BooleanField`.
* **Constraints**: declare uniqueness and checks in `Meta.constraints` (`UniqueConstraint`, `CheckConstraint`) so the database enforces them, not only forms.
* **Indexes**: keep the existing composite indexes (for example drivers `(branch_id, is_active)`) in `Meta.indexes`.
* **Pay month**: `pay_month` as INT YYYYMM may stay (optional change to a month-start `DateField` for built-in validation).
* **Mongo and Redis**: accessed through service classes, outside the ORM; no Django migrations for them. Changes to Mongo document shapes are versioned by the service layer.
* **Never edit old migration files** once applied anywhere; always add new ones.

## 🔶 Reconcile with Existing Django Migrations (check before building)
The Django project already contains migrations whose names suggest changes that differ from this document. Review each and update this file or the migration:
| Existing migration (by file name) | Conflict to resolve |
|---|---|
| `accounts/0002_permission_adminuser_allowed_branches_and_more` | Already adds a `Permission` model and `allowed_branches`. Reuse or replace with Groups + scope tables; do not keep two permission systems. |
| `accounts/0003_adminuser_user` | Links `AdminUser` to a user. Align with the single-user-model design (and confirm the AUTH_USER_MODEL setting). |
| `attendance/0002_attendanceconfig_...` | Attendance config is now Mongo-only. Add a new migration deleting the model. |
| `attendance/0003_attendancemaster_covered_by_leave` | New field not in this document. Confirm and add. |
| `categories/0003_ridecategory_branches_ridecategory_is_global` | M2M `branches` + `is_global` versus single `branch_id` here. Pick one. |
| `drivers/0002_driver_custom_reporting_from_and_more` | New custom reporting fields not in this document. Confirm and add to `drivers`. |

## 🔶 Data Migration Plan (Empty PostgreSQL DB Cutover)
**Decision:** Legacy MySQL data migration is **skipped**. Start with an empty **PostgreSQL 16** database, fresh initial migrations (`AUTH_USER_MODEL = "accounts.User"` set before first `migrate`), and 1 seeded `super_admin` login for `admin-web`.
* Delete old migration files (keep `__init__.py`), drop/recreate the empty PostgreSQL DB, generate fresh initial migrations, run `migrate`, and call `create_permissions()` inside `RunPython` before seeding the 5 Groups and permissions.

## 🔶 Database Privileges (PostgreSQL 16)
| DB user | Purpose | Privileges |
|---|---|---|
| `svc_migrate` | Runs Django migrations and trigger DDL only | Full DDL/DML on schema `public` |
| `svc_app` | Single runtime DB user for the Django monolith | `SELECT, INSERT, UPDATE, DELETE` on app tables + `USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public` (no `DROP`, `ALTER`, `TRUNCATE`, `TRIGGER`) |

## 🔶 Next Stage
* Resolve the six "Reconcile with existing Django migrations" items and rewrite `backend_django` models/migrations to match this final schema.

# accounts

Last verified against code: `b248a67`, 2026-12-16

## Owns
- Models: `Branch`, `Permission`, `Role`, `AdminUser` (`AdminRole`, `ScopeType`)
- `admin-web` pages/components: `Login.tsx`, `AuthContext.tsx`, `ChangePasswordModal.tsx`, `AdminsRegistry.tsx`, `AddAdminModal.tsx`, `AdminProfileModal.tsx`, `TransferOwnershipModal.tsx` (plus `Branch` dropdowns in `DriversRegistry.tsx`, `CategoriesManager.tsx`, `AttendancePage.tsx`, `Dashboard.tsx`)

## Endpoints
- `POST /v1/admin/auth/login`: Admin login (returns JWT + user)
- `POST /v1/admin/auth/change-password`: Change own password
- `GET /v1/admin/auth/me`: Current authenticated admin profile & permissions
- `GET/POST /v1/admin/branches` & `GET/PUT/DELETE /v1/admin/branches/<branch_id>`: Branch CRUD
- `GET/POST /v1/admin/roles` & `GET /v1/admin/permissions`: RBAC roles and permissions
- `GET/POST /v1/admin/admins` & `GET/PATCH /v1/admin/admins/<admin_id>`: Admin user CRUD
- `GET /v1/admin/admins/export`: Export admins list
- `POST /v1/admin/admins/transfer-ownership`: Transfer super-admin ownership
- `POST /v1/admin/admins/<admin_id>/(activate|deactivate|reset-password)`: Status & password reset

## Business rules
- **Roles & RBAC:** Five Django `Group` roles (`super_admin`, `branch_admin`, `operator`, `payroll_manager`, `viewer`) in `rbac.py:6`. `super_admin` bypasses scope (`get_allowed_branches` and `get_allowed_categories` return `None`).
- **Strict Branch Scope, Permissive Category Scope:** Non-super admins with empty `AdminBranchScope` get `[]` (zero rows, `rbac.py:82-90`). Non-super admins with empty `AdminCategoryScope` get `None` (all categories within their allowed branches, `rbac.py:92-100`).
- **Admin Validation (`views.py:312-343`):** Email must end with `@autorider.in`, `@autoriders.in`, or `@rentcarindia.com`; password min 8 chars; `branch_admin` requires `branch_id` or `allowed_branch_ids`.
- **UI Permission Pairs (`AdminProfileModal.tsx:208-212`):** Ticking an `Edit` permission auto-ticks its matching `View` permission; unticking `View` unticks `Edit`.
- **Transfer Ownership:** Step 1 blocks same email as current `super_admin` (`TransferOwnershipModal.tsx`); execution posts to `/v1/admin/admins/transfer-ownership` (`TransferOwnershipModal.tsx:59`).
- **Branches (`views.py:200-277`):** Names are saved UPPERCASE; duplicate names return `400`. Deactivating a branch marks active child `RideCategory` and `Driver` rows with `deactivated_by_branch=True`, sets `is_active=False` (plus `accounts_user.is_active=False`), revokes tokens, and logs `branch_deactivated`. Reactivating restores only `deactivated_by_branch=True` rows (and `accounts_user.is_active=True`), leaves manually deactivated rows untouched, does not restore mobile sessions, logs `branch_activated`, and returns `restored_categories` / `restored_drivers`.
- **UI Confirm & Toast (`CategoriesManager.tsx:444-469`):** Deactivate confirm: `"Are you sure you want to deactivate branch ...?"`; Activate confirm: `"Activating branch ... will also restore the categories and drivers that were deactivated with it."`; Toast shows `"Restored X categories and Y drivers."` when > 0.
- Login rate-limiting (`ratelimit.py`) and token blacklisting (`authentication.py`).

## Rules / Invariants
- Never return all rows when `AdminBranchScope` is empty for a non-super admin.
- Never overwrite `deactivated_by_branch=False` rows during branch reactivation.
- Never allow `super_admin` or self deactivation (`views.py`).

## UI Behavior (`AdminsRegistry` `/admins` & `CategoriesManager` `/categories/branches`)
- **Admins (`/admins`):** Header has `Export` (`admins_YYYY-MM-DD.csv`), `Refresh`, `Transfer Ownership` (`super_admin` only), `+ Add Admin`. Filters: Search (Enter), Status (`Active`/`Inactive`/`All`), Branch (locked if single-branch). Table shows `You` badge, `All Branches (HQ)` or branch count, color-coded role pills, and actions (`Transfer Ownership`, `Edit`, `Deactivate`/`Activate` disabled on `You` / `super_admin`).
  - `AddAdminModal` / `AdminProfileModal`: Role hierarchy creation rules, branch mandatory for `branch_admin`/`branch_operator`, permission pairs (`Edit` auto-ticks `View`, untick `View` unticks `Edit`), and `recent_logs` audit trail.
  - `TransferOwnershipModal`: Step 1 form (different corporate email required, optional name/password) → Step 2 confirm → `POST /v1/admin/admins/transfer-ownership` + `refreshUser()`.
- **Branch Category (`/categories/branches`):** Nationwide roles only (scoped roles redirect to `/categories/rides`). Client-side CSV export (`branches_YYYY-MM-DD.csv`), search/status filters, `Add Branch` (uppercased), and `Deactivate`/`Activate` with cascade confirm & restored counts toast.

## Depends on / affects
- Depends on: `categories` (`RideCategory` M2M on `AdminUser`), `audit` (`AuditLog`), `drivers` (`Driver` in `authentication.py` for `DriverJWTAuthentication`).
- Affects: All apps (provides `AdminJWTAuthentication`, `RBACPermission`, `Branch`, `AdminUser`).
- Signals (`core/signals.py`): `AdminUser` `post_save` invalidates admin auth cache.
- Celery tasks: None.

## Status
- Done: Auth, branches, roles/permissions, admin CRUD, export, ownership transfer, and scoped status/password-reset actions (with audit logging) implemented.
- Known gaps (`AUDIT.md`):
  - `POST /v1/admin/auth/login`: `Login.tsx` reads top-level `res.data.{name, role, ...}`; Django nests them under `res.data.user`.
  - `GET/POST /v1/admin/roles` and `GET /v1/admin/permissions` are not called by `admin-web` yet.
  - `REDIS_URL` unset in `.env` disables distributed login rate-limiting across workers.

## Do not
- Do not bypass `RBACPermission` or branch/category scoping on admin endpoints.
- Do not modify already-applied migrations; create new ones.

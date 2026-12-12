# accounts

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
- Fully dynamic, checkbox-based RBAC: super admin can grant/hide any module or action for any role.
- Data scoped by branch and category (`ScopeType`: `GLOBAL`, `BRANCH`, `CATEGORY`, `BRANCH_AND_CATEGORY`).
- Operator types: Accounts/Billing (payroll) and HR/Normal (shifts, duties, daily attendance, leaves).
- Login rate-limiting (`ratelimit.py`) and JWT `token_version` invalidation (`authentication.py`).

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

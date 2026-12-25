# Role & Permission Matrix (Single Source of Truth)

Last verified against code: `b248a67`, 2026-12-16

| Permission | SA | BA | OP | PM | VW |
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
| manage_admins | ✔ | ✔ | — | — | — |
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
| manage_holidays | ✔ | ✔ | — | — | — |

## Roles & Scoping Rules
- **5 code-managed Django `Group` roles** (`accounts/rbac.py:6`): `super_admin` (`SA`), `branch_admin` (`BA`), `operator` (`OP`), `payroll_manager` (`PM`), `viewer` (`VW`).
- **`super_admin`:** Bypasses branch and category scopes (`get_allowed_branches` and `get_allowed_categories` return `None`).
- **Strict Branch Scope (`accounts/rbac.py:82-90`):** Non-super admins with an empty `AdminBranchScope` get `[]` (zero rows, never all).
- **Permissive Category Scope (`accounts/rbac.py:92-100`):** Non-super admins with an empty `AdminCategoryScope` get `None` (all categories within their allowed branches).
- **Cross-branch API isolation:** `branch_admin` receives `404` on `GET`/`PATCH /v1/admin/drivers/<id>` outside their branch scope (`drivers/admin_views.py:224,250`) and `403` on `POST /v1/admin/drivers` for another branch (`drivers/admin_views.py:194`).

## Master Header, Sub-Tabs & UI Auth Rules
- **App Switcher (`Your Apps`):** Grid icon lists `Dashboard`, `Duties`, `Live`, `Chauffeur Management`, `Payroll`, `Master`; **Master** pill is highlighted on `/drivers`, `/admins`, `/categories/rides`, `/categories/branches`.
- **Sub-Tab Visibility:**
  - `Driver` (`/drivers`): `super_admin`, or `view_drivers` / `edit_drivers`.
  - `Admins` (`/admins`): `super_admin`, or `manage_admins`.
  - `Ride Category` (`/categories/rides`): `super_admin`, or `view_categories` / `edit_categories`.
  - `Branch Category` (`/categories/branches`): Nationwide roles only; **hidden** for branch-scoped roles (`CategoriesManager.tsx:111-112`), and direct navigation redirects to `/categories/rides` (`CategoriesManager.tsx:106`).
- **Single-Branch Lock:** When a non-super admin has 1 allowed branch, the branch filter on `/drivers` and `/admins` is locked (`DriversRegistry.tsx:69-75`).
- **First-Login Guard:** When `user.must_change_password` is `true`, a blocking Change Password modal prevents portal access until the password is updated. *(Exact modal component path UNVERIFIED.)*
- **Permission Pairs (`AdminProfileModal.tsx:208-212`):** Ticking an `Edit` permission auto-ticks its matching `View`; unticking `View` unticks `Edit`. Creator can only grant permissions they possess.
- **Export Rule:** Backend CSV exports (`/v1/admin/drivers/export`, `/v1/admin/admins/export`) require `export_data` + resource view access; client-side CSV exports on Categories/Branches require `export_data` + category view access.

## Rules / Invariants
- Never rely on UI hiding alone: every Master endpoint must enforce `RBACPermission` + `get_allowed_branches` / `get_allowed_categories` on the backend.
- Empty branch scope (`[]`) for non-super roles must always return zero rows (`403`/`404` on detail/write).
- Never allow `super_admin` or self deactivation (`accounts/views.py`).

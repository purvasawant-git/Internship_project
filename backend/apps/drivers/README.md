# drivers

Last verified against code: `b248a67`, 2026-12-16

## Owns
- Models: `Driver`
- `admin-web` pages/components: `DriversRegistry.tsx`, `AddDriverModal.tsx`, `DriverProfileModal.tsx`

## Endpoints
- `POST /v1/auth/login`, `POST /v1/auth/logout`: Driver app login/logout
- `GET /v1/auth/me` (alias `/v1/me`): Driver profile
- `POST /v1/auth/(verify|change|first-login|reset)-password`: Driver password flows
- `POST /v1/auth/profile-setup`, `PATCH /v1/auth/default-category`: Driver onboarding & default category
- `GET/POST /v1/admin/drivers` & `GET/PATCH /v1/admin/drivers/<driver_id>`: Admin driver CRUD
- `GET /v1/admin/drivers/export`: Export drivers list
- `POST /v1/admin/drivers/<driver_id>/(activate|deactivate|reset-password)`: Status & password reset

## Business rules
- Driver inherits shift timings (`reporting_from`, `reporting_to`, `working_hours_display`) from `ride_category` unless overridden via `custom_reporting_from` / `custom_reporting_to`.
- **Branch/Category match:** `_validate_category_branch` (`admin_views.py:29-40`) rejects `POST /v1/admin/drivers` and `PATCH`/`PUT /v1/admin/drivers/<id>` with `400 {"detail": "...", "ride_category_id": [...]}` if `ride_category.branch_id != branch_id` (checking the existing value for any omitted field on update).
- **Name & Mobile sync:** Driver name is uppercased in UI (`AddDriverModal` / `DriverProfileModal`); updating `mobile` in `PATCH /v1/admin/drivers/<id>` updates both `drivers.mobile` and `accounts_user.username` in one `transaction.atomic()` (`admin_views.py:254-269`).
- **Status & Password reset:** `POST .../deactivate` and `.../activate` set both `drivers.is_active` and `accounts_user.is_active` and clear `deactivated_by_branch=False` (`admin_views.py:291-306`). `POST .../reset-password` sets `driver@autoriders` (or `request.data["password"]`), sets `must_change_password=True`, and blacklists tokens (`admin_views.py:340-345`).
- **CSV Export:** `GET /v1/admin/drivers/export` (`export_views.py:18-40`) applies `search`, `branch_id`, `is_active`, and RBAC scope filters; strips PAN/Bank/IFSC/PF unless caller has `view_sensitive_profile`.
- Sensitive HR/bank fields (`pan_number_enc`, `bank_account_no_enc`, `pf_number_enc`) are encrypted via `core/crypto.py`.

## Rules / Invariants
- Never allow `driver.ride_category.branch_id != driver.branch_id`.
- Always update `drivers.is_active` and `accounts_user.is_active` together in one transaction.
- Always route `/v1/admin/drivers` through `admin_views.py` (`urls.py:20`), not the unused `views.py`.

## UI Behavior (`DriversRegistry`, `/drivers`)
- **Header & Filters:** `Export` (`drivers_YYYY-MM-DD.csv` with active filters), `Refresh` (spinning icon while loading), `+ Add Driver`. Search submits on Enter; `×` clears and resets `page=1`. Status filter (`Active Drivers` default, `Inactive Drivers`, `All Drivers`) and Branch filter (locked to 1 branch if single-branch scoped) reset `page=1`.
- **Table & Modals:** Columns: `DRIVER`, `MOBILE`, `BRANCH`, `CATEGORY`, `TIMINGS & WORKING HOURS` (`lock Category` badge), `STATUS`, `ACTIONS` (`Edit`, `Reset Password`, `Deactivate`/`Activate`). Pagination via `TablePagination` (`25` default; options `15, 25, 50, 100`).
  - `AddDriverModal`: Loads branch-scoped categories (`GET /v1/categories?branch_id=...`), auto-syncs read-only duty hours, validates `/^[6-9]\d{9}$/`, posts to `POST /v1/admin/drivers` (shows `driver@autoriders` toast + collision suggestions on error).
  - `DriverProfileModal`: View mode shows identity, mobile, branch, category, locked timings, DL number, DL expiry, DOB, and `Recent Shifts`; Edit mode updates via `PATCH /v1/admin/drivers/<id>`; in-modal Reset Password has one-click Copy.

## Depends on / affects
- Depends on: `accounts` (`Branch`, auth/RBAC, password helpers), `categories` (`RideCategory`), `core` (`crypto`), `shifts` (`ShiftPunch` in admin views).
- Affects: `shifts`, `attendance`, `leaves`, `live`, `payroll`.
- Signals (`core/signals.py`): `Driver` `post_save` invalidates driver auth cache; `RideCategory` `post_save` syncs denormalized `ride_category`/`default_category` on `Driver`.
- Celery tasks: None.

## Status
- Done: Driver-app auth/profile endpoints (100% parity with `driver-app`) and admin driver CRUD implemented.
- Known gaps (`AUDIT.md`):
  - `POST /v1/admin/drivers/<id>/reset-password`: `DriversRegistry.tsx` and `DriverProfileModal.tsx` expect `{ temp_password }`; Django returns `{"detail": "..."}`.
  - `driver-app/lib/services/api_service.dart` `defaultBaseUrl` points to a temporary `trycloudflare.com` URL.

## Do not
- Do not change the `driver-app` API contract (`/v1/auth/*`, `/v1/me`) unless explicitly told.
- Do not store plaintext PAN or bank account numbers; use `core/crypto.py`.
- Do not modify already-applied migrations; create new ones.

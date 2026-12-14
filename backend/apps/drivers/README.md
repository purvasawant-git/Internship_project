# drivers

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
- Driver inherits shift timings (`reporting_from`, `reporting_to`, `working_hours_display`) from `category` unless overridden via `custom_reporting_from` / `custom_reporting_to`.
- Sensitive HR/bank fields (`pan_number`, `bank_account_no`) are encrypted via `core/crypto.py`.
- `must_change_password` defaults to `True`; `token_version` invalidates old JWTs on reset/logout.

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

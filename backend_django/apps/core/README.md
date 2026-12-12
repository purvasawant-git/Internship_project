# core

## Owns
- Models: None (no `models.py` or `migrations/`)
- Shared modules: `crypto.py`, `exceptions.py`, `exports.py`, `renderers.py`, `scoping.py`, `signals.py`, `views.py`
- `admin-web` pages: None directly (infrastructure used across all apps)

## Endpoints (wired in `config/urls.py`)
- `GET /`: Root status (`root_status`)
- `GET /health`: Health check (`health_check`)
- `GET /v1/heartbeat`, `GET /v1/auth/heartbeat`: Heartbeat checks (`heartbeat`)
- `GET /v1/config/app`: Driver app config (`heartbeat_seconds`, `sync_seconds`)

## Business rules
- `scoping.py`: Enforces branch & category scoping (`apply_branch_and_category_scope`) and ISO date/month parsing.
- `crypto.py`: Field-level encryption/decryption for sensitive driver data.
- `exceptions.py` / `renderers.py`: Standardized API error and response formatting.

## Depends on / affects
- Depends on: `accounts`, `attendance`, `categories`, `drivers` (imported by `signals.py` and `scoping.py`).
- Affects: All apps via shared helpers, exception handling, and `core/signals.py`.
- Signals (`core/signals.py`): Registered in `CoreConfig.ready()`; handles `post_save`/`post_delete` on `Driver`, `AdminUser`, `AttendanceConfig`, `RideCategory`, `DriverLeave`, `HolidayList`.
- Celery tasks: None.

## Status
- Done: All health/config endpoints, signals, scoping, and crypto helpers implemented; `/v1/config/app` matches `driver-app`.
- Known gaps (`AUDIT.md`):
  - `REDIS_URL` is blank in `backend_django/.env` (falls back to `LocMemCache` instead of Redis).
  - `ALLOWED_HOSTS=*` and `DEBUG=True` in `backend_django/.env` need hardening before production.

## Do not
- Do not change `/v1/config/app` response keys (`heartbeat_seconds`, `sync_seconds`) used by `driver-app`.
- Do not remove `import apps.core.signals` from `CoreConfig.ready()`.

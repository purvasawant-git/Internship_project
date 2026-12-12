# categories

## Owns
- Models: `RideCategory`
- `admin-web` pages/components: `CategoriesManager.tsx`, plus `/v1/categories` dropdowns in `AddAdminModal.tsx`, `AdminProfileModal.tsx`, `AddDriverModal.tsx`, `DriverProfileModal.tsx`, `AddManualShiftModal.tsx`

## Endpoints
- `GET /v1/categories`: Public/driver-app list of active categories (filterable by `branch_id`)
- `GET/POST /v1/admin/categories`: List or create ride categories
- `GET/PUT/DELETE /v1/admin/categories/<category_id>`: Retrieve, update, or delete ride category
- `GET /v1/admin/categories/export`: Export categories

## Business rules
- Two category types per branch: `Corporate` (direct client contracts) and `STR` (partner companies, e.g., `"STR - Novotel"`).
- Each category defines shift timings (`reporting_from`, `reporting_to`), `working_hours_display`, `duty_hours`, and `allowances`.
- Categories can be branch-scoped (`branch`, `branches` M2M) or `is_global=True`.
- `parse_working_hours_to_decimal` converts display strings (e.g., `"9h 30m"`) to `Decimal` duty hours.

## Depends on / affects
- Depends on: `accounts` (`Branch`, auth/RBAC), `drivers` (`Driver` checked in views).
- Affects: `drivers` (`Driver.category`), `shifts`, `attendance` (`rulebook.py`), `accounts` (`AdminUser.allowed_categories`).
- Signals (`core/signals.py`): `RideCategory` `post_save` updates denormalized `ride_category` and `default_category` on linked `Driver` rows and invalidates driver caches.
- Celery tasks: None.

## Status
- Done: Public and admin category endpoints implemented; `driver-app` `/v1/categories` matches.
- Known gaps (`AUDIT.md`):
  - `GET /v1/admin/categories/export` is implemented in Django but not called by `admin-web` yet.

## Do not
- Do not change `GET /v1/categories` response shape (`name`, etc.) used by `driver-app`.
- Do not modify already-applied migrations; create new ones.

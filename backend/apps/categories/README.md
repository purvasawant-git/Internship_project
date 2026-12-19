# categories

Last verified against code: `b248a67`, 2026-12-16

## Owns
- Models: `RideCategory`
- `admin-web` pages/components: `CategoriesManager.tsx`, plus `/v1/categories` dropdowns in `AddAdminModal.tsx`, `AdminProfileModal.tsx`, `AddDriverModal.tsx`, `DriverProfileModal.tsx`, `AddManualShiftModal.tsx`

## Endpoints
- `GET /v1/categories`: Public/driver-app list of active categories (filterable by `branch_id`)
- `GET/POST /v1/admin/categories`: List or create ride categories
- `GET/PUT/DELETE /v1/admin/categories/<category_id>`: Retrieve, update, or delete ride category
- `GET /v1/admin/categories/export`: Export categories

## Business rules
- Two category types per branch: `Corporate` (direct client contracts, no reporting time — shown as `"—"` in UI) and `STR` (auto-prefixed `"STR- <CLIENT>"` in `views.py:100-101`).
- **`reporting_to` calculation:** `reporting_to = reporting_from + working_hours` (with overnight wrap, e.g. `22:00 + 9.5h = 07:30`), computed in `CategoriesManager.tsx:395` (`editCalculatedReportingTo`) and in backend `POST` (`views.py:113-114`) and `PUT` (`views.py:148-149`, when `reporting_to` is omitted).
- **Allowances & CSV Export:** Blank-name allowance rows are dropped on save (`CategoriesManager.tsx:398`). CSV export (`CategoriesManager.tsx:492`) handles `allowances` as either an array or a key-value object.
- **Deactivation Cascade:** Deactivating a category (`views.py:150-160`) clears `deactivated_by_branch=False`, deactivates assigned `Driver` + `User` rows, and blacklists tokens.
- `parse_working_hours_to_decimal` converts display strings (e.g., `"9h 30m"`) to `Decimal` duty hours.

## Rules / Invariants
- `branch_id` is required on category creation (`views.py:90-91`).
- Manual category activate/deactivate must clear `deactivated_by_branch=False`.

## UI Behavior (`CategoriesManager`, `/categories/rides`)
- **Header & Filters:** Client-side `Export` (`ride_categories_YYYY-MM-DD.csv` from `filteredRides`), `Refresh`, `+ Add Category`. Client-side search (`name`, `branch_name`, `type`) and status filter (`All Statuses`, `Active Only`, `Inactive Only`) reset `page=1`.
- **2-Step Add Modal & Edit Modal:**
  - Card 1 chooses `Corporate` (Fixed Shift, no reporting times, default `Corporate`) or `STR` (`STR- <client>`, `Reporting From` default `09:00`, `Working Hours` default `9.5`).
  - Card 2 picks `branch`, auto-calculates `reporting_to = (startMin + dutyMin) % 1440` (handles overnight wraps & 24h cycles), and builds dynamic allowance rows (`name`, `fromTime`, `toTime`, `amount` in ₹).
  - Deactivating prompts `window.confirm(...)` warning that assigned drivers will be deactivated and mobile sessions revoked.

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

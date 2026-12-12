# shifts

## Owns
- Models: `ShiftPunch` (`ShiftStatus`), `AttendanceAdjustment`
- `admin-web` pages/components: `Dashboard.tsx`, `useShifts.ts`, `ShiftReviewModal.tsx`, `ShiftCorrectionModal.tsx`, `AddManualShiftModal.tsx`, `FiltersBar.tsx`

## Endpoints
- `GET /v1/attendance/today`: Driver app today's shifts, open-shift & cancel status
- `POST /v1/attendance/punch-in`: Driver app punch in (GPS + category)
- `POST /v1/attendance/punch-out`: Driver app punch out (GPS)
- `POST /v1/attendance/cancel-punch`: Driver app cancel recent punch
- `GET /v1/attendance/history`: Driver app shift history (`limit`, `from_date`, `to_date`)
- `GET /v1/admin/dashboard/summary`: Admin dashboard shift summary
- `GET /v1/admin/dashboard/on-duty`: Currently on-duty drivers
- `POST /v1/admin/shifts/auto-close-stale`: Auto-close stale open shifts
- `GET/POST /v1/admin/shifts`: List/filter shifts or add manual shift
- `GET/PATCH /v1/admin/shifts/<shift_id>`: Get shift detail or apply correction (`AttendanceAdjustment`)
- `GET /v1/admin/reports/attendance.csv`: Export shifts report as CSV

## Business rules
- `ShiftPunch` statuses: `OPEN`, `CLOSED`, `ADJUSTED`, `AUTO_CLOSED`, `CANCELLED`.
- DB constraints: unique `(driver, business_date, shift_no)`, `shift_no` in `[1, 2]`, `CLOSED`/`AUTO_CLOSED` require `punch_out_at`.
- Admin corrections create `AttendanceAdjustment` audit records (`old_values`, `new_values`, `reason`) and re-evaluate attendance.
- Driver app API contract is live; UNKNOWN — ask before changing driver-app fields.

## Depends on / affects
- Depends on: `accounts` (`AdminUser`, auth/RBAC), `drivers` (`Driver`), `categories` (`RideCategory`, `parse_working_hours_to_decimal`), `attendance` (`evaluate_driver_day_attendance`, `resolve_driver_config`), `audit` (`AuditLog`), `core` (`apply_branch_and_category_scope`).
- Affects: `attendance` (`AttendanceMaster` evaluation) and `live` (reads `ShiftPunch`).
- Signals / Celery tasks: `shifts.auto_close_stale_shifts` (`apps/shifts/tasks.py`, scheduled every 15 mins via `CELERY_BEAT_SCHEDULE`).

## Status
- Done: Driver mobile endpoints (100% parity with `driver-app`), admin shift CRUD, CSV export.
- Known gaps (`AUDIT.md`):
  - `GET /v1/admin/shifts`: `useShifts.ts` sends `page_size`, `date_from`, `date_to`, `search` and expects `total_pages`, `page_size`, `counts`; Django reads `limit`, ignores date/search filters, omits `counts`/`total_pages`.
  - `.xlsx` export (`/v1/admin/reports/attendance.xlsx`) does not exist in Django (only `.csv`).
  - `/dashboard/summary`, `/dashboard/on-duty`, `/shifts/auto-close-stale` are not called by `admin-web`.

## Do not
- Do not change the `driver-app` API contract (`/v1/attendance/*`) unless explicitly told.
- Do not modify already-applied migrations; create new ones.

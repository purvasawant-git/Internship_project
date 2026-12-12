# attendance

## Owns
- Models: `AttendanceMaster`, `HolidayList`, `DriverLeave`, `AttendanceConfig`, `AttendanceFlagResolution`
- `admin-web` pages: `AttendancePage.tsx`, `WhoIsInPage.tsx` (demo/local state), `HolidayListPage.tsx` (demo/local state)

## Endpoints
- `GET /v1/admin/attendance` (alias `/attendance`): Monthly/daily attendance overview
- `GET /v1/admin/attendance/inspect`: Inspect driver day constraints and punches
- `PUT /v1/admin/attendance/day` (alias `/attendance/day`): Update single driver day status/note
- `PUT /v1/admin/attendance/days` (alias `/attendance/days`): Bulk update attendance days
- `GET /v1/admin/attendance/export` (alias `/attendance/export`): Export attendance report (CSV)
- `GET /v1/admin/attendance/who-is-in`: Currently on-duty / in drivers
- `POST /v1/admin/attendance/auto-mark` (alias `/attendance/auto-mark`): Trigger auto-marking for date
- `GET/POST /v1/admin/attendance-config`: Get or update `AttendanceConfig` rules
- `GET/POST /v1/admin/attendance-config/holidays`: List or create holidays
- `GET/POST /v1/admin/attendance-config/leaves`: List or create driver leaves

## Business rules
Statuses: present, absent, holiday, weekly_off, review. No half day. No leave status.
"review" = needs an operator decision; operators resolve it via waivers (usually to present).
Shift start (S) and duty hours (D) come from resolved config: global → branch → category → driver override. One shift per category.
Duty & overtime:
- duty_minutes counts worked time from S onwards; punch-in before S is clamped to S.
- overtime_minutes = minutes worked before S + max(0, duty_minutes − D×60).
- Auto-closed shifts count duty only up to S + D, never overtime.
Status logic:
- present: on time (≤ S + start_window_mins + standing_grace_mins), duty complete (shortfall ≤ allowed_shortfall_mins), no hard failures.
- absent: no punch-in on a working day. Approved `DriverLeave` with no work → `status="absent"`, `covered_by_leave=True` (deducted from leave balance).
- holiday: date in a HolidayList applying to the driver's category (or global).
- weekly_off: Sunday (weekly_off_days), no work.
Review (hard failures): LATE_PUNCH_IN, EARLY_PUNCH_OUT / SHORTFALL_HOURS, OVERTIME_EXCESS (> overtime_review_threshold_mins), OFFDAY_WORKED (extra pay in payroll), AUTO_CLOSED_SHIFT (auto-closed at S + D + auto_close_after_shift_end_mins, punch_out set to S + D), MOCK_GPS (if mock_gps_always_review), GPS_LOW_ACCURACY (> gps_accuracy_limit_m, when duty incomplete).
Warnings (no review): CATEGORY_MISMATCH, GPS_LOW_ACCURACY when duty complete.
Escalation: requires_escalation when delay/shortfall exceed supervisor limits. locked_by_override days are never re-evaluated unless forced.
Config defaults (AttendanceConfig): start_window_mins 10, standing_grace_mins 0, allowed_shortfall_mins 15, overtime_review_threshold_mins 120, gps_accuracy_limit_m 50, auto_close_after_shift_end_mins 300, mock_gps_always_review True, weekly_off_days [Sunday]. Never hardcode thresholds.

## Depends on / affects
- Depends on: `accounts` (`AdminUser`, `Branch`, RBAC), `drivers` (`Driver`), `categories` (`parse_working_hours_to_decimal`), `shifts` (`ShiftPunch`, `ShiftStatus`), `audit` (`AuditLog`), `core` (`apply_branch_and_category_scope`).
- Signals (`core/signals.py`): `DriverLeave` / `HolidayList` `post_save` re-evaluates `AttendanceMaster`; `AttendanceConfig` save/delete invalidates config cache.
- Celery tasks (`attendance/tasks.py`): `attendance.run_auto_marking_for_date`, `attendance.reevaluate_on_config_change`.

## Status
- Done: Models, rulebook evaluation, Celery tasks, and all endpoints implemented (including `/day` `waivers` and `/days` `items` + `updates` alias).
- Known gaps (`AUDIT.md`):
  - `allowance_mode` from waivers is stored in `AttendanceFlagResolution` but not yet applied by `compute_day_allowances` (payroll phase).
  - `WhoIsInPage.tsx` and `HolidayListPage.tsx` use local state, ignoring `/who-is-in` and `/attendance-config/holidays`.
  - `/auto-mark` and `/attendance-config*` are not called by `admin-web` yet.

## Do not
- Do not hardcode rule thresholds; use `AttendanceConfig`.
- Do not count auto-closed shift time as overtime before operator confirmation.
- Do not modify already-applied migrations; create new ones.

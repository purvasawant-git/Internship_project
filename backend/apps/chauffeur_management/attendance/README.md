# attendance

## Owns
- Models: `AttendanceMaster`, `HolidayList`, `DriverLeave`, `AttendanceConfig`, `AttendanceFlagResolution`
- `admin-web` pages (menu order: **Who Is In** → **Attendance** → **Overtime**): `WhoIsInPage.tsx` (connected), `AttendancePage.tsx` (connected), `OvertimePage.tsx` (connected)

## Endpoints
- `GET /v1/admin/attendance` (alias `/attendance`): Monthly/daily attendance overview
- `GET /v1/admin/attendance/inspect`: Inspect driver day constraints and punches
- `PUT /v1/admin/attendance/day` (alias `/attendance/day`): Update single driver day status/note
- `PUT /v1/admin/attendance/days` (alias `/attendance/days`): Bulk update attendance days
- `GET /v1/admin/attendance/export` (alias `/attendance/export`): Export attendance report (CSV)
- `GET /v1/admin/attendance/who-is-in?date=YYYY-MM-DD`: Day-wise presence (`In`, `Out`, `Holiday`, `On Leave`, `Absent`)
- `GET /v1/admin/attendance/overtime`: Overtime records for drivers exceeding duty hours
- `POST /v1/admin/attendance/auto-mark` (alias `/attendance/auto-mark`): Trigger auto-marking for date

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

## Flow Chart (Actions & Data Flow)
```mermaid
flowchart TD
    A["Mobile ShiftPunch (In / Out / GPS)"] --> B["AdminAttendanceOverviewView / WhoIsInView"]
    H["HolidayList (Admin Tools)"] --> B
    L["DriverLeave (Leave Calendar)"] --> B
    B --> C{"Day Evaluation"}
    C -->|"HolidayList or Sunday"| D["status: holiday (Blue)"]
    C -->|"Valid ShiftPunch"| E["status: present / overtime"]
    C -->|"Flagged / Open / Mock GPS"| F["status: review (Waiver Modal)"]
    C -->|"Past Day, No Punch & No Holiday"| G["status: absent"]
    F -->|"Operator Waiver (PUT /day)"| E
    G -->|"Reads absent count"| EL["Employee Leave Ledger (Availed)"]
    E -->|"Extra hours > 0"| OT["Overtime Page"]
```

## Status
- Done: Models, rulebook evaluation, Celery tasks, `AttendancePage.tsx`, `WhoIsInPage.tsx` (day-wise `?date=`), and `OvertimePage.tsx` (full-width end-to-end table with scoped Branch → Category filters) connected to live APIs.
- Known gaps:
  - `allowance_mode` from waivers is stored in `AttendanceFlagResolution` but not yet applied by `compute_day_allowances` (payroll phase).
  - `/auto-mark` and `/attendance-config` UI editing are not wired in `admin-web` yet.

## Do not
- Do not hardcode rule thresholds; use `AttendanceConfig`.
- Do not count auto-closed shift time as overtime before operator confirmation.
- Do not modify already-applied migrations; create new ones.

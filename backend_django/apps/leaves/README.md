# leaves

## Owns
- Models: None (uses `DriverLeave` and `HolidayList` from `apps.attendance`, plus `Driver` from `apps.drivers`)
- `admin-web` pages: `LeaveCalendarPage.tsx`, `EmployeeLeavePage.tsx`, `LeaveGranterPage.tsx`, `HolidayListPage.tsx` (all use local/demo state)

## Endpoints
- `GET /v1/admin/leaves/calendar`: Monthly leave calendar view
- `GET /v1/admin/leaves/employee/<driver_id>`: Single driver's leave balance and history
- `POST /v1/admin/leaves/grant`: Batch grant leaves to drivers
- `GET/PUT/DELETE /v1/admin/holidays/<holiday_id>`: Manage or delete a specific holiday

## Business rules
- Leaves (leave container):
  - No separate leave status: a leave day is an `ABSENT` day.
  - Each driver has a yearly leave balance ("container") sanctioned by `admin-web` users.
  - Paid offs on weekdays are drawn from this container.
  - An absent day consumes the balance. Once the balance is empty, absent days become unpaid (fines/deductions are a future payroll feature).
- Holidays:
  - Set per ride category; apply to every driver in that category.

## Depends on / affects
- Depends on: `attendance` (`DriverLeave`, `HolidayList`, `ist_today`), `drivers` (`Driver`), `accounts` (auth/RBAC), `core` (`apply_branch_and_category_scope`, date helpers).
- Signals (`core/signals.py`): Saving `DriverLeave` or `HolidayList` triggers `evaluate_driver_day_attendance` in `attendance`.
- Celery tasks: None.

## Status
- Done: All 4 backend endpoints implemented.
- Known gaps (`AUDIT.md`):
  - `LeaveCalendarPage.tsx`, `EmployeeLeavePage.tsx`, `LeaveGranterPage.tsx`, and `HolidayListPage.tsx` use local/demo state and make zero API calls to `/v1/admin/leaves/*` or `/v1/admin/holidays/<id>`.
  - Yearly leave container/balance model details beyond `DriverLeave`: UNKNOWN — ask.

## Do not
- Do not add a separate `LEAVE` attendance status; leave days map to `ABSENT` per business rules.
- Do not create duplicate leave/holiday models without checking `apps/attendance/models.py`.

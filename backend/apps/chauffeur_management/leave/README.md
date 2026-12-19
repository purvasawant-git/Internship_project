# leaves

## Owns
- Models:
  - `DriverLeave` (`driver_leave` table in `apps.chauffeur_management.leave`)
  - `LeavePolicySetting` (`leave_policy_settings` table — single global monthly leave rate controlled from `Admin Tools > Leave`)
- `admin-web` pages (menu order: **Leave Calendar** → **Leave Grantor** → **Employee Leave**):
  - `LeaveCalendarPage.tsx` (connected, single source of truth for creating/editing/deleting leave records)
  - `LeaveGranterPage.tsx` (local/demo state)
  - `EmployeeLeavePage.tsx` (connected, live derived ledger table)

## Endpoints
- `GET /v1/admin/leaves/types`: Single source of truth for allowed leave types (`Casual Leave` 1.0d, `Sick Leave` 1.0d, `Half Day` 0.5d)
- `GET / POST /v1/admin/leaves/calendar`: Monthly leave calendar view and **the only endpoint for creating individual leave records**
- `PATCH / DELETE /v1/admin/leaves/calendar/<leave_id>`: Update or remove a leave record (`approve_leave` + branch/category scope)
- `GET /v1/admin/leaves/employee`: Live derived employee leave ledger (one row per RBAC-scoped chauffeur, supporting `?year=YYYY&branch_id=...&category_id=...&search=...`)
- `POST /v1/admin/leaves/grant`: Batch grant leaves to drivers

*(Removed: `POST /v1/admin/attendance-config/leaves` and "Post Leave Transaction" UI/API, and per-driver `EmployeeLeaveSummaryView`.)*

## Business rules
- **Single source of truth:** Individual leave records are created ONLY from Leave Calendar (`/v1/admin/leaves/calendar`). No separate "Post Leave Transaction" flow exists.
- **Supported leave types:** `CL` (Casual Leave, `1.0d`), `SL` (Sick Leave, `1.0d`), and `Half Day` (`0.5d`). `EL`, `LWP`, `PL`, and `CO` are disallowed and rejected.
- **Auto-save & Filter Order:** `LeaveCalendarPage` has no manual `SAVE` button (edits persist immediately on change/blur), and enforces **Branch first → Ride Category second** with default RBAC locking.
- **RBAC scoping:** All driver queries and leave views are strictly restricted to the admin's allowed branches and ride categories (`apply_branch_and_category_scope`, `is_branch_allowed`, `is_category_allowed`).
- **Employee Leave live calculation (no stored balances):**
  - `MAX_LEAVE_BALANCE_CAP = 45.0` (configurable constant)
  - `Opening Balance (O/B)` = `(months from joining date till ref date) × (leave_granted_per_month from Admin Tools > Leave)`
  - `Applied` = sum of `DriverLeave.days` with `status = pending` (mobile app applications)
  - `Granted` = sum of `DriverLeave.days` with `status in (approved, availed)`
  - `Availed` = count of `AttendanceMaster` days with `status = absent`
  - `Leave Deduction` = `max(0, Availed - Granted)`
  - `Lapsed` = `max(0, O/B - 45)`
  - `Balance` = `max(0, min(O/B, 45) - Granted)`

## Flow Chart (Actions & Data Flow)
```mermaid
flowchart TD
    LC["Leave Calendar (UI)"] -->|"POST / PATCH / DELETE /v1/admin/leaves/calendar"| DL["DriverLeave Table (Single Source of Truth)"]
    LG["Leave Grantor (Batch)"] -->|"POST /v1/admin/leaves/grant"| DL
    MOB["Mobile App Leave Request (pending)"] --> DL
    AT["Admin Tools > Leave (leave_granted_per_month)"] --> LP["LeavePolicySetting Table"]
    HOL["Admin Tools > Holiday List"] -->|"Displayed in Blue"| LC
    DL -->|"Applied (pending) & Granted (approved/availed)"| EL["GET /v1/admin/leaves/employee"]
    ATT["AttendanceMaster (status = absent)"] -->|"Availed"| EL
    LP -->|"Monthly Rate × Months from DOJ"| EL
    DRV["Driver + EmployeeProfile.doj (RBAC Scoped)"] --> EL
    EL -->|"Derived O/B, Applied, Granted, Availed, Deduction, Lapsed, Balance"| UI["Employee Leave Table (Read-Only Live View)"]
```

## Depends on / affects
- Depends on: `attendance` (`AttendanceMaster`, `ist_today`), `drivers` (`Driver`, `EmployeeProfile.doj`), `accounts` (auth/RBAC), `core` (`apply_branch_and_category_scope`, date helpers).
- Signals (`core/signals.py`): Saving `DriverLeave` or `HolidayList` triggers `evaluate_driver_day_attendance` in `attendance`.

## Do not
- Do not add a separate `LEAVE` attendance status; leave days map to `ABSENT` per business rules.
- Do not re-introduce "Post Leave Transaction", `PL`, or `CO`.
- Do not store manual leave balances; all `Employee Leave` columns must remain derived in real time.

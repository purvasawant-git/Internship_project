# Overtime (OT) — Calculation, Effective Dating & Cross-Tab Behaviour

Last verified against code: 2026-12-25

This document explains how **Overtime (OT)** is calculated across all scenarios, every tab where OT appears, how **OT Rate** changes with **`Effective from`** (including past-month protection), and which views are **real-time** vs **frozen snapshots**.

---

## 1. End-to-End Overtime Data Flow

```mermaid
flowchart LR
    A["Mobile Punch / Admin Shift Edit<br/>(ShiftPunch)"] --> B["evaluate_driver_day_attendance()<br/>(attendance/rulebook.py)"]
    B --> C["AttendanceMaster<br/>(overtime_hours, status, flag_mask)"]
    C --> D["Attendance Overview<br/>(real-time)"]
    C --> E["Chauffeur Management → Overtime<br/>(real-time, excludes review/rejected)"]
    C --> F["recalculate_unlocked_payroll_for_driver_month()"]
    G["Payroll Inputs → Overtime Rate<br/>(DriverSalaryPackage.overtime_rate)"] --> H["run_monthly_payroll()<br/>(payroll_processing/services.py)"]
    F --> H
    H --> I["Payroll Process Sheet<br/>(DRAFT/COMPUTED live;<br/>VERIFIED/LOCKED/PUBLISHED frozen)"]
```

---

## 2. How Overtime Hours Are Calculated Across Scenarios

All daily OT hours are calculated in one place: `evaluate_driver_day_attendance()` in [rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L96-L217).

### A. Normal Duty Hours Threshold (`req_mins`)
`resolve_driver_config()` resolves the driver's required duty hours in this priority order:
1. Driver's `custom_reporting_from` / `custom_reporting_to` (if set)
2. Ride Category's `duty_hours` (or `working_hours_display`), with fallback to MongoDB `attendance_configs`
3. System default: `09:00–18:00`, `9.0` hours (`540` minutes)

### B. Scenario Matrix

| Scenario | How `overtime_hours` & `status` Are Computed | Paid / Payable OT? | Source |
|---|---|---|---|
| **Normal working day (`duty_mins > req_mins`)** | `ot_mins = duty_mins - req_mins`; `status = "overtime"`, `FLAG_OVERTIME` set. | **Yes** (`ot_hours * overtime_rate`). | [rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L166-L168) |
| **Normal working day (`duty_mins <= req_mins`)** | `ot_mins = 0`. If `duty_mins < req_mins - allowed_shortfall_mins` (default 15m), `FLAG_SHORTFALL` sets `status = "review"`. | **0 OT** (review day is unpaid until approved). | [rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L169-L170) |
| **Worked Holiday / Weekly Off** | `FLAG_SHORTFALL` **never** applies. `worked_on_offday = True`. OT = **only hours beyond `req_mins`** (`max(0, duty_mins - req_mins)`), **not** all hours worked. In Payroll, each approved worked off-day also earns **1 extra day's pay** + branch `OffdayAllowanceRule` (within monthly `H` off-day & `X` duty-day caps). | **Yes** (if not flagged/review). | [rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L169-L175), [services.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_processing/services.py#L254-L371) |
| **Auto-closed stale shift (`AUTO_CLOSED`)** | Shift closes at scheduled end (handling overnight schedules). Forces `ot_mins = 0`, sets `FLAG_MISSING_PUNCH_OUT`, `status = "review"`, even if driver punched in early. | **No** (0 paid days, 0 OT until approved; approving pays the day with **0 OT**). | [services.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/shifts/services.py#L8-L41), [rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L156-L165) |
| **Flagged / Review day** (`FLAG_MOCK_GPS`, `FLAG_MISSING_PUNCH_OUT`, `FLAG_SHORTFALL`) | `status = "review"`, `flag_resolution = "pending"`. | **No** (0 paid days, 0 payable OT). Held OT hours are shown on Payroll Process as `pending_held_ot_hours`. | [overtime_views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/overtime_views.py#L34-L37), [services.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_processing/services.py#L261-L278) |
| **Flagged day Approved / Rejected** | Users with `approve_flagged_attendance` (`super_admin`, `branch_admin`, `operator` in scope) resolve via `POST /v1/admin/attendance/resolve-flag` with mandatory reason. | **Approved:** day counts as paid & OT becomes payable.<br/>**Rejected:** stays unpaid with `0` OT. | [attendance_views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/attendance_views.py) |
| **Manual punch-out edit after approval/rejection** | Any punch change passes `punch_changed=True`, resets `flag_resolution = "pending"` and `status = "review"`, and recalculates OT from the new punches. | Held back in **review** until re-approved. | [rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L194-L202) |
| **Manual status change to `absent` or unworked `holiday`** | In `PUT /v1/admin/attendance/day`, `PUT /v1/admin/attendance/days`, and `resolve-flag`: zeroes `overtime_hours`, `duty_hours_worked`, `worked_on_offday`, and `allowance_amount`, recording old values in `AuditLog`. | **0 OT** (re-evaluation will not restore hours unless punches change). | [attendance_views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/attendance_views.py) |

---

## 3. Where Overtime Appears Across Tabs & Real-Time Behaviour

| Page / Tab | What It Shows / Edits | Real-Time or Snapshot? |
|---|---|---|
| **Chauffeur Management → Attendance → Attendance Overview** | Daily `status`, `duty_hours_worked`, `overtime_hours`, flags, and manual status/flag resolution. | **Real-time** (reads `AttendanceMaster`; updates immediately on punch, shift edit, or flag resolution). |
| **Chauffeur Management → Attendance → Overtime** (`/v1/admin/attendance/overtime`) | Lists days with `overtime_hours > 0` or `status = "overtime"`, **excluding** `review`, `pending`, and `rejected` days. | **Real-time** (reads live `AttendanceMaster`). |
| **Payroll → Payroll Inputs → Overtime Rate** (`PayrollInputsOvertimeRatePage.tsx`) | Per-driver `overtime_rate` (`₹/hr`) from `DriverSalaryPackage`, filtered by **`Effective from`** month. Drivers with no salary package or `basic <= 0` show `"Salary package missing"` and cannot be given a rate. | **Real-time save** to PostgreSQL `driver_salary_packages` (plus best-effort one-way Mongo sync). |
| **Payroll → Payroll Process** (`PayrollProcessPage.tsx`) | `OT HRS`, `OT AMT = ot_hours * overtime_rate`, `pending_held_ot_hours`, and `post_lock_approvals`. OT pay is included in `total_gross_payout`, **PT** (total gross), and **ESIC** (`basic_wages + overtime_and_extra`, **excluded** from the ESIC eligibility cap test), and **excluded** from **PF** (Basic only). | **Mixed:**<br/>• **`DRAFT` / `COMPUTED` runs:** auto-recalculate whenever attendance, shift punches, flag resolutions, or leaves change.<br/>• **`VERIFIED` / `LOCKED` / `PUBLISHED` / `PAID` runs:** **frozen snapshots** (never overwritten; post-lock flag approvals appear in `post_lock_approvals` for arrears). |

---

## 4. How Overtime Rate Changes & `Effective from` Work

Managed by `DriverOvertimeRateDetailView` ([views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_inputs/views.py#L628-L695)) and `upsert_effective_salary_package()` ([services.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_inputs/services.py#L261-L311)).

### Question: *"If today is December, can I apply an OT rate effective from November?"*
**No.**
1. **Past-month protection (`ensure_not_past_month`):**
   - Any `effective_from` strictly before the current IST month (e.g. `2026-11` when today is December 2026) is **read-only in the UI** (`"Past month (read-only)"`) and **rejected with `409 Conflict` by the backend** (`"Past months are read-only and cannot be modified."`).
   - This guarantees past payroll calculations and historical rates are never silently altered.
2. **Locked-run protection (`ensure_period_not_locked`):**
   - Even for the current or future months, if any `LOCKED`, `PUBLISHED`, or `PAID` payroll run already covers that driver in that effective range, edits are rejected with `409 Conflict`.
3. **How current/future `Effective from` versioning works:**
   - **Editing the same `effective_from` month** updates that version in place (only if not locked).
   - **Choosing a future `effective_from` month** (e.g. `2027-01`) closes the previous version (`prev.effective_to = 2027-01-01`) and creates a new `DriverSalaryPackage` row starting `2027-01-01`, copying `basic`, `hra`, `convenience`, `other_allowance`, and `wage_type` from the previous version and applying only the new `overtime_rate`.
   - Likewise, saving salary fields without `overtime_rate` preserves the existing `overtime_rate`.
   - PostgreSQL enforces non-overlapping date ranges per driver via `ExclusionConstraint` (`excl_salary_pkg_no_overlap`).

---

## 5. How Overtime Data Is Stored Across the Platform

| Data | Table / Collection | Source of Truth |
|---|---|---|
| Raw punch-in / punch-out timestamps & GPS flags | `shift_punches` (`ShiftPunch`, PostgreSQL) | Driver mobile app / Admin Shift edits |
| Evaluated daily `duty_hours_worked`, `overtime_hours`, `status`, `flag_mask`, `flag_resolution` | `attendance_master` (`AttendanceMaster`, PostgreSQL) | `evaluate_driver_day_attendance()` ([rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py)) |
| Duty-hour rules & grace minutes | `ride_categories` (PostgreSQL) + `attendance_configs` (MongoDB) | Category `duty_hours` overrides Mongo config |
| Per-driver OT rate (`₹/hr`) | `driver_salary_packages.overtime_rate` (`DriverSalaryPackage`, PostgreSQL) | Effective-dated PG table; best-effort one-way sync to Mongo `salary_configs` |
| Monthly payable OT amount & held OT snapshot | `payroll_lines.total_ot` + `package_snapshot` + `attendance_snapshot` (`PayrollLine`, PostgreSQL) | `run_monthly_payroll()` ([services.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_processing/services.py)) |

---

## 6. Drawbacks, Miscalculations & Inconsistencies Found

1. **Driver custom reporting times do not recompute `default_duty_hours` — `[RESOLVED]`:**
   - Updated `resolve_driver_config()` ([rulebook.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/chauffeur_management/attendance/rulebook.py#L63-L73)) so when both `custom_reporting_from` and `custom_reporting_to` are set, `default_duty_hours` is calculated from the window (including overnight shifts where `end <= start`). Confirmed `0` existing drivers in DB have custom reporting times set; verified/locked payroll runs are untouched.

2. **OT Rate (and Salary) edits do not auto-recalculate existing `COMPUTED` draft payroll runs ([views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_inputs/views.py#L569-L579), [views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/payroll_inputs/views.py#L679-L693)):**
   - Attendance edits, shift edits, flag approvals, and leave edits all call `recalculate_unlocked_payroll_for_driver_month()`, updating any `DRAFT`/`COMPUTED` payroll run immediately.
   - `DriverOvertimeRateDetailView` and `DriverSalaryDetailView` do **not** call `recalculate_unlocked_payroll_for_driver_month()`, so an existing draft Payroll Process sheet keeps the old `total_ot` until the admin clicks **Run Payroll** again.

3. **Overnight late punch-in after `00:00` gets assigned the next `business_date` ([driver_views.py](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/backend/apps/shifts/driver_views.py#L109-L143)):**
   - If a driver on a `23:55–07:30` night shift punches in at `00:05`, `DriverPunchInView.post` sets `business_date = ist_today()` (the new calendar day), attributing that shift's OT and attendance to the next date.

4. **`OvertimePage.tsx` category filter is client-side only ([OvertimePage.tsx](file:///c:/Users/Poorva/OneDrive/Desktop/Autoriders/Internship_project/admin-web/src/pages/OvertimePage.tsx#L51-L56)):**
   - `OvertimePage.tsx` filters `ride_category` in the browser after pagination, while `total` (`Showing X records`) and **Export CSV** (`/v1/admin/attendance/overtime/export`) do not pass `category_id` to the backend, so the count and CSV export reflect all categories of the branch instead of the selected category.

---

## 7. Rules / Invariants

1. **Never bypass `evaluate_driver_day_attendance()`** when punches change; `recalculate_unlocked_payroll_for_driver_month()` must stay triggered at the end of evaluation.
2. **Never include `review` / `pending` / `rejected` days** in payable OT on either the Overtime page or `run_monthly_payroll()`.
3. **Never allow `effective_from < current IST month`** or edits overlapping a `LOCKED`/`PUBLISHED`/`PAID` run.
4. **Never modify `VERIFIED`/`LOCKED`/`PUBLISHED`/`PAID` payroll runs** when OT rates or attendance flags change later; surface post-lock flag approvals via `post_lock_approvals`.

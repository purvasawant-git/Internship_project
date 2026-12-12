# AutoRiders — Project Context (read this first, every session)

## Business
AutoRiders is a chauffeur/driver company with 17 branches across India.
Drivers punch in/out via the Flutter driver-app. Admins manage everything in admin-web.
Backend: Django REST (backend_django/), recently migrated from FastAPI. Frontend: React+TS (admin-web/).

## Hierarchy
Branch (17) → Ride Category → Shift(s) → Drivers
- Each branch has two category TYPES:
  - CORPORATE: clients who contract AutoRiders directly.
  - STR: cars supplied to partner companies (e.g., Uber, Novotel, Shell). Many STR categories per branch, e.g., "STR - Novotel".
- Each ride category defines its own shift timings and duty hours. All drivers in a category inherit that shift unless overridden per driver.

## Attendance rules (FIRST PRIORITY)
Moved to `backend_django/apps/attendance/README.md` (read before editing attendance).

## Leaves & Holidays
Moved to `backend_django/apps/leaves/README.md` (read before editing leaves or holidays).

## Access control (RBAC)
Fully dynamic, checkbox-based: a super admin can grant/hide any module or action for any role.
Data is also scoped by branch and category.
Two main operator types:
- Accounts/Billing operator: payroll.
- HR/Normal operator: shifts, duties, daily attendance, leaves.

## Current scope
IN SCOPE NOW: Attendance (priority 1), Shifts/Duties, Leave, Masters (drivers, admins, categories, branches, RBAC).
LATER: Payroll, Dashboard, Live, Verify, Published Info, Admin Tools — currently demo/frontend-only.
Driver app is working; do not change its API contract unless explicitly told.

## Rules for the AI agent
- Do not read whole files when grep or a line range is enough.
- Make the smallest change that solves the task. No refactors unless asked.
- Show changes as diffs; do not re-explain unchanged code.
- Never modify migrations that are already applied; create new ones.
- The old FastAPI code is reference only; do not copy it in unless asked.
- Before editing code in apps/<x>, read apps/<x>/README.md. If your change alters endpoints, rules, or status, update that README in the same change and keep it under 60 lines.
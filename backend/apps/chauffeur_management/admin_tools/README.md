# admin_tools (Chauffeur Management → Admin Tools)

## Owns
- `config_views.py`: MongoDB `attendance_configs` (`GET/PUT /v1/admin/attendance-config`) and global `LeavePolicySetting` (`GET/PUT /v1/admin/leave-config` for `Admin Tools > Leave`)
- `holiday_views.py`: `HolidayList` CRUD (`GET/POST /v1/admin/attendance-config/holidays`, `PUT/PATCH/DELETE /v1/admin/holidays/<holiday_id>`)
- `urls.py`: Admin Tools routes
- `admin-web` pages: `HolidayListPage.tsx`, `AdminToolsLeavePage.tsx`

## RBAC & Business Rules
- **Holiday List:** Only `super_admin` and `branch_admin` can create, update, or delete holidays. `branch_admin` is restricted to their allowed branch and category scope; global/national holidays require `super_admin`. No manual `SAVE` button is needed; issuing or editing holidays persists immediately.
- **Leave Policy (`Admin Tools > Leave`):** Single global input (`leave_granted_per_month`, default `2.5`) stored in `LeavePolicySetting` and read live by `EmployeeLeaveLedgerView`.

## Flow Chart (Actions & Data Flow)
```mermaid
flowchart TD
    SA["Super Admin / Branch Admin"] -->|"Add Holidays Card (Scoped Branch & Category)"| HAPI["POST /v1/admin/attendance-config/holidays"]
    SA -->|"Edit / Delete Holiday"| HUPD["PUT / DELETE /v1/admin/holidays/<id>"]
    HAPI --> HDB["HolidayList Table"]
    HUPD --> HDB
    HAPI -->|"_sync_holiday_to_attendance"| AM["AttendanceMaster (absent -> holiday)"]
    HUPD -->|"On delete: revert auto-marked holiday"| AM
    HDB -->|"Shown in Blue"| LC["Leave Calendar"]
    AM -->|"Reduces absent count"| EL["Employee Leave (Availed)"]
    SA2["Super Admin / Leave Approver"] -->|"Admin Tools > Leave (Monthly Rate)"| LCFG["PUT /v1/admin/leave-config"]
    LCFG --> LPS["LeavePolicySetting Table"]
    LPS -->|"Recalculates O/B, Lapsed, Balance"| EL
```

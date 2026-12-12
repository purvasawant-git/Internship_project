# Codebase Audit (`backend_django/`, `admin-web/`, `driver-app/`)

---

## SECTION 1 — Backend Inventory (`backend_django/`)

### Checks & Migrations
- `python manage.py check`: **0 issues** (`System check identified no issues`).
- `python manage.py showmigrations`: All migrations applied (`[X]`): `accounts` (`0001`, `0002`), `attendance` (`0001`), `audit` (`0001`), `categories` (`0001`–`0003`), `drivers` (`0001`, `0002`), `payroll` (`0001`), `shifts` (`0001`), plus Django built-ins.
- Apps without `migrations/` (no own models): `core`, `dashboard`, `leaves`, `live`.

### Apps, Models & Routes
| App | Models (field count) | Route | Methods | View | Status |
|---|---|---|---|---|---|
| `core` | — | `/` | GET | `root_status` | IMPLEMENTED |
| `core` | — | `/health`, `/v1/heartbeat`, `/v1/auth/heartbeat` | GET | `health_check`, `heartbeat` | IMPLEMENTED |
| `core` | — | `/v1/config/app` | GET | `app_config` | IMPLEMENTED |
| `core` | — | `/schema`, `/docs`, `/redoc` | GET | `Spectacular*View` | IMPLEMENTED |
| `accounts` | `Branch`(4), `Permission`(4), `Role`(7), `AdminUser`(17) | `/v1/admin/auth/login` | POST | `AdminLoginView` | IMPLEMENTED |
| `accounts` | — | `/v1/admin/auth/change-password`, `/v1/admin/auth/me` | POST, GET | `AdminChangePasswordView`, `AdminMeView` | IMPLEMENTED |
| `accounts` | — | `/v1/admin/branches`, `/v1/admin/branches/<id>` | GET/POST, PUT/DEL | `BranchListCreateView`, `BranchDetailView` | IMPLEMENTED |
| `accounts` | — | `/v1/admin/roles`, `/v1/admin/permissions` | GET/POST, GET | `RoleListCreateView`, `PermissionListView` | IMPLEMENTED |
| `accounts` | — | `/v1/admin/admins`, `/v1/admin/admins/<id>` | GET/POST, GET/PATCH | `AdminListCreateView`, `AdminDetailView` | IMPLEMENTED |
| `accounts` | — | `/v1/admin/admins/export`, `/transfer-ownership` | GET, POST | `AdminExportView`, `TransferOwnershipView` | IMPLEMENTED |
| `accounts` | — | `/v1/admin/admins/<id>/(activate\|deactivate\|reset-password)` | POST | `AdminStatusActionView` | IMPLEMENTED |
| `categories` | `RideCategory`(11) | `/v1/categories` | GET | `PublicCategoryListView` | IMPLEMENTED |
| `categories` | — | `/v1/admin/categories`, `/<id>`, `/export` | GET/POST, PUT/DEL, GET | `AdminCategory*View` | IMPLEMENTED |
| `drivers` | `Driver`(31) | `/v1/auth/login`, `/logout`, `/me`, `/v1/me` | POST, POST, GET | `DriverLoginView`, `Logout`, `Me` | IMPLEMENTED |
| `drivers` | — | `/v1/auth/(verify\|change\|first-login\|reset)-password` | POST | `Driver*PasswordView` | IMPLEMENTED |
| `drivers` | — | `/v1/auth/profile-setup`, `/default-category` | POST, PATCH | `DriverProfileSetupView`, `DefaultCategory` | IMPLEMENTED |
| `drivers` | — | `/v1/admin/drivers`, `/<id>`, `/export`, `/activate\|deactivate\|reset-password` | GET/POST/PATCH | `AdminDriver*View` | IMPLEMENTED |
| `shifts` | `ShiftPunch`(22), `AttendanceAdjustment`(6) | `/v1/attendance/today`, `/history` | GET | `DriverTodayAttendanceView`, `History` | IMPLEMENTED |
| `shifts` | — | `/v1/attendance/(punch-in\|punch-out\|cancel-punch)` | POST | `DriverPunchIn/Out/CancelView` | IMPLEMENTED |
| `shifts` | — | `/v1/admin/dashboard/(summary\|on-duty)` | GET | `AdminDashboardSummary/OnDutyView` | IMPLEMENTED |
| `shifts` | — | `/v1/admin/shifts`, `/<id>`, `/auto-close-stale` | GET/POST/PATCH | `AdminShifts*View` | IMPLEMENTED |
| `shifts` | — | `/v1/admin/reports/attendance.csv` | GET | `AdminShiftsCsvExportView` | IMPLEMENTED |
| `attendance` | `AttendanceMaster`(24), `HolidayList`(4), `DriverLeave`(9), `AttendanceConfig`(19), `AttendanceFlagResolution`(11) | `/v1/admin/attendance`, `/attendance`, `/inspect`, `/day`, `/days`, `/export`, `/auto-mark`, `/who-is-in` | GET/PUT/POST | `AdminAttendance*View`, `AdminAutoMarkView`, `AdminWhoIsInView` | IMPLEMENTED |
| `attendance` | — | `/v1/admin/attendance-config`, `/holidays`, `/leaves` | GET/POST | `AdminAttendanceConfig/Holiday/LeaveView` | IMPLEMENTED |
| `leaves` | — | `/v1/admin/leaves/calendar`, `/employee/<id>`, `/grant`, `/v1/admin/holidays/<id>` | GET, POST, DEL | `LeaveCalendar/Employee/GrantView`, `HolidayDetailView` | IMPLEMENTED |
| `live` | — | `/v1/admin/live/drivers` | GET | `LiveDriversView` | IMPLEMENTED |
| `dashboard` | — | `/v1/admin/dashboard/analytics` | GET | `AnalyticsDashboardView` | IMPLEMENTED |
| `payroll` | `SalaryComponent`(9), `DriverSalaryProfile`(8), `DriverSalaryComponent`(3), `Loan`(15), `PayrollRun`(8), `PayrollLineItem`(18), `LoanInstallment`(9), `Reimbursement`(8), `Arrear`(6), `StopSalary`(6), `FinalSettlement`(9) | `/v1/admin/payroll/components`, `/drivers/<id>/salary`, `/loans`, `/loans/<id>/schedule`, `/runs`, `/runs/<id>`, `/lock`, `/publish` | GET/POST/PUT | `SalaryComponent*`, `DriverSalaryProfile*`, `Loan*`, `PayrollRun*` | IMPLEMENTED (Reimbursement/Arrear/StopSalary/Settlement have models, no views) |
| `audit` | `AuditLog`(6) | `/v1/admin/audit-logs` | GET | `AdminAuditLogsView` | IMPLEMENTED |

### Grep Hits (`TODO|FIXME|NotImplemented|mock|dummy|fastapi|pass$`)
- `TODO`, `FIXME`, `NotImplemented`, `dummy`: **0 hits** in `backend_django/apps/`.
- `mock`: GPS `in_is_mocked`/`out_is_mocked` fields & test fixtures only (`attendance/rulebook.py:138,187-194`, `shifts/models.py:31,37`, `shifts/views.py:126,167,176,195,216,221`, `shifts/tests.py:55,62`, `attendance/tests.py:85,93,103`).
- `fastapi`: Comments/docstrings only (`core/exceptions.py:5,21,23`, `shifts/urls.py:5`).
- `pass$`: `core/crypto.py:25` (fallback from raw key check to SHA-256 key derivation).

---

## SECTION 2 — Frontend Wiring (`admin-web/`)

| Page / Component | Endpoint Called | Method | Exists in Django? | Demo / Hardcoded Data? |
|---|---|---|---|---|
| `AuthContext.tsx` | `/v1/admin/auth/me` | GET | Y | No |
| `Login.tsx` | `/v1/admin/auth/login` | POST | Y (response shape mismatch) | No |
| `ChangePasswordModal.tsx` | `/v1/admin/auth/change-password` | POST | Y | No |
| `AdminsRegistry.tsx` | `/v1/admin/admins`, `/export`, `/activate`, `/deactivate` | GET/POST | Y | No |
| `AddAdminModal.tsx`, `AdminProfileModal.tsx`, `TransferOwnershipModal.tsx` | `/v1/categories`, `/v1/admin/admins*`, `/reset-password`, `/transfer-ownership` | GET/POST/PATCH | Y (reset-pw shape mismatch) | No |
| `DriversRegistry.tsx`, `AddDriverModal.tsx`, `DriverProfileModal.tsx` | `/v1/admin/branches`, `/v1/categories`, `/v1/admin/drivers*`, `/export`, `/reset-password` | GET/POST/PATCH | Y (reset-pw shape mismatch) | No |
| `CategoriesManager.tsx` | `/v1/admin/branches*`, `/v1/admin/categories*` | GET/POST/PUT | Y | No |
| `Dashboard.tsx`, `useShifts.ts`, `ShiftReviewModal.tsx`, `ShiftCorrectionModal.tsx`, `AddManualShiftModal.tsx` | `/v1/admin/branches`, `/v1/admin/shifts*`, `/v1/categories` | GET/POST/PATCH | Y (missing `counts`, `date_from`/`to`, `search`, `page_size`) | No |
| `FiltersBar.tsx:222` | `/v1/admin/reports/attendance.xlsx` | GET | **N** (only `.csv` exists) | No |
| `AttendancePage.tsx` | `/v1/admin/branches`, `/v1/admin/attendance`, `/inspect`, `/day`, `/days`, `/export` | GET/PUT | Y (**payload/format mismatches**) | No |
| `PayrollInputsLoanPage.tsx` | `/v1/admin/payroll/loans` | GET | Y | Partial (POST/PUT/DELETE local state) |

### Pages Using ONLY Demo/Empty State (Zero API Calls)
- `AnalyticsDashboardPage.tsx` (imports `analyticsDashboardData.ts`, ignores `/v1/admin/dashboard/analytics`)
- `LiveListPage.tsx`, `LiveMapPage.tsx` (`useLiveDriversFilter` uses `liveDriversData.ts`, ignores `/v1/admin/live/drivers`)
- `WhoIsInPage.tsx` (local array, ignores `/v1/admin/attendance/who-is-in`)
- `LeaveCalendarPage.tsx`, `EmployeeLeavePage.tsx`, `LeaveGranterPage.tsx` (local state, ignore `/v1/admin/leaves/*`)
- `HolidayListPage.tsx` (local state, ignores `/v1/admin/attendance-config/holidays` & `/v1/admin/holidays/<id>`)
- `PayrollInputsSalaryPage.tsx`, `PayrollInputsArrearsPage.tsx`, `PayrollInputsIncomeTaxPage.tsx`, `PayrollInputsLeaveTrackerPage.tsx`, `PayrollInputsOvertimeRatePage.tsx`, `PayrollInputsReimbursementPage.tsx`, `PayrollInputsSettlementPage.tsx`, `PayrollInputsStopSalaryPage.tsx`
- `PayrollProcessPage.tsx`, `PayrollQuickSalaryPage.tsx`, `PayrollPublishedPayslipPage.tsx`, `PayrollPublishedCTCPayslipPage.tsx`, `PayrollPublishedOTPayslipPage.tsx`, `PayrollPublishedLoanStatementPage.tsx`, `PayrollPublishedITStatementPage.tsx`
- Placeholders: `ChauffeurAttendanceLeafPage.tsx` (Overtime), `PayrollEmptyPage.tsx` (Payroll Statement, Payment Status, YTD Summary)

---

## SECTION 3 — Driver App Wiring (`driver-app/lib/`)

| Endpoint | Method | Exists in Django? | Request / Response Match? |
|---|---|---|---|
| `/v1/config/app` | GET | Y | Match (`heartbeat_seconds`, `sync_seconds`) |
| `/v1/auth/login` | POST | Y | Match (`mobile`/`login_id`, `password` -> `access_token`, `must_change_password`, `driver_name`, `login_id`, `mobile`) |
| `/v1/auth/me` | GET | Y | Match (`name`, `login_id`, `mobile`, `branch_id`, `branch`, `must_change_password`, `dob`, `dl_number`, `dl_expiry`, `default_category`) |
| `/v1/auth/logout` | POST | Y | Match |
| `/v1/auth/change-password` | POST | Y | Match (`old_password`, `new_password`) |
| `/v1/auth/verify-password` | POST | Y | Match (`current_password`) |
| `/v1/auth/first-login-password` | POST | Y | Match (`new_password`) |
| `/v1/auth/profile-setup` | POST | Y | Match (`name`, `mobile`, `dob`, `dl_number`, `dl_expiry`, `default_category`) |
| `/v1/auth/default-category` | PATCH | Y | Match (`default_category`) |
| `/v1/attendance/today` | GET | Y | Match (`shifts`, `has_open_shift`, `current_open_shift`, `can_punch_in`, `can_cancel`, `cancel_seconds_remaining`, `reporting_from`, `reporting_to`, `duty_hours`, `auto_closed_notice`, `explicit_closed_notice`) |
| `/v1/attendance/punch-in` | POST | Y | Match (`latitude`, `longitude`, `accuracy_m`, `is_mocked`, `category`) |
| `/v1/attendance/punch-out` | POST | Y | Match (`latitude`, `longitude`, `accuracy_m`, `is_mocked`) |
| `/v1/attendance/cancel-punch` | POST | Y | Match |
| `/v1/attendance/history` | GET | Y | Match (`limit`, `from_date`, `to_date` -> list of shift objects) |
| `/v1/categories` | GET | Y | Match (`branch_id` -> list with `name`) |

---

## SECTION 4 — Summary

### Endpoints Frontend Calls That Don't Exist in Django
- `GET /v1/admin/reports/attendance.xlsx` (`FiltersBar.tsx:222`) — only `.csv` exists in `apps/shifts/urls.py`.

### Django Endpoints Nothing Calls Yet
- `GET /v1/admin/dashboard/analytics`, `GET /v1/admin/live/drivers`, `GET /v1/admin/attendance/who-is-in`
- `GET /v1/admin/leaves/calendar`, `GET /v1/admin/leaves/employee/<id>`, `POST /v1/admin/leaves/grant`, `DELETE /v1/admin/holidays/<id>`, `GET/POST /v1/admin/attendance-config*`
- `GET/POST /v1/admin/roles`, `GET /v1/admin/permissions`, `GET /v1/admin/audit-logs`, `GET /v1/admin/categories/export`
- `GET/POST /v1/admin/payroll/components`, `GET/PUT /v1/admin/payroll/drivers/<id>/salary`, `POST /v1/admin/payroll/loans`, `GET /loans/<id>/schedule`, `GET/POST /v1/admin/payroll/runs*`
- `GET /v1/admin/dashboard/summary`, `GET /v1/admin/dashboard/on-duty`, `POST /v1/admin/shifts/auto-close-stale`, `POST /v1/admin/attendance/auto-mark`

### Incomplete / Missing Backend Views
- `payroll/models.py` defines `Reimbursement`, `Arrear`, `StopSalary`, and `FinalSettlement`, but **no API views/URLs** exist for them yet.
- `AdminShiftsCsvExportView` (`shifts/views.py`) exists, `.xlsx` export does not.

### Response-Shape & Payload Mismatches
1. **`POST /v1/admin/auth/login`**: `Login.tsx:36` reads top-level `res.data.{name, role, ...}`; Django nests them under `res.data.user`.
2. **`GET /v1/admin/shifts`**: `useShifts.ts` sends `page_size`, `date_from`, `date_to`, `search` and expects `{ total_pages, page_size, counts: { all, open, completed, flagged } }`; Django reads `limit`, ignores date/search filters, and omits `counts`/`total_pages`.
3. **`PUT /v1/admin/attendance/days`**: `AttendancePage.tsx:199` sends `{ items: [...] }`; Django `AdminAttendanceBulkUpdateView` reads `request.data.get("updates")`.
4. **`PUT /v1/admin/attendance/day`**: `AttendancePage.tsx:355` sends `{ waivers: {...} }`; Django `AdminAttendanceDayUpdateView` reads `reason`/`note` and ignores `waivers`.
5. **`GET /v1/admin/attendance/export`**: `AttendancePage.tsx:379` expects `.xlsx` blob; Django returns `text/csv`.
6. **`POST .../reset-password`**: `AdminProfileModal.tsx:322`, `DriversRegistry.tsx:165`, `DriverProfileModal.tsx:228` expect `{ temp_password }`; Django returns `{"detail": "..."}`.

### Config / Env Issues
- `backend_django/.env`: `REDIS_URL=` is blank (falls back to single-process `LocMemCache` instead of Redis), `READ_REPLICA_URL=` is blank, `ALLOWED_HOSTS` includes `*` with `DEBUG=True`.
- `driver-app/lib/services/api_service.dart`: `defaultBaseUrl` is hardcoded to a temporary `trycloudflare.com` URL.

### Top 10 Critical Problems (Ranked by Severity)
1. **Critical** — `POST /v1/admin/auth/login` response mismatch (`res.data.user` vs top-level) breaks role/branch routing in `Login.tsx`.
2. **Critical** — `PUT /v1/admin/attendance/days` (`items` vs `updates`) and `/day` (`waivers` vs `reason`) mismatches break attendance saves from `AttendancePage.tsx`.
3. **Critical** — `GET /v1/admin/shifts` ignores `date_from`, `date_to`, `search`, `page_size` and omits `counts`/`total_pages`, breaking `Duties / Shifts` filtering and pagination.
4. **High** — `GET /v1/admin/reports/attendance.xlsx` does not exist (`404`), and `/v1/admin/attendance/export` returns CSV while `AttendancePage.tsx` saves it as `.xlsx`.
5. **High** — 20+ `admin-web` pages (Dashboard, Live, Leave, Holidays, all Payroll/Loan views) have zero API wiring and render empty/local state despite Django endpoints existing.
6. **High** — `reset-password` endpoints omit `temp_password` in JSON, breaking the admin/driver password-reset modals in `admin-web`.
7. **Medium** — `REDIS_URL` is unset in `backend_django/.env`, disabling shared Redis caching and distributed login rate-limiting across workers.
8. **Medium** — `payroll` models `Reimbursement`, `Arrear`, `StopSalary`, and `FinalSettlement` have no views/URLs yet.
9. **Medium** — `driver-app` `defaultBaseUrl` relies on an ephemeral `trycloudflare.com` tunnel URL.
10. **Low** — `ALLOWED_HOSTS=*` and `DEBUG=True` in `backend_django/.env` must be hardened before production deployment.

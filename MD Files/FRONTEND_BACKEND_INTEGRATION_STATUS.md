# admin-web Page-to-Django-App Integration Status

> **Current state** after PostgreSQL 16 schema alignment, SimpleJWT auth, RBAC consolidation, and Phase 4 updates.

| admin-web Route | Page Component | Django App(s) | Backend Endpoints | Present Status |
|---|---|---|---|---|
| /login | Login.tsx | accounts | POST /v1/admin/auth/login, /refresh, /logout, /logout-all, GET /me, POST /change-password | **Wired** (SimpleJWT + refresh rotation) |
| /dashboard | AnalyticsDashboardPage.tsx | dashboard | GET /v1/admin/dashboard/analytics, /summary, /on-duty | **Partially Wired** (fetches /analytics on load; charts still use fallback analyticsDashboardData.ts) |
| /live/list, /live/map | LiveListPage.tsx, LiveMapPage.tsx | live | GET /v1/admin/live/drivers | **Wired** (via useLiveDriversFilter.ts) |
| /duties/shifts | Dashboard.tsx | shifts, accounts | GET/POST /v1/admin/shifts, PATCH/DELETE /v1/admin/shifts/<id>, GET /v1/admin/branches, GET /v1/admin/reports/attendance.csv | **Wired** |
| /drivers | DriversRegistry.tsx | drivers, accounts, categories | GET/POST /v1/admin/drivers, GET/PATCH /<id>, /activate, /deactivate, /reset-password, GET /export, GET /v1/categories, GET /v1/admin/branches | **Wired** (sensitive KYC stripped unless view_sensitive_profile) |
| /admins | AdminsRegistry.tsx | accounts, categories | GET/POST /v1/admin/admins, PATCH /<id>, /activate, /deactivate, /reset-password, POST /transfer-ownership, GET /export, GET /v1/admin/roles | **Wired** (5 roles, code-managed permissions) |
| /categories, /categories/:type | CategoriesManager.tsx | categories, accounts | GET/POST /v1/admin/categories, PUT /<id>, GET /export, GET/POST /v1/admin/branches, PUT /<id> | **Wired** |
| /attendance | AttendancePage.tsx | attendance, shifts, categories, accounts | GET /v1/admin/attendance, /inspect, PUT /day, PUT /days, GET /export, POST /auto-mark, GET/POST /v1/admin/shifts | **Wired** (duplicate /chauffeur/attendance route removed) |
| /chauffeur/attendance/who-is-in | WhoIsInPage.tsx | attendance | GET /v1/admin/attendance/who-is-in | **Wired** |
| /chauffeur/leave/calendar, employee, granter | LeaveCalendarPage.tsx, EmployeeLeavePage.tsx, LeaveGranterPage.tsx | leaves | GET /v1/admin/leaves/calendar, GET /v1/admin/leaves/employee/<id>, POST /v1/admin/leaves/grant, GET/POST /v1/admin/attendance-config/leaves | **Unwired** (local React state; backend endpoints ready) |
| /chauffeur/admin-tools/holidays | HolidayListPage.tsx | attendance | GET/POST /v1/admin/attendance-config/holidays, DELETE /v1/admin/holidays/<id> | **Unwired** (local React state; backend endpoints ready) |
| /payroll/inputs/* (9 pages) | PayrollInputs*Page.tsx | payroll_inputs | GET/POST /v1/admin/payroll/groups, /allowances, /salary-configs, /tax-rules, /loans, /loans/<id>/schedule, /holds | **Partially Wired** (only PayrollInputsLoanPage calls /loans; others use payrollData.ts; reimbursements/arrears/settlements endpoints pending) |
| /payroll/process/*, /payroll/verify/* | PayrollProcessPage.tsx, PayrollQuickSalaryPage.tsx | payroll_processing | GET/POST /v1/admin/payroll/runs, GET /runs/<id>, POST /verify, POST /lock | **Unwired** (mock payrollData.ts; backend + Maker-Checker ready) |
| /payroll/published-info/* | PayrollPublished*Page.tsx | payroll_published | POST /v1/admin/payroll/runs/<id>/publish, PATCH /lines/<id>/payment, GET /runs/<id>/export | **Unwired** (mock payrollData.ts; backend + export stripping ready) |
| *(No UI page)* | — | audit, attendance | GET /v1/admin/audit-logs, GET/PUT /v1/admin/attendance-config (MongoDB) | **Backend Ready, No UI Page** |

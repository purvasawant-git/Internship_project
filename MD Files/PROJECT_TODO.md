# Project TO-DO List

## 1. Frontend (admin-web) Wiring & UI Updates
- [ ] Bind AnalyticsDashboardPage.tsx charts to live GET /v1/admin/dashboard/analytics data and remove static analyticsDashboardData.ts fallback.
- [ ] Wire LeaveCalendarPage.tsx, EmployeeLeavePage.tsx, and LeaveGranterPage.tsx to /v1/admin/leaves/* and /v1/admin/attendance-config/leaves (supporting from_date, to_date, days, duration_type, and SA/BA approve_leave gating).
- [ ] Wire HolidayListPage.tsx to GET/POST /v1/admin/attendance-config/holidays and DELETE /v1/admin/holidays/<id> (with ride_category_id and is_national controls).
- [ ] Wire all Payroll pages (pages/payroll/*) to /v1/admin/payroll/* endpoints (groups, allowances, salary-configs, tax-rules, loans, holds, runs, verify, lock, publish, line payment, export).
- [ ] Enforce Maker-Checker in Payroll UI (disable Verify/Lock/Publish when run.created_by_id === user.id) and display PayrollStageLog history + UTR/payment_status updates.
- [ ] Hide sensitive KYC/banking fields (PAN, bank_account_no, IFSC, PF_number, DOB) in DriverProfileModal.tsx and AddDriverModal.tsx unless the user has view_sensitive_profile.
- [ ] Update CategoriesManager.tsx for Branch state input and single branch_id on Ride Categories.
- [ ] Build UI pages/views for Audit Logs (GET /v1/admin/audit-logs) and MongoDB Attendance Config (GET/PUT /v1/admin/attendance-config).

## 2. Backend (backend) Remaining Endpoints & Tests
- [ ] Add views and URLs in apps/payroll_inputs for ReimbursementClaim (/v1/admin/payroll/reimbursements), PayrollArrear (/v1/admin/payroll/arrears), and FinalSettlement (/v1/admin/payroll/settlements).
- [ ] Re-wire apps/core/signals.py for DriverLeave / HolidayList attendance re-evaluation and Celery outbox sync.
- [ ] Add Django unit/integration tests for apps.shifts, apps.leaves, apps.categories, apps.live, apps.dashboard, and apps.core (MongoDB + Outbox).

## 3. Mobile (driver-app)
- [ ] Test SimpleJWT login, 401 refresh rotation, logout, and attendance punch-in/out on a device/emulator against the live Django backend.
- [ ] Build the release APK with --dart-define=API_BASE_URL=https://api.yourdomain.com.

## 4. Infrastructure & Production Cutover
- [ ] Ensure PostgreSQL 16, Redis, and MongoDB are running; apply db_init/postgres_init.sql and run migrate with svc_migrate, then switch runtime DATABASE_URL to svc_app.
- [ ] Replace placeholder secrets in backend/.env (DJANGO_SECRET_KEY, JWT_SECRET, SENSITIVE_DATA_KEY) and set ENABLE_DJANGO_ADMIN=False in production.
- [ ] Finish Cloudflare Tunnel setup (cloudflared Windows service, Public Hostname HTTP -> 127.0.0.1:8000, SSL/TLS mode Full, domain added to ALLOWED_HOSTS).
- [ ] Delete obsolete db_init/01_mysql_attendance.sql if still present.

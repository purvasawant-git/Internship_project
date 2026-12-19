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

## 5. Known Issues (Last verified: `b248a67`, 2026-12-16)

### Must Fix
- [ ] **Broken import in `apps/categories/tests.py:5`:** Imports `AdminRole` and `AdminUser` from `apps.accounts.models` (replaced by `User`, `AdminProfile`, `Group`). Rewrite to use `User`, `AdminProfile`, `Group` (`super_admin`), and verify with `python manage.py test apps.categories`.
- [ ] **Apply new migrations on staging/production:** Run `python manage.py migrate` for `categories.0002_ridecategory_deactivated_by_branch` and `drivers.0002_driver_deactivated_by_branch`, and verify with `migrate --check`.
- [ ] **Redis timeout & silent lockout bypass (`base.py:108-110`, `local.py:23-24`):** `base.py` reads `REDIS_SOCKET_CONNECT_TIMEOUT` / `REDIS_SOCKET_TIMEOUT` (default `2`s), while `local.py` sets `0.25`s / `0.5`s. Ensure production `.env` does not inherit short dev timeouts and uses `config.settings.prod` (because `IGNORE_EXCEPTIONS: True` silently disables rate limiting/lockout on timeout).

### Should Fix
- [ ] **Backfill old cascade-deactivated rows (`accounts/views.py:235-256`, `categories/models.py:42`, `drivers/models.py:48`):** Rows deactivated before `deactivated_by_branch` existed have `deactivated_by_branch=False`. Find with `SELECT id, name, branch_id FROM drivers WHERE is_active = false AND deactivated_by_branch = false;` and restore confirmed ones manually.
- [ ] **Dead code in `backend/apps/drivers/views.py`:** Unrouted (`urls.py:20` routes `admin_views.py`). Delete it or mark it unused after grepping for references.
- [ ] **Decide on `PUT` alias on `AdminDriverDetailView` (`drivers/admin_views.py:302-303`):** Currently delegates `PUT` to `self.patch` even though `admin-web` uses `PATCH`. Keep or remove so `PUT` returns `405`.
- [ ] **Audit log retention (`audit/models.py`):** E2E test cleanup deleted `UITEST` audit rows; never run cleanup scripts against staging/production.
- [ ] **Re-test with real Redis (`local.py:9-20`):** Phase 6 E2E ran with `LocMemCache` fallback (Docker Redis stopped). Start Redis (`docker compose up -d` in `db_init/`) and re-test login lockout, rate limits, and token blacklisting.

### Nice to Have
- [ ] **Rows-per-page options (`TablePagination.tsx:16`):** `pageSizeOptions` is `[15, 25, 50, 100]` (no `10` option). Confirm with product/UI if `15` is intended.
- [ ] **Transfer Ownership E2E execution (`TransferOwnershipModal.tsx:59`):** Only Step 1 validation was tested in E2E; test `POST /v1/admin/admins/transfer-ownership` end-to-end on disposable staging.


Commands to run on your other laptop (PowerShell)
Pull latest code & migrations:
powershell
git pull origin main
Apply migrations & seed dummy data (in backend/):
powershell
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_data --seed 42
(If you want a completely fresh reset on the other laptop instead, run .\.venv\Scripts\python.exe manage.py seed_demo_data --reset --seed 42.)
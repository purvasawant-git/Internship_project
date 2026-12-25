# Project TO-DO List

## 1. Additional Cross-Module Problems (Open)

1. **Overnight Shifts (`business_date` vs Midnight Crossing):**
   - `auto_close_stale_shifts` (`backend/apps/shifts/services.py`) handles overnight `sched_end_dt <= sched_start_dt`, but `DriverShiftStatusView.get` and `DriverPunchInView.post` (`backend/apps/shifts/driver_views.py`) query/assign `business_date=ist_today()` instead of checking open shifts across midnight or matching late-night shifts (`22:00`/`23:55`) when punching in just after `00:00`.
2. **Duplicate `PayrollInputsLeaveTrackerPage.tsx` Dead File:**
   - `/payroll/inputs/leave-tracker` renders `EmployeeLeavePage.tsx`, so the old mock `PayrollInputsLeaveTrackerPage.tsx` should be deleted once verified.
3. **Browser Tab State vs Server State:**
   - `TaxRegimeRule` enforces optimistic locking (`version` / `409 Conflict`), but cached tab state in the browser can still show stale data after edits in another tab unless refreshed on `tab:activated`.

---

## 2. Frontend (`admin-web`) Remaining UI Updates
- [ ] Bind `AnalyticsDashboardPage.tsx` charts to live `GET /v1/admin/dashboard/analytics` data and remove static `analyticsDashboardData.ts` fallback.
- [ ] Hide sensitive KYC/banking fields (`PAN`, `bank_account_no`, `IFSC`, `PF_number`, `DOB`) in `DriverProfileModal.tsx` and `AddDriverModal.tsx` unless the user has `view_sensitive_profile`.
- [ ] Update `CategoriesManager.tsx` for Branch state input and single `branch_id` on Ride Categories.
- [ ] Build UI pages/views for Audit Logs (`GET /v1/admin/audit-logs`) and MongoDB Attendance Config (`GET/PUT /v1/admin/attendance-config`).

---

## 3. Backend (`backend`) Remaining Tests & Signals
- [ ] Re-wire `apps/core/signals.py` for `DriverLeave` / `HolidayList` attendance re-evaluation and Celery outbox sync.
- [ ] Add Django unit/integration tests for `apps.shifts`, `apps.categories`, `apps.live`, `apps.dashboard`, and `apps.core` (MongoDB + Outbox).

---

## 4. Mobile (`driver-app`)
- [ ] Test SimpleJWT login, 401 refresh rotation, logout, and attendance punch-in/out on a device/emulator against the live Django backend.
- [ ] Build the release APK with `--dart-define=API_BASE_URL=https://api.yourdomain.com`.

---

## 5. Infrastructure & Production Cutover
- [ ] Ensure PostgreSQL 16, Redis, and MongoDB are running; apply `db_init/postgres_init.sql` and run `migrate` with `svc_migrate`, then switch runtime `DATABASE_URL` to `svc_app`.
- [ ] Replace placeholder secrets in `backend/.env` (`DJANGO_SECRET_KEY`, `JWT_SECRET`, `SENSITIVE_DATA_KEY`) and set `ENABLE_DJANGO_ADMIN=False` in production.
- [ ] Finish Cloudflare Tunnel setup (`cloudflared` Windows service, Public Hostname HTTP -> `127.0.0.1:8000`, SSL/TLS mode Full, domain added to `ALLOWED_HOSTS`).
- [ ] Delete obsolete `db_init/01_mysql_attendance.sql` if still present.

---

## 6. Known Issues

### Must Fix
- [ ] **Broken import in `apps/categories/tests.py:5`:** Imports `AdminRole` and `AdminUser` from `apps.accounts.models` (replaced by `User`, `AdminProfile`, `Group`). Rewrite to use `User`, `AdminProfile`, `Group` (`super_admin`), and verify with `python manage.py test apps.categories`.
- [ ] **Apply new migrations on staging/production:** Run `python manage.py migrate` for `categories.0002_ridecategory_deactivated_by_branch`, `drivers.0002_driver_deactivated_by_branch`, and `drivers.0003_employeeprofile_esic_period_history`, and verify with `migrate --check`.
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

---

## Commands to Run on Another Laptop (PowerShell)
Pull latest code & migrations:
```powershell
git pull origin main
```
Apply migrations & seed dummy data (in `backend/`):
```powershell
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_data --seed 42
```
(For a completely fresh reset, run `.\.venv\Scripts\python.exe manage.py seed_demo_data --reset --seed 42`.)

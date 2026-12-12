# AutoRiders Project Structure

Quick 1–2 line guide to every main folder and subfolder in the repository and how they connect.

---

## 1. `backend_django/` — Django REST Backend (Port `8000`)
Serves both `admin-web` and `driver-app` over REST APIs, connected to MySQL/PostgreSQL, Redis, and Celery.

- **`config/`**: Django project settings (`base.py`, `local.py`, `production.py`, `test.py`), root URL router (`urls.py`), Celery setup (`celery.py`), and read-replica DB router (`db_router.py`).
- **`apps/`**: Feature-based backend modules matching the frontend tabs:
  - **`core/`**: Shared reusable utilities — branch/category queryset scoping (`scoping.py`), streaming CSV exports (`exports.py`), Fernet field encryption (`crypto.py`), FastAPI-compatible error handler (`exceptions.py`), and cross-tab sync signals (`signals.py`).
  - **`accounts/`**: Admin authentication (`JWT` + `token_version`), Branches, Admin Users, and dynamic RBAC (`Role`, `Permission`, branch/category scoping).
  - **`drivers/`**: Driver mobile auth (`/v1/auth/*`), profile setup, and Admin Driver Registry CRUD (with encrypted PAN/bank fields and custom schedule overrides).
  - **`categories/`**: Ride Categories, multi-branch/global category assignment, duty hours, and shift allowances.
  - **`shifts/`**: Driver mobile punch-in/punch-out/cancel (`/v1/attendance/*`) and Admin Shifts management & reports (`/v1/admin/shifts*`).
  - **`attendance/`**: Monthly Uh, also. Attendance Overview, Who Is In, 9-Rule Constraint Engine (`rulebook.py`), `AttendanceConfig`, and Celery background tasks (`tasks.py`).
  - **`leaves/`**: Leave Calendar, Employee Leave summary, batch Leave Granter, and Holiday List (auto-syncs `AttendanceMaster` via signals).
  - **`live/`**: Live fleet status and latest GPS coordinates (`/v1/admin/live/drivers`) for the Live List & Map tabs.
  - **`dashboard/`**: Aggregated KPIs, department counts, top leave takers, and payroll trends (`/v1/admin/dashboard/analytics`).
  - **`payroll/`**: Flexible `SalaryComponent`s, `DriverSalaryProfile`, `Loan` & `LoanInstallment` schedules, and monthly `PayrollRun` processing.
  - **`audit/`**: SQL-paginated `AuditLog` viewer (`/v1/admin/audit-logs`).
- **`scripts/`**: Maintenance scripts (including `reset_database_clean_state.py` to reset DB IDs to 1 and clear cache).
- **`loadtests/`**: `k6` and `locust` scripts for 1,300 RPS load testing.
- **`nginx/`**: Reverse-proxy config (`cutover.conf`) for production & side-by-side cutover.

---

## 2. `admin-web/` — React + TypeScript Admin Portal (Port `5173`)
Web dashboard for admins, operators, and branch managers, talking to `backend_django` via `VITE_API_URL`.

- **`src/api/`**: Axios HTTP client (`client.ts`) with JWT header injection and 401 auto-logout.
- **`src/auth/`**: Auth context (`AuthContext.tsx`), route guards (`ProtectedRoute.tsx`), and frontend RBAC helpers (`rbac.ts`).
- **`src/layouts/`**: Main navigation shell (`AppLayout.tsx`) with module launcher, sub-tabs, and mobile drawer.
- **`src/pages/`**: Page views for Dashboard, Duties/Shifts, Live List/Map, Chauffeur Attendance/Leave/Holidays, Payroll (`pages/payroll/`), and Masters (Drivers, Admins, Categories).
- **`src/components/`**: Reusable UI components grouped by feature (`attendance/`, `operations/`, `live/`, `masters/`, `payroll/`, `navigation/`, `common/`).
- **`src/hooks/` & `src/utils/`**: Custom React hooks (`useLiveDriversFilter`, `usePayrollDriverFilter`) and date/shift status helpers.
- **`src/types/` & `src/data/`**: TypeScript interfaces and shared statutory calculators (`calculatePT`).

---

## 3. `driver-app/` — Flutter Mobile App (Android)
Mobile app for drivers to punch in/out, view shift history, and manage their profile.

- **`lib/services/`**: `ApiService` (`Dio` HTTP client, JWT bearer interceptor, and backend URL config).
- **`lib/providers/`**: State management (`AuthProvider` for login/heartbeat/password flows; `AttendanceProvider` for punch-in/out/cancel/history).
- **`lib/screens/`**: Mobile UI screens (Login, Home/Punch, Records, Profile).
- **`lib/widgets/`**: Reusable mobile widgets (such as `category_picker_sheet.dart`).

---

## 4. Other Root Folders
- **`design/`**: UI/UX design assets and reference mockups.
- **`.agents/`**: Local AI assistant skills and plugin configurations.

---

## 5. How to Start the Portal (Localhost)

### 1. Start Django Backend (Port `8000`)
```powershell
cd backend_django
.\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
```
- **API Docs (Swagger):** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

### 2. Start Admin Web Portal (Port `5173`)
Open a second terminal:
```powershell
cd admin-web
npm run dev
```
- **Portal URL:** `http://localhost:5173`

### 3. (Optional) Cloudflare Tunnel for Mobile App (`driver-app`)
Open a third terminal if testing the Android app over the internet:
```powershell
.\cloudflared.exe tunnel --url http://127.0.0.1:8000
```

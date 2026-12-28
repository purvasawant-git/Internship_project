# AutoRiders driver-app — Easy-to-Understand Architecture, Connections & Design Guide

> **Purpose:** A plain-English guide to how driver-app (Flutter) works internally, how it connects to the Django backend, Redis, Celery, PostgreSQL, MongoDB, and admin-web, and the exact design rules and Redis TTLs used across the system.

---

## 1. The Big Picture: How Everything Connects

Think of the system as five parts working together:

```mermaid
flowchart LR
    App["driver-app (Mobile)"] -->|"1. HTTPS + JWT Token"| API["Django Backend (DRF)"]
    Admin["admin-web (Browser)"] -->|"1. HTTPS + Admin JWT"| API

    API -->|"2. Main Data (ACID)"| PG["PostgreSQL 16 (via PgBouncer)"]
    API -->|"3. Fast Temp Storage"| Redis["Redis 7"]
    API -->|"4. Background Jobs"| Celery["Celery Worker"]
    Celery -->|"5. Updates & Analytics"| PG
    Celery -->|"5. Telemetry & Audit"| Mongo["MongoDB"]
    API -->|"6. Live Map & Rules"| Mongo
```

### Established Connections Explained Simply

1. **driver-app <-> Django Backend (HTTPS / REST API)**
   - The mobile app never talks directly to PostgreSQL, Redis, or MongoDB. Every action (login, punch in, leave request, expense claim) goes through ApiService (Dio HTTP client) to the Django REST API (/v1/...).
   - In production, Nginx receives HTTPS traffic and forwards it to Django. In debug mode, if the primary URL fails, ApiService probes local LAN/emulator URLs concurrently to find a running local backend.

2. **Django Backend <-> PostgreSQL 16 (via PgBouncer)**
   - PostgreSQL is the **permanent source of truth** for users, drivers, shifts, attendance, leaves, expenses, and payroll.
   - In production, Django connects through **PgBouncer** (transaction pooling, pool size 60) so hundreds of concurrent driver requests reuse database connections without overloading PostgreSQL.

3. **Django Backend <-> Redis 7 (3 Separate Logical Databases)**
   - **Redis DB 0 (Django Cache):** Stores short-lived keys for fast lookups — punch idempotency, attendance rule caching, and login lockout counters.
   - **Redis DB 1 (Celery Broker):** Acts as a waiting queue where Django drops background tasks (like "recalculate attendance" or "send outbox event to MongoDB") for Celery to pick up.
   - **Redis DB 2 (Celery Result Backend):** Stores task completion status/results for Celery.
   - *Local Dev Safety:* If Redis is not running locally on Windows, config/settings/local.py automatically falls back to in-memory LocMemCache so the app never stalls.

4. **Django Backend -> Celery Worker -> PostgreSQL & MongoDB**
   - Slow or non-critical work is pushed off the HTTP request into **Celery** using transaction.on_commit(...) so the driver gets a fast response on their phone.
   - Celery reads/writes PostgreSQL (e.g., updating AttendanceMaster) and writes time-series telemetry and audit logs to **MongoDB** (e.g., duty_analytics, driver_location_history).
   - A scheduled **Celery Beat** job runs every 15 minutes to auto-close stale shifts that drivers forgot to punch out of.
   - *Local Dev Safety:* CELERY_TASK_ALWAYS_EAGER = True in local.py runs Celery tasks inline immediately, so you don't need a separate Celery worker running on Windows during development.

5. **driver-app -> Backend -> admin-web (How Data Appears on Admin)**
   - When a driver punches in/out in driver-app, Django saves it to PostgreSQL (shift_punches), and admin-web immediately sees it on the **Live Shifts / Attendance** pages.
   - When a driver submits a leave request in driver-app, Django saves it to PostgreSQL (driver_leave with status = pending), and admin-web immediately sees it on **Leave Calendar** and under the **Applied** column in **Employee Leave Tracker**.

---

## 2. Redis Variables & Exact TTLs

Every key stored in Redis has a **TTL (Time To Live)** — after that time, Redis automatically deletes it so memory stays clean.

| Redis Key Pattern | Redis DB | TTL | Why It Exists & How It Works |
| :--- | :--- | :--- | :--- |
| idem:{client_request_id} | DB 0 (Cache) | **86,400s (24 hours)** | **Double-punch protection:** When the driver taps Punch In or Punch Out, the app sends a unique UUIDv4. Django saves the created shift ID under this key for 24 hours. If the driver taps twice or the network retries, Django returns the existing shift instead of creating a duplicate. |
| config:att:{driver_id} | DB 0 (Cache) | **300s (5 minutes)** | **Fast rulebook lookup:** Stores the merged attendance rules (global + branch + category + driver overrides from MongoDB). Avoids hitting MongoDB on every /v1/attendance/today poll. Immediately deleted when an admin updates rules. |
| auth:fail:{namespace}:{identifier} | DB 0 (Cache) | **300s (5 minutes)** | **Wrong-password counter:** Counts failed login attempts per user/IP within a 5-minute sliding window. Deleted immediately on a successful login. |
| auth:lock:{namespace}:{identifier} | DB 0 (Cache) | **300s (5 minutes)** | **Temporary login lockout:** Created once auth:fail reaches 10 failed attempts; blocks further login attempts for 5 minutes. Cleared on successful login. |
| Celery broker queue keys (celery) | DB 1 (Broker) | **Until consumed** | Holds queued background tasks (evaluate_attendance_task, core.process_outbox_event) until a Celery worker picks them up. |
| Celery result keys (celery-task-meta-*) | DB 2 (Results) | **Celery default (1 day)** | Tracks task state/results when Celery executes async tasks in production. |

---

## 3. JWT & Authentication Lifecycle (In Simple Steps)

1. **Two Tokens on Login:**
   - When the driver logs in (POST /v1/auth/login), Django's SimpleJWT issues:
     - **Access Token (short-lived: 10 minutes default, JWT_ACCESS_MINUTES):** Sent in the Authorization: Bearer <token> header on every API call.
     - **Refresh Token (long-lived: 7 days default, JWT_REFRESH_DAYS):** Used only to get a fresh access token when the 10-minute access token expires.
2. **Token Storage in driver-app:**
   - Both tokens are saved in encrypted phone storage (FlutterSecureStorage using AES-GCM on Android) **and** cached in RAM (_cachedToken, _cachedRefreshToken) so ApiService doesn't slow down decrypting storage on every request.
3. **Automatic Token Refresh & Rotation:**
   - If any API call returns 401 Unauthorized, ApiService automatically calls POST /v1/auth/refresh (deduplicated via _refreshFuture so multiple simultaneous calls don't refresh twice), saves the new access + rotated refresh token, blacklists the old refresh token in PostgreSQL, and retries the original request.
4. **30-Second Heartbeat & Instant Admin Kick-Out:**
   - AuthProvider runs a timer every 30 seconds (configurable via GET /v1/config/app) calling GET /v1/auth/me.
   - DriverJWTAuthentication checks User.is_active and Driver.is_active on every request. If an admin deactivates the driver or resets their password (which blacklists their tokens), the next heartbeat gets a 401, clears local tokens, and immediately sends the app back to LoginScreen.
5. **Offline Launch Protection:**
   - When the app opens, checkAuthStatus() calls GET /v1/auth/me. If the phone has no internet (connection error / timeout, not a 401), the app keeps the driver signed in locally instead of forcing them to log in again.

```mermaid
sequenceDiagram
    participant App as driver-app
    participant API as Django Backend
    participant PG as PostgreSQL

    App->>API: POST /v1/auth/login
    API-->>App: access_token (10m) + refresh_token (7d)
    loop Every 30s (heartbeat_seconds)
        App->>API: GET /v1/auth/me
        API->>PG: Verify User.is_active & Driver.is_active
        API-->>App: 200 OK
    end
    Note over App,API: On 401 (expired access token)
    App->>API: POST /v1/auth/refresh
    API->>PG: Blacklist old refresh token, issue new pair
    API-->>App: New access_token + refresh_token
    App->>API: Retry original request
```

---

## 4. End-to-End Flows Step by Step

### A. Punch In / Punch Out Flow
1. **GPS Pre-Warming:** As soon as HomeScreen opens, LocationService.prewarmLocation() silently grabs a location fix once in the background.
2. **Button Tap ("Acquiring GPS..."):** When the driver taps Punch In or Punch Out, AttendanceProvider sets punchPhase = "Acquiring GPS...".
   - LocationService checks if a cached fix from the last **15 seconds** (within **50m** accuracy) exists. If yes, it returns in < 50ms. Otherwise, it tries high-accuracy GPS (max **3s**), then low-accuracy fallback (max **2s**).
3. **API Request ("Saving punch..."):** AttendanceProvider switches punchPhase = "Saving punch..." and sends POST /v1/attendance/punch-in (or punch-out) with a fresh UUIDv4 client_request_id.
4. **Backend Transaction:**
   - Checks Redis (idem:{req_id}) for duplicates.
   - Locks the driver's row in PostgreSQL (select_for_update()) so two punches can't happen simultaneously.
   - Checks open/today shifts in **one query** and auto-closes any stale shift.
   - Saves the ShiftPunch row and an OutboxEvent row, writes idem:{req_id} to Redis (24h TTL), and commits.
5. **Post-Commit Background Work:**
   - transaction.on_commit(...) dispatches evaluate_attendance_task (recalculates AttendanceMaster with up to 3 automatic retries, falling back to sync if Celery/Redis is down) and process_outbox_event_task (writes analytics to MongoDB on Punch Out).

### B. Leave Request & Leave Records Flow
- **Submit (RequestLeaveScreen):** Driver picks leave type, dates, full/half day, reason, and optional file (via FilePicker), then sends POST /v1/driver/leaves. Django checks for overlapping dates (409 if conflict) and saves a pending row in PostgreSQL driver_leave.
- **View (LeaveRecordsScreen):** Calls GET /v1/driver/leaves and filters by All, Pending, Approved, or Rejected.
- **Admin View (admin-web):** Shows up in **Leave Calendar** (/v1/admin/leaves/calendar) and under the **Applied** count in **Employee Leave Tracker** (/v1/admin/leaves/employee). *(LeaveGranterPage.tsx is a separate batch-grant UI that is currently local-only.)*

### C. Daily Expenses Flow
- **Submit (DailyExpensesScreen):** Driver enters category, date, amount, description, and attaches a receipt file (jpg/jpeg/png/pdf via FilePicker). The app sends a multipart/form-data request to POST /v1/driver/expenses.
- **Backend:** Computes the receipt's SHA-256 hash to block duplicate bills (409 Conflict), saves the file to storage, links the shift for that date if any, and creates a ReimbursementClaim (status = PENDING) in PostgreSQL.

---

## 5. Design Rules & UI Conventions

### Visual Theme ([app_theme.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/config/app_theme.dart))
- **Brand Colors:** primaryNavy (#0F2B48), deepObsidian (#0B1E33), crimson (#B91C1C for Punch Out / Cancel / active tabs), emeraldGreen (#047857 for Punch In / Submit), amber (#F59E0B), errorRed (#BA1A1A).
- **Surfaces & Text:** canvas (#F8FAFC), surface (#FFFFFF), mutedGray (#F1F5F9), border (#E2E8F0), textPrimary (#0F172A), textSecondary (#334155), textMuted (#94A3B8).
- **Font:** Inter.

### Behavioral & Performance Rules ([app_context.md](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/app_context.md))
1. **First-Login-Only Onboarding:** ProfileSetupScreen and ForceChangePasswordScreen run only once on first login (or when an admin resets the driver's password). Setup is marked complete locally **only after** POST /v1/auth/profile-setup succeeds on the server.
2. **Keep Bottom Navigation Visible:** MainNavigationScreen wraps MenuScreen in a nested Navigator so sub-screens (Duty Records, Leave Records, Request Leave, Daily Expenses) keep the bottom bar (Duty Status | Menu | Profile) visible.
3. **3-Minute Safety Window:** After Punch In, Punch Out is locked for 180s while Cancel Punch is enabled for 190s with a live countdown.
4. **Zero-Lag UI Rendering:**
   - The 1-second clock uses ValueNotifier<DateTime> so only the clock text repaints each second.
   - HomeScreen uses context.select and Selector so unrelated provider updates don't rebuild the whole screen.
   - Tabs in MainNavigationScreen are lazy-mounted only when first visited.

---

## 6. Component-by-Component Map of driver-app (Easy Explanation)

Think of driver-app like a small company where each folder has one clear job:
- **services/** = Tools that talk to the outside world (Internet & Phone GPS).
- **providers/** = The "brains" that remember your data and tell the screen when to update.
- **screens/** = What the driver actually sees and taps.
- **widgets/** = Reusable UI building blocks shared across screens.

### A. Entry Point & Navigation Shell
1. **The Front Door ([lib/main.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/main.dart))**
   - Starts the app, creates the two "brains" (AuthProvider and AttendanceProvider), and shows AuthWrapper.
   - AuthWrapper acts like a traffic cop:
     - Checking saved token -> shows Splash screen.
     - Not logged in -> shows LoginScreen.
     - Logged in for the very first time -> shows ProfileSetupScreen.
     - Admin reset your password -> shows ForceChangePasswordScreen.
     - Everything ready -> shows MainNavigationScreen.
2. **The 3-Tab Frame ([lib/screens/main_navigation.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/main_navigation.dart))**
   - Holds the bottom navigation bar (**Duty Status** | **Menu** | **Profile**).
   - **Smart optimization:** It only builds a tab the first time you tap it (lazy mounting) so startup stays fast, and wraps the Menu tab in its own mini-Navigator so opening sub-pages never hides the bottom bar.

### B. Services (Talking to the Server & Phone Hardware)
3. **The Phone Line to the Server ([lib/services/api_service.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/services/api_service.dart))**
   - One shared Dio HTTP client used by the entire app.
   - Automatically attaches your JWT token from RAM to every request.
   - If a token expires (401), it quietly refreshes it once in the background and retries the request; if the session is dead, it triggers a clean logout.
   - In debug mode, if the main URL fails, it tests all local dev URLs at the same time (concurrently) so you don't wait 16 seconds.
4. **The GPS Finder ([lib/services/location_service.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/services/location_service.dart))**
   - Checks if phone Location is turned on and permission is granted.
   - Pre-warms GPS once when HomeScreen opens, reuses a very fresh fix (<= 15s old, <= 50m accurate), or waits at most 3s (high) + 2s (low) for a new fix. Also detects fake/mocked GPS apps.

### C. Providers (The App's Memory & State Brains)
5. **The Login & Profile Brain ([lib/providers/auth_provider.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/providers/auth_provider.dart))**
   - Remembers who is logged in, their driver name, branch, and default ride category.
   - Runs the 30-second background heartbeat (GET /v1/auth/me) to detect if an admin deactivated the driver or reset their password.
   - Fetches server polling intervals (/v1/config/app) and ensures first-time profile setup is saved on the server before marking it done locally.
6. **The Shift & Attendance Brain ([lib/providers/attendance_provider.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/providers/attendance_provider.dart))**
   - Remembers today's shift (OPEN vs CLOSED), whether you can Punch In or Cancel, and past shift history.
   - Generates a unique UUIDv4 per punch tap so double-taps never create duplicate shifts.
   - Updates punchPhase ("Acquiring GPS..." -> "Saving punch...") so the button tells the driver what it is doing, and runs a 1-second timer for the 3-minute Cancel Punch countdown.

### D. Main Screens & Menu Sub-Screens
7. **Duty Status / Home ([lib/screens/home_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/home_screen.dart))** — Live digital clock, shift timings, ride category switcher, Punch In / Punch Out / Cancel Punch buttons, and auto-close notification bell.
8. **Menu Hub ([lib/screens/menu_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/menu_screen.dart))** — Clean 2x2 grid linking to Duty Records, Leave Records, Request Leave, and Daily Expenses.
9. **Duty Records ([lib/screens/records_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/records_screen.dart))** — Past shift list with date filters (Today to Last Month) and status filters (All, In Progress, Completed).
10. **Request Leave ([lib/screens/request_leave_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/request_leave_screen.dart))** & **Leave Records ([lib/screens/leave_records_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/leave_records_screen.dart))** — Submit new leave requests and track Pending / Approved / Rejected status from PostgreSQL.
11. **Daily Expenses & Expense Records ([daily_expenses_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/daily_expenses_screen.dart), [expense_records_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/expense_records_screen.dart))** — Submit Fuel/Toll/Parking/Food claims with receipt uploads and track Pending / Approved / Paid / Rejected status.
12. **Live Tracking, Offline Queue & Device Reliability ([live_ping_service.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/services/live_ping_service.dart), [offline_ping_queue.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/services/offline_ping_queue.dart), [telemetry_metrics_service.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/services/telemetry_metrics_service.dart), [device_reliability_service.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/services/device_reliability_service.dart))** — Sends 30s balanced-accuracy GPS pings via foreground service, batches uploads to /v1/driver/live/pings/batch using an SQLite offline queue (2,000-row cap, exponential backoff), logs battery/temp/data metrics, and warns drivers about OEM battery restrictions.
13. **Profile & Onboarding ([profile_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/profile_screen.dart), [profile_setup_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/profile_setup_screen.dart), [force_change_password_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/force_change_password_screen.dart), [login_screen.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/screens/login_screen.dart))** — Sign in, one-time DL/DOB setup, 2-step password change, and logout.
14. **Shared Widgets ([category_picker_sheet.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/widgets/category_picker_sheet.dart), [app_brand_header.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/widgets/app_brand_header.dart), [dashed_border_box.dart](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/lib/widgets/dashed_border_box.dart))** — Searchable ride category sheet, top brand bar, and dashed file-upload box.

---

## 7. Android Release vs. Debug Rules

- **Minimum Android Version:** Pinned to minSdk = 26 (Android 8.0) in [build.gradle.kts](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/android/app/build.gradle.kts).
- **Release ([main/AndroidManifest.xml](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/android/app/src/main/AndroidManifest.xml)):** Enforces HTTPS only (no cleartext HTTP), declares background location, foreground location service, notification, and battery-exemption permissions, and keeps **Impeller** enabled for smooth GPU rendering on physical phones.
- **Debug ([debug/AndroidManifest.xml](file:///c:/Autoriders_Group/Automations/Internship_project/driver-app/android/app/src/debug/AndroidManifest.xml)):** Enables usesCleartextTraffic="true" (for local http:// dev servers) and EnableImpeller=false (to prevent emulator crashes).
- **Build Command:**
  ```powershell
  cd c:\Autoriders_Group\Automations\Internship_project\driver-app
  flutter build apk --release --dart-define=API_BASE_URL=https://test.autoriders.download
  ```

---

## 8. Parts Yet to Be Worked On (Missing / Incomplete Connections)

*(Note: Live Map telemetry via LivePingService, Expense description + ExpenseRecordsScreen + OCR task hook, and Admin LeaveGranterPage.tsx are now implemented. The remaining incomplete connections are listed below.)*

1. **Leave Supporting Document Upload (driver-app -> backend)**
   - **What exists:** RequestLeaveScreen lets the driver attach a file via FilePicker.
   - **What is missing:** POST /v1/driver/leaves only sends JSON fields, and DriverLeave in PostgreSQL has no attachment_key column yet — so the picked file is not uploaded or visible to admins on LeaveCalendarPage.

2. **Driver Payslip / Earnings & Loan EMI View (driver-app)**
   - **What exists:** Payroll runs, allowances, tax rules, and published payslips exist in backend (payroll_published) and admin-web.
   - **What is missing:** driver-app has no Payslip / Earnings screen for drivers to view their monthly net salary, deductions, or loan repayment schedules.

3. **Real Image/PDF OCR Engine for process_expense_ocr_task (backend)**
   - **What exists:** process_expense_ocr_task runs asynchronously via Celery, logs to MongoDB expense_ocr_results, and checks UTF-8 text receipts.
   - **What is missing:** Binary camera photos (JPG/PNG) and scanned PDFs are marked COMPLETED without amount extraction because no OCR engine (e.g., Tesseract or Cloud Vision) is wired yet.

4. **Push Notifications (FCM) for Driver Events**
   - **What is missing:** No Firebase Cloud Messaging (FCM) integration exists to notify drivers in real time when an admin approves/rejects a leave, approves an expense claim, or auto-closes a stale shift.

---

## 9. Critical Analysis — Current Faults, Bottlenecks & Solutions

*(Points 1, 5, 7, 8, 9, 10, 11, 12, and 13 from the audit have been implemented and verified via flutter analyze + 12/12 unit/widget tests. Real-phone 12h battery/heat measurements, integration_test, patrol native dialog tests, and firebase_crashlytics remain to be run on physical Android 8+ devices.)*

| # | Rank | Phase | Status | Fault / Bottleneck | Where It Happens | Impact | Solution |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | MEDIUM | Phase 6 | **Resolved** | **Android 11+ & 13+ runtime permissions not requested for background/notifications** | driver-app/lib/services/device_reliability_service.dart & MainActivity.kt | Android 13+ hid foreground notifications and Android 11+ needed "Allow all the time" guidance. | Implemented DeviceReliabilityService.checkAndWarnDriver() + native POST_NOTIFICATIONS request. |
| **2** | LOW-MEDIUM | Phase 4 | **Resolved** | **Uncompressed receipt photos on slow mobile networks** | driver-app/lib/screens/daily_expenses_screen.dart | Raw camera photos (5–12 MB) risked sendTimeout on 3G/4G. | Compressed JPG/PNG receipts to <= 1280px at 70% JPEG quality via flutter_image_compress before upload. |
| **3** | MEDIUM | Phase 4 | **Resolved** | **No periodic sweep for PENDING OutboxEvent rows** | backend/apps/core/tasks.py & config/settings/base.py | OutboxEvent rows stayed PENDING after transient Redis/MongoDB outages. | Added core.replay_pending_outbox_events Celery Beat task every 5 minutes. |
| **4** | MEDIUM | Phase 7 | **Resolved** | **Silent AttendanceMaster lag if celery_worker is down in prod** | backend/apps/shifts/tasks.py & config/settings/base.py | AttendanceMaster lagged if worker restarted or missed a task. | Added shifts.reconcile_recent_attendance Celery Beat task every 10 minutes. |
| **5** | MEDIUM | Phase 2–7 | **Resolved (Patrol Pending)** | **No automated widget/unit tests in driver-app** | driver-app/test/ & integration_test/ | Previously had zero automated tests. | Added unit/timer/API/SQLite/widget tests + integration_test/app_flow_test.dart; patrol native dialog tests require real device. |
| **6** | LOW | Phase 4 | **Resolved** | **Hardcoded defaultBaseUrl & debug candidate LAN IPs** | driver-app/lib/services/api_service.dart & scripts/build_release.ps1 | Debug mode kept 8 stale LAN IPs and release lacked a standard build script. | Trimmed candidateUrls to standard localhost/emulator/prod URLs and added scripts/build_release.ps1 enforcing API_BASE_URL. |
| **7** | HIGH | Phase 3 | **Resolved** | **Continuous enableWakeLock + LocationAccuracy.high + 20s ping interval** | driver-app/lib/services/live_ping_service.dart | Caused high battery drain (>5%/hr) and phone heat (>42°C) over 12h shifts. | Switched to 30s interval, LocationAccuracy.medium, enableWakeLock: false, and 60s stationary throttling. |
| **8** | HIGH | Phase 4 | **Resolved** | **Unbatched sequential ping uploads & missing ping idempotency** | driver-app/lib/services/live_ping_service.dart & backend/apps/live/views.py | Replaying offline pings sequentially woke cellular radio repeatedly and risked duplicates. | Added POST /v1/driver/live/pings/batch with client_ping_id Redis deduplication and exponential backoff. |
| **9** | HIGH | Phase 4 | **Resolved** | **Offline ping queue in FlutterSecureStorage capped at 100 items** | driver-app/lib/services/offline_ping_queue.dart | AES-GCM JSON blob burned CPU and dropped pings after ~50 min offline. | Replaced with SQLite OfflinePingQueue (2,000-row cap, v1->v2 migration, delete only after 2xx). |
| **10** | MEDIUM-HIGH | Phase 5 | **Resolved** | **Background timers (1s clock, 30s heartbeat, 60s sync) never pause** | driver-app/lib/screens/home_screen.dart & providers/auth_provider.dart | Timers and polling kept running while app was minimized. | Added WidgetsBindingObserver to pause UI/sync/heartbeat timers in background and resume on foreground. |
| **11** | MEDIUM | Phase 3 | **Resolved** | **Duplicate GPS calls between LivePingService stream & punchIn/out** | driver-app/lib/services/location_service.dart & live_ping_service.dart | Punch In/Out called GPS independently while LivePingService stream was active. | LocationService.getCurrentLocation() now reuses LivePingService().latestFreshLocation first. |
| **12** | MEDIUM | Phase 6 | **Resolved** | **OEM battery-saver restrictions & unpinned minSdk** | driver-app/android/app/build.gradle.kts & device_reliability_service.dart | OEMs killed background tracking silently and minSdk was unpinned. | Pinned minSdk = 26 and added battery-exemption + OEM warning dialog. |
| **13** | LOW | Phase 2 & 5 | **Resolved (Crashlytics Open)** | **AuthProvider._heartbeatTimer not cancelled on dispose & no Crashlytics** | driver-app/lib/providers/auth_provider.dart & telemetry_metrics_service.dart | AuthProvider lacked dispose() and baseline metrics/crash telemetry. | Overrode AuthProvider.dispose() and added TelemetryMetricsService; firebase_crashlytics pending Firebase config. |

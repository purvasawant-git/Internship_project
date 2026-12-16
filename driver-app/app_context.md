Driver Mobile App (`driver-app`) — Behavioral Map

### A. App Open & Authentication (`LoginScreen` → `ForceChangePasswordScreen` / `ProfileSetupScreen`)
* **User Expectation**: Tap Login → enter app in `< 1s` without hanging; clear error message if wrong password or offline.
* **First-Login-Only Basic Data Rule**:
  * User must only input basic necessary data (`dob`, `dl_number`, `dl_expiry`, `ride_category_id` in `ProfileSetupScreen`, plus initial password change in `ForceChangePasswordScreen` if `must_change_password = true`) **only on 1st login**, and **never after that**.
  * Once completed, `employee_profiles` (`dob`, `dl_number`, `dl_expiry`) and `drivers.ride_category_id` are persisted server-side and cached locally per `login_id` so subsequent logins skip `ProfileSetupScreen` immediately.
* **Backend & Latency Rule**:
  * Authenticate against `users` (`user_type = 'driver'`) + `drivers` via `POST /v1/auth/login` (SimpleJWT `access_token` + `refresh_token`), `GET /v1/auth/me`, `POST /v1/auth/refresh` (token rotation + blacklist), and `GET /v1/config/app` (`heartbeat_seconds`, `sync_seconds`).
  * Persist setup via `POST /v1/auth/profile-setup` (`employee_profiles` + `drivers`) and `POST /v1/auth/first-login-password`.
  * Never block `ProfileSetupScreen` on unmounted widget `context`; use `dialogCtx` and `mounted` guards.
  * Keep `api_service.dart` debug fallback short so offline errors surface quickly instead of looping dead LAN IPs.

### B. Tab 1: `Duty Status` (`HomeScreen`)
* **User Expectation**:
  * **On open**: Immediately see current shift state (`OPEN` vs `CLOSED`), live clock, and assigned Ride Category timings (`reporting_from`, `reporting_to`, `duty_hours`).
  * **Tap `Punch In` / `Punch Out` / `Cancel Punch`**: Instant tactile feedback (`< 300ms`), even in low-signal basements/highways.
  * **Background**: Periodic state sync (`sync_seconds` from `/v1/config/app`) and GPS capture on punch actions without draining battery or blocking UI.
* **Backend Wiring**:
  * `Today State`: `GET /v1/attendance/today` reads `shift_punches` (PostgreSQL) + `resolve_driver_config` and auto-closes stale open shifts.
  * `Punch In / Out / Cancel`: `POST /v1/attendance/punch-in`, `POST /v1/attendance/punch-out`, `POST /v1/attendance/cancel-punch` with `client_request_id` (UUIDv4, Redis `idem:{request_id}` 24h TTL) → PostgreSQL `shift_punches` (`in_lat`/`in_lng`/`in_accuracy_m`/`in_is_mocked`/`in_flagged`, `out_*`, `version`) + `outbox_events` in one ACID transaction → return `200 OK`.
  * `GPS Validation`: Flagged if `is_mocked` or `accuracy_m > GPS_ACCURACY_LIMIT_M`.

### C. Tab 2: `Menu` (2 × 2 Grid → Nested Navigator Keeping Bottom Bar Visible)
All 4 tiles open inside the `Menu` tab so the driver never loses the bottom navigation bar (`Duty Status | Menu | Profile`):

1. **`Duty Records` (`RecordsScreen`)**:
   * **Expectation**: Fast list of past shifts with status (`All`, `In Progress`, `Completed`) and date filter (`Today` → `Last Month`). Pull-to-refresh updates immediately.
   * **Backend**: `GET /v1/attendance/history` reading indexed `shift_punches` by `(driver_id, business_date)`.
2. **`Leave Records` (`LeaveRecordsScreen`)**:
   * **Expectation**: Instant visibility into leave status (`Pending`, `Approved`, `Rejected`, `Availed`), approver name, and reason.
   * **Backend**: Read PostgreSQL `driver_leave` (`DriverLeave`) filtered by `driver_id` + `status`.
3. **`Request Leave` (`RequestLeaveScreen`)**:
   * **Expectation**: Pick Leave Type (`Casual Leave`, `Sick Leave`, `Earned Leave`, or custom `Others`), Start/End Date, Day Type (`Full Day`, `First Half`, `Second Half` auto-computes `0.5 day`), Reason, optional supporting document → tap `SUBMIT REQUEST` → immediately see it as `Pending` in `Leave Records`.
   * **Backend**: Insert PostgreSQL `driver_leave` (`status = 'pending'`) + `outbox_events`.
4. **`Daily Expenses` (`DailyExpensesScreen`)**:
   * **Expectation**: Pick Category (`Fuel`, `Toll`, `Parking`, `Food`, or custom `Others`), Date, Amount (`₹`), Description, attach Receipt/Bill file → tap `SUBMIT EXPENSE` → instant confirmation without waiting for OCR.
   * **Backend**: Compress & store receipt → insert `reimbursement_claims` + `outbox_events` → async worker populates MongoDB `expense_ocr_results`.

### D. Tab 3: `Profile` (`ProfileScreen`)
* **Expectation**: View driver name, branch, category timings, DL details (`employee_profiles`), change password (`POST /v1/auth/change-password`), or logout (`POST /v1/auth/logout`, blacklisting SimpleJWT refresh tokens in PostgreSQL `token_blacklist`).

---

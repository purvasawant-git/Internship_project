# Database Table Classification (Based on UI Usage)

### Shifts (Duties → Shifts)
* **shift_punches** — Stores raw driver punch-in/out timestamps, GPS coordinates, and shift status shown in the Shifts table.
  * **Updated SQL**: id (BIGINT), driver_id (FK drivers.id), branch_id (FK branches.id), business_date, shift_no (1 or 2), punch_in_at, punch_out_at, in_lat, in_lng, in_accuracy_m, in_is_mocked, in_flagged, out_lat, out_lng, out_accuracy_m, out_is_mocked, out_flagged, status (OPEN | CLOSED | ADJUSTED | AUTO_CLOSED | CANCELLED), category, version, updated_at *(removed client_request_id_in, client_request_id_out; deduplication via Redis + UNIQUE driver_id, business_date, shift_no)*.
  * **Frontend Connection**:
    * **Managed in**: Duties → Shifts (Shifts table, Shift Review / Correction modals, Manual Add Shift) and Driver Mobile App (Punch In / Out, Records).
* **attendance_adjustments** *(Legacy — Replaced by MongoDB attendance_audits)* — Logs manual punch-in/out edits made from the Shift Correction and Shift Review modals on the Shifts page.
  * **Current SQL**: id (BIGINT), shift_id (FK shift_punches.id), admin_id (FK admin_users.id), old_values (JSON), new_values (JSON), reason, created_at.
  * **Frontend Connection**:
    * **Managed in**: Duties → Shifts (Shift Review & Shift Correction modals).
  * **Design Note**: Offloaded to MongoDB attendance_audits (via outbox_events) to unify with flag resolutions into one variable-shape audit trail.

### Attendance (Chauffeur Management → Attendance / Leave / Holiday List)
* **attendance_master** — Powers the daily Present/Absent/Holiday/Review matrix on the Attendance Overview page.
  * **Updated SQL (Optimal Redesign)**: id (BIGINT), driver_id (FK drivers.id), branch_id (FK branches.id), date, status (present | absent | holiday | overtime | review), worked_on_offday, duty_hours_worked, overtime_hours, allowance_amount, allowance_details (JSON, NULL unless > 0), is_flagged (BOOLEAN, indexed), flag_mask (SMALLINT UNSIGNED bitmask), auto_marked, locked_by_override, note, updated_by (FK admin_users.id), evaluated_at, updated_at *(removed is_in_progress, previous_status, flags/reason_codes JSON, and 6 corrected_* columns)*.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Attendance (Monthly matrix, Waiver modal, Batch save) and Payroll → Process.
* **attendance_flag_resolutions** *(Legacy — Replaced by MongoDB attendance_audits)* — Records supervisor waivers and allowance overrides submitted through the Attendance Waiver modal.
  * **Current SQL**: id (BIGINT), attendance_day_id (FK attendance_master.id), driver_id (FK drivers.id), date, flag_type, action, admin_id (FK admin_users.id), reason, old_values (JSON), new_values (JSON), created_at.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Attendance (Attendance Waiver modal).
  * **Design Note**: Offloaded to MongoDB attendance_audits (via outbox_events) so all attendance interventions live in one append-only collection.
* **attendance_configs** *(Legacy — Replaced by MongoDB attendance_configs)* — Previously held flat grace windows, geofence radius, and weekly-off rules in MySQL.
  * **Design Note**: Offloaded to MongoDB attendance_configs (hierarchical driver > category > branch > global, cached 5 min in Redis config:att:{driver_id}). Do not read/write to MySQL attendance_configs once MongoDB is active.
* **driver_leave** — Tracks driver leave requests, senior approvals, and deductions displayed under Chauffeur Management → Leave.
  * **Updated SQL**: id (BIGINT), driver_id (FK drivers.id), leave_type (CL | SL | EL | LWP | adjusted), from_date, to_date, days (DECIMAL 4,1), duration_type (full_day | first_half | second_half), status (pending | approved | rejected | availed), reason, created_by, approved_by (FK admin_users.id), approved_at, created_at.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Leave (Leave Calendar, Employee Leave, Senior Approval), Driver Mobile App (Leave Request), and Payroll → Process.
* **attendance_holidays (holiday_list)** — Stores branch-scoped, category-scoped, and national holidays managed in Chauffeur Management → Admin Tools → Holiday List.
  * **Updated SQL**: id, date, name, branch_id (0 = all branches / national), category_scope (ALL or category), is_national, created_by (FK admin_users.id) *(removed created_at; UNIQUE date, branch_id, category_scope)*.
  * **Frontend Connection**:
    * **Managed in**: Chauffeur Management → Admin Tools → Holiday List and referenced in Attendance evaluation and Payroll → Process.

### Driver Master (Master → Driver)
* **drivers** — Core chauffeur registry backing the Drivers Master table, Add/Edit Driver modals, and mobile app authentication.
  * **Updated SQL**: id, name (UK normalized), mobile (UK), login_id, password_hash, branch_id (FK branches.id), ride_category_id (FK ride_categories.id), source_company, employment_type (regular | contractual | adhoc), must_change_password, is_active, token_version, created_at *(removed login_type, emp_code)*.
  * **Frontend Connection**:
    * **Managed in**: Master → Driver (Drivers Registry, Add/Edit Driver modals)
    * **Referenced in**: Duties → Shifts, Live, Chauffeur Management → Attendance / Leave, Payroll, and Driver Mobile App.
* **employee_profiles** — Sensitive 1:1 HR, KYC, and banking profile restricted strictly to super_admin and payroll_manager.
  * **Updated SQL**: driver_id (PK/FK drivers.id), dob, doj, leaving_date, gender, is_disabled, esic_is_eligible, esic_active_until (YYYYMM), dl_number, dl_expiry, pan_number_enc, bank_name, bank_account_no_enc, bank_ifsc, pf_number_enc, updated_at *(removed designation, esic_number_enc, uan_number_enc; added gender, is_disabled, esic_is_eligible, esic_active_until)*.
  * **Frontend Connection**:
    * **Managed in**: Master → Driver (Driver Profile modal sensitive fields) and Payroll → Process / Published Payslips (PAN, Bank, PF, Gender for PT).
* **Design Notes (Drivers & Auth)**:
  * **Why split drivers and employee_profiles**: Enables MySQL table-level GRANT isolation (DPDP Act 2023) so only svc_payroll reads PAN, Bank Account, IFSC, PF, and DOB while svc_operations/svc_attendance only read drivers; also keeps drivers lean for high-frequency punches. Keeping them together loses this DB-level isolation.
  * **created_at**: Kept on drivers to track app account creation (separate from HR doj); employee_profiles only needs updated_at to audit KYC/bank edits.

### Admin Master (Master → Admins)
* **admin_users** — Stores portal admin accounts, RBAC roles, and branch/category permissions managed in the Admins Registry page.
  * **Final SQL**: id, name, email (UK), mobile, password_hash, role, branch_id (FK branches.id), allowed_branch_ids (JSON), allowed_category_ids (JSON), permissions (JSON), is_active, must_change_password, last_login_at, created_by_id (FK admin_users.id), created_at.
  * **Frontend Connection**:
    * **Managed in**: Master → Admins
    * **Used in**: Login and Header Profile / Change Password modals.

### Payroll (Payroll → Inputs / Process / Verify / Published Info)
* **payroll_groups** — Groups drivers by branch, ride category, and pay-cycle day for batch payroll execution.
  * **Updated SQL**: id, name, branch_id (FK branches.id, NULL = all), category_id (FK ride_categories.id, NULL = all), pay_cycle_day, is_active.
  * **Frontend Connection**: Payroll → Process (batch grouping and filter scope).
* **allowance_types** — Master catalog of variable allowance heads (Mobile, Outstation, Bonus, Travel, Cleaning, STR, Other) and taxability flags.
  * **Updated SQL**: id, code (UK), name, is_taxable, is_active.
  * **Frontend Connection**: Payroll → Process (Extra Allowances columns) and Payroll → Published Info → Payslip.
* **payroll_runs** — Monthly payroll batch header tracking status lifecycle, aggregate totals, and audit lock timestamps.
  * **Updated SQL**: id, pay_month (INT YYYYMM), branch_id (FK branches.id, NULL = all), payroll_group_id (FK payroll_groups.id), status (DRAFT | COMPUTED | VERIFIED | LOCKED | PUBLISHED | PAID), total_drivers, total_gross, total_deductions, total_net_pay, locked_by (FK admin_users.id), locked_at, published_at, created_by (FK admin_users.id), created_at.
  * **Frontend Connection**: Payroll → Process, Payroll → Verify → Quick Salary Statement, and Payroll → Published Info.
* **payroll_lines** — Lean immutable monthly salary snapshot per driver (avoids 53-column bloat using core totals + JSON snapshots + itemized child tables).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), pay_month (INT YYYYMM), driver_id (FK drivers.id), branch_id (FK branches.id), ride_category_id (FK ride_categories.id), days_pay, att_gross_pay, extra_allowances_total, total_ot, total_gross_payout, total_deductions, net_pay, package_snapshot (JSON), attendance_snapshot (JSON — includes frozen monthly attendance counts and hours), is_stopped, is_manually_edited, payment_status (PENDING | PAID | HOLD), utr_reference, created_at, updated_at.
  * **Frontend Connection**: Payroll → Process (53-column table), Payroll → Verify → Quick Salary Statement, and Payroll → Published Info (Payslip, CTC Payslip, OT Payslip, IT Statement).
* **payroll_extra_allowances** — Itemized extra allowance entries per driver per payroll run (Mobile, Outstation, Bonus, Travel, Cleaning, STR, Other).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), pay_month (INT YYYYMM), driver_id (FK drivers.id), allowance_code, amount, remarks, created_by (FK admin_users.id).
  * **Frontend Connection**: Payroll → Process (Extra Allowances group) and Payroll → Published Info → Payslip.
* **payroll_deduction_entries** — Itemized statutory and custom deduction rows per driver per payroll run (PF Emp/Empr, ESIC Emp/Empr, PT, Fines, Penalty, Loan EMI, Extra Adjustments, TDS).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), pay_month (INT YYYYMM), driver_id (FK drivers.id), deduction_type, amount, reason, created_by (FK admin_users.id).
  * **Frontend Connection**: Payroll → Process (Deductions group) and Payroll → Published Info (Payslip, IT Statement).
* **driver_loans** — Tracks driver loan/advance principals, EMI counts, repaid balances, and up to two guarantor drivers.
  * **Updated SQL**: id, loan_code (UK), driver_id (FK drivers.id), principal, interest_rate, installments, monthly_emi, repaid_amount, balance_amount, granter_1_driver_id (FK drivers.id), granter_2_driver_id (FK drivers.id), status (ACTIVE | CLOSED), disbursed_at, created_at.
  * **Frontend Connection**: Payroll → Inputs → Loan.
* **loan_repayment_schedule** — Tracks month-by-month EMI installments, principal/interest split, and remaining loan balance per payroll run.
  * **Updated SQL**: id (BIGINT), loan_id (FK driver_loans.id), installment_no, due_month (INT YYYYMM), deduction_date, principal_paid, interest_paid, total_emi, remaining_balance, payroll_run_id (FK payroll_runs.id), status (SCHEDULED | DEDUCTED | SKIPPED).
  * **Frontend Connection**: Payroll → Published Info → Loan Statement and Payroll → Process (Loan / Advance deduction).
* **reimbursement_claims** — Stores driver cash expense claims (toll, parking, fuel), MinIO receipt object keys, SHA-256 duplicate guards, and OCR verification status.
  * **Updated SQL**: id (BIGINT), claim_code (UK), driver_id (FK drivers.id), shift_id (FK shift_punches.id, nullable), expense_type (TOLL | PARKING | FUEL | OTHER), bill_date, claimed_amount, approved_amount, ocr_extracted_amount, ocr_status (PENDING | COMPLETED | FAILED), ocr_mismatch_flag, receipt_object_key, image_sha256 (UK), payout_pay_month (INT YYYYMM), status (PENDING | APPROVED | PAID | REJECTED), approved_by (FK admin_users.id).
  * **Frontend Connection**: Payroll → Inputs → Reimbursement, Driver Mobile App (Expense Photo Upload), and Payroll → Process (Reimbursement Amount).
* **salary_holds** — Records active or resumed Stop Salary holds for drivers effective from a target payroll month.
  * **Updated SQL**: id, driver_id (FK drivers.id), effective_pay_month (INT YYYYMM), reason, status (HELD | RESUMED), added_by (FK admin_users.id), added_at, resumed_by (FK admin_users.id), resumed_at.
  * **Frontend Connection**: Payroll → Inputs → Stop Salary and Payroll → Process (is_stopped flag).
* **payroll_arrears** — Tracks retroactive salary revision differences (Basic, HRA, Conv, Other Allowance) queued for payout in a future payroll month.
  * **Updated SQL**: id, driver_id (FK drivers.id), arrear_for_month (INT YYYYMM), payout_pay_month (INT YYYYMM), basic_diff, hra_diff, conv_diff, other_diff, grand_total, status (PENDING | CALCULATED | DISBURSED).
  * **Frontend Connection**: Payroll → Inputs → Arrears and Payroll → Process.
* **final_settlements** — Stores full-and-final (F&F) exit settlements including earned salary, gratuity, leave encashment, deductions, and lock status.
  * **Updated SQL**: id, driver_id (FK drivers.id), leaving_date, settlement_date, earned_salary, gratuity, leave_encashment, deductions, net_pay, is_locked, processed_by (FK admin_users.id), processed_at.
  * **Frontend Connection**: Payroll → Inputs → Final Settlement.
* **payroll_stage_log** — Audit log of every payroll run workflow transition (DRAFT → COMPUTED → VERIFIED → LOCKED → PUBLISHED → PAID).
  * **Updated SQL**: id (BIGINT), run_id (FK payroll_runs.id), from_stage, to_stage, admin_id (FK admin_users.id), note, created_at.
  * **Frontend Connection**: Payroll → Verify → Quick Salary Statement (Lock & Publish audit trail).

### Other (Master → Categories/Branches & System)
* **branches** — Managed under Master → Branch Category and used as the depot filter across filter tabs.
  * **Updated SQL**: id, name (UK), state (VARCHAR(100)), is_active *(removed created_at)*.
  * **Frontend Connection**:
    * **Managed in**: Master → Branch Category
    * **Used as filter/scope across**: Filter tabs in Duties, Live, Chauffeur Management, Payroll, and Master.
* **ride_categories** — Managed under Master → Ride Category to define contract shift timings and allowances *(operational defaults only)*.
  * **Updated SQL**: id, name, type (Corporate | STR), branch_id (FK branches.id), reporting_from, reporting_to, working_hours_display, allowances (JSON), is_active.
  * **Frontend Connection**:
    * **Managed in**: Master → Ride Category
    * **Referenced in**: Master → Driver, Duties → Shifts, Chauffeur Management → Attendance / Leave, and Payroll.
* **persistent_sessions** — Stores long-lived refresh / Remember Me tokens and active device sessions for drivers and admins.
  * **Updated SQL**: id (BIGINT), user_type (driver | admin), user_id, token_hash (UK), device_id, ip_address, expires_at, revoked_at, created_at.
  * **Frontend Connection**:
    * **Used in**: Login (Remember Me) and Driver Mobile App persistent authentication (no dedicated UI table).
  * **Design Note**: Optional — not needed for short-lived JWT + token_version + Redis sessions; needed only for 30-day Remember Me tokens surviving a Redis flush or multi-device session revocation.
* **audit_log** — System-wide security and master-data compliance log (ownership transfers, admin creation/deactivation, driver password resets) — strictly separated from shift/attendance edits, which live in MongoDB attendance_audits.
  * **Updated SQL**: id (BIGINT), admin_id (FK admin_users.id, nullable), action, target_type, target_id (BIGINT), details (JSON), created_at.
  * **Frontend Connection**:
    * **Triggered by**: Master → Admins (Transfer Ownership, Add/Edit/Deactivate Admin), Master → Driver (Reset Password, Deactivate), and Login / Security events.
  * **design note** : Keep attendance_audits strictly for shift/attendance edits & waivers (replacing attendance_adjustments and attendance_flag_resolutions), and keep audit_log strictly for security/master events (ownership transfer, admin/driver resets).  
* **alembic_version** — Internal Alembic schema migration tracker with no frontend UI.
  * **SQL**: version_num (VARCHAR(32), PK).
  * **Frontend Connection**: None (internal backend CLI / deployment schema versioning only).

### Reliability Infrastructure (System)
* **outbox_events** — Transactional outbox table guaranteeing reliable async sync from MySQL to MongoDB and InfluxDB without slowing down punch-in.
  * **Updated SQL**: id (BIGINT), aggregate_type (SHIFT | ATTENDANCE | PAYROLL), aggregate_id (BIGINT), event_type (PUNCH_IN | PUNCH_OUT | FLAG_RESOLVED | RUN_LOCKED), payload (JSON), status (PENDING | PROCESSED | FAILED), retry_count (INT), created_at (DATETIME), processed_at (DATETIME).
  * **Frontend Connection**:
    * **Used in**: Internal background reliability (no dedicated UI table); powers async updates behind Duties → Shifts, Chauffeur Management → Attendance, and Live / Analytics.
  * **Design Note**: Punch-in touches only Redis (idempotency, lock, live geo) and MySQL (shift_punches + outbox_events in one ACID transaction). An async worker (Celery/ARQ) consumes outbox_events and writes to MongoDB and InfluxDB (location_history, duty_analytics).

### MongoDB 6.0+ Collections (Document Store)
* **attendance_audits** — Append-only unified audit trail replacing legacy attendance_adjustments and attendance_flag_resolutions, written asynchronously via outbox_events.
  * **Document Fields**: event_type, driver_id, business_date, target (scope, shift_id, attendance_master_id), action, admin (admin_id, name, role, email), reason, diff (old_values, new_values), metadata, created_at.
  * **Frontend Connection**: Duties → Shifts (Shift Review / Correction history) and Chauffeur Management → Attendance (Waiver audit log).
* **attendance_configs** — Hierarchical attendance policy documents resolved in priority order: driver > category > branch > global (cached 5 min in Redis config:att:{driver_id}).
  * **Document Fields**: scope (global | branch | category | driver), scope_id, rules (start_window_mins, evaluation_grace_mins, allowed_shortfall_mins, geofence_radius_m, weekly_off_days, offday_pay_rule, auto_mark_enabled, auto_close_stale_hours, enforce_mock_gps_block), updated_by, updated_at.
  * **Frontend Connection**: Chauffeur Management → Attendance (9-Rule Engine evaluation) and Driver Mobile App (Punch In / Out validation).
* **salary_configs** — Effective-dated compensation packages and overtime rates per category default template or individual driver override.
  * **Document Fields**: scope (category | driver), scope_id, branch_id, effective_from, effective_to, monthly_gross_ctc, components (earnings: basic, hra, conveyance, other_allowance; overtime: ot_rate_per_hour, sunday_ot_multiplier, holiday_ot_multiplier; variable_allowances), created_by, created_at.
  * **Frontend Connection**: Payroll → Inputs → Salary, Payroll → Inputs → Overtime Rate, and Payroll → Process (snapshotted into payroll_lines at run time).
* **tax_regime_rules** — Hierarchical statutory tax rules (global Central PF/ESIC/TDS, state PT slabs, branch custom columns) snapshotted into MySQL payroll_lines/payroll_deduction_entries at run time.
  * **Document Fields**: scope (global | state | branch), scope_id, effective_from, effective_to, pf_emp_pct, pf_empr_pct, pf_wage_ceiling, pf_components, esic_emp_pct, esic_empr_pct, esic_wage_ceiling, esic_disabled_ceiling, esic_min_daily_wage_exempt, esic_eligibility_components (excludes OT), esic_deduction_components (includes OT), pt_slabs (operator, min_inr, max_inr, amount_inr, gender, month_override), tds_slabs, custom_columns (title, pct, base), is_active.
  * **Frontend Connection**: Payroll → Inputs → Income Tax, Payroll → Process, and Payroll → Published Info (Payslip, CTC Payslip, IT Statement).
  * **Backend Design Rules**:
    * **Separate Employee vs. Employer & Effective Dating**: PF (12% / 12%) and ESIC (0.75% / 3.25%) track employee deductions (Net Pay) and employer contributions (CTC/challan) separately, versioned via effective_from and effective_to.
    * **PF Wage Ceiling & Rounding**: Caps statutory PF on Basic at ₹15,000 (₹1,800/mo) unless NULL (uncapped by default), rounded to nearest rupee (ROUND).
    * **ESIC 6-Month Cycle Lock (Apr–Sep & Oct–Mar), Exemptions & Rounding**: Eligibility (<= ₹21,000, or <= ₹25,000 when employee_profiles.is_disabled = true) is checked at cycle start (excluding OT) and locked on employee_profiles (esic_is_eligible, esic_active_until YYYYMM). Mid-cycle wage increases still deduct on actual wages (including OT), rounded up per share (CEIL); if earned_esic_wages / paid_days <= ₹176/day, employee 0.75% is ₹0 while employer 3.25% still applies.
    * **State-Driven PT Slabs (₹) & Dynamic Columns**: Multi-slab flat rupee (₹) PT rules per state (supporting gender and Feb ₹300 overrides) + dynamic custom_columns without schema migrations.
  * **Frontend Design Rules**:
    * Central policy bar above the table for PF cap, ESIC limits/exemptions, and TDS regime; Effective From date picker; multi-slab PT modal/drawer (+ Add Slab) with flat ₹ amounts; Employer % sub-inputs; PF defaulted to Basic.
* **expense_ocr_results** — Variable-shape OCR extraction documents for driver toll, parking, and fuel receipt photos (stored in MinIO), linked by claim_id.
  * **Document Fields**: claim_id, driver_id, shift_id, raw_text, vendor_name, toll_plaza, slip_datetime, extracted_amount, confidence_score, bounding_boxes, processed_at.
  * **Frontend Connection**: Payroll → Inputs → Reimbursement (OCR verification & mismatch flagging).

### Redis (Speed, Live Geo & Ephemeral State)
* **driver:geo:live** — GEO Sorted Set storing active driver coordinates for fast proximity queries and initial Live Map snapshot without blocking KEYS scans.
  * **TTL**: Persistent (pruned when driver telemetry expires).
  * **Frontend Connection**: Live → List and Live → Map (initial fleet pin load).
* **driver:location:{id}** — Hash storing live device state (lat, lng, speed, accuracy_m, is_mocked, shift_id, branch_id, status, last_ping_utc) *(skipped heading and battery)*.
  * **TTL**: 90–120 seconds (auto-expires to mark driver Offline on the map).
  * **Frontend Connection**: Live → List and Live → Map.
* **location:updates:{branch_id}** — Branch-scoped Pub/Sub channel pushing sanitized real-time GPS updates to connected admins per branch RBAC.
  * **TTL**: Ephemeral (Pub/Sub).
  * **Frontend Connection**: Live → Map and Live → List (WebSocket real-time updates).
* **session:driver:{token}** — Hash storing active driver mobile session metadata.
  * **TTL**: 12 hours.
  * **Frontend Connection**: Driver Mobile App authentication.
* **session:admin:{token}** — Hash storing active admin portal session and cached RBAC permissions.
  * **TTL**: 8 hours.
  * **Frontend Connection**: Admin Portal Login and protected routes.
* **driver:token_version:{id}** — String caching driver token_version for instant JWT revocation without MySQL hits on every request.
  * **TTL**: Persistent (updated on logout/deactivation).
  * **Frontend Connection**: Driver Mobile App session validation.
* **idem:{request_id}** — String preventing duplicate punch-in/out submissions on flaky mobile networks.
  * **TTL**: 24 hours.
  * **Frontend Connection**: Driver Mobile App Punch In / Punch Out.
* **lock:{job_name}** — String distributed mutex preventing multiple workers from running the same cron job (auto-mark, payroll batch) simultaneously.
  * **TTL**: 5 minutes.
  * **Frontend Connection**: Background cron jobs (Attendance evaluation, Payroll processing).
* **config:att:{driver_id}** — String (JSON) caching the resolved 4-level attendance policy (driver > category > branch > global) from MongoDB.
  * **TTL**: 5 minutes.
  * **Frontend Connection**: Driver Mobile App Punch In / Out and Attendance evaluation.
* **geo:addr:{lat3}:{lng3}** — Optional String caching on-demand reverse-geocoded address labels when an admin inspects a driver row.
  * **TTL**: 24 hours.
  * **Frontend Connection**: Live → List (Current Location address display).

### MongoDB Time Series (Time-Series Telemetry & Analytics)
* **driver_location_history** (Bucket: telemetry_raw) — Stores async 30-second GPS breadcrumb pings per active driver shift (tags: driver_id, branch_id, shift_id, is_mocked; fields: lat, lng, speed, accuracy_m).
  * **Retention & Downsampling**: 90 days raw pings → Flux task downsamples to 5-minute averages (730 days) → daily summaries (forever).
  * **Frontend Connection**: Future Route Replay and shift GPS audit.
* **duty_analytics** (Bucket: analytics) — Stores per-shift duration, overtime hours, and driving vs. idle metrics written asynchronously via outbox_events on shift completion.
  * **Retention**: 730 days.
  * **Frontend Connection**: Dashboard → Overview and Chauffeur Management → Attendance / Overtime analytics.
* **dashboard_metrics** (Bucket: analytics) — Stores 5-minute pre-aggregated branch KPI counts (present, absent, flagged, on-duty) so dashboard loads avoid heavy MySQL COUNT queries.
  * **Retention**: 365 days.
  * **Frontend Connection**: Dashboard → Overview (KPI summary cards and charts).
* **api_metrics** (Bucket: observability) — Stores per-request API latency and DB query timings for backend performance monitoring.
  * **Retention**: 90 days.
  * **Frontend Connection**: Internal observability (no frontend UI table).
* **server_metrics** (Bucket: observability) — Stores 10-second host CPU, RAM, disk, and DB connection pool telemetry.
  * **Retention**: 90 days.
  * **Frontend Connection**: Internal observability (no frontend UI table).

### Upcoming Enterprise Features (Planned)
* **indicab_duties** (MySQL) — Stores synced external duties from the Indicab API to cross-verify each driver's 1st duty start time and last duty end time against punch-in/out and overtime claims.
  * **Planned SQL**: id (BIGINT), external_duty_id (UK), driver_id (FK drivers.id), business_date, duty_start_at, duty_end_at, client_name, duty_status, synced_at.
  * **Frontend Connection**: Duties → Shifts and Chauffeur Management → Attendance (flags INDICAB_TIME_MISMATCH in attendance_master.flag_mask when punch/OT timings diverge from actual Indicab duty bounds).
* **indicab_duty_raw** (MongoDB — Optional) — Archives full raw Indicab API JSON payloads (tariff, trip metadata) for dispute audits without cluttering MySQL.
  * **Frontend Connection**: Internal audit / dispute resolution (no dedicated UI table).
* **lock:indicab_sync** (Redis) — Distributed mutex + indicab:last_sync_at timestamp ensuring scheduled Indicab API polling never duplicates across workers.
  * **TTL**: 5 minutes.
  * **Frontend Connection**: Background sync job (no frontend UI).

// AutoRiders MongoDB Initialization Script (autoriders_docs)
// Run on new device: mongosh < db_init/mongo_init.js
// Or mount into Docker: /docker-entrypoint-initdb.d/mongo_init.js

const mdb = db.getSiblingDB("autoriders_docs");

// 1. Document Collections & Indexes
mdb.createCollection("attendance_audits");
mdb.attendance_audits.createIndex({ driver_id: 1, business_date: -1 });
mdb.attendance_audits.createIndex({ "target.shift_id": 1 });
mdb.attendance_audits.createIndex({ event_type: 1, created_at: -1 });

mdb.createCollection("attendance_configs");
mdb.attendance_configs.createIndex({ scope: 1, scope_id: 1 }, { unique: true });

mdb.createCollection("salary_configs");
mdb.salary_configs.createIndex({ scope: 1, scope_id: 1, effective_from: -1 });

mdb.createCollection("tax_regime_rules");
mdb.tax_regime_rules.createIndex({ scope: 1, scope_id: 1, effective_from: -1 });

mdb.createCollection("expense_ocr_results");
mdb.expense_ocr_results.createIndex({ claim_id: 1 }, { unique: true });

// 2. Time Series Collections (Replacing InfluxDB)
const tsSpecs = [
  ["driver_location_history", "ts", "driver_id", "seconds", 90 * 86400],
  ["duty_analytics", "ts", "driver_id", "minutes", 730 * 86400],
  ["dashboard_metrics", "ts", "branch_id", "minutes", 365 * 86400],
  ["api_metrics", "ts", "endpoint", "seconds", 90 * 86400],
  ["server_metrics", "ts", "host", "seconds", 90 * 86400],
];

const existing = mdb.getCollectionNames();
for (const [name, timeField, metaField, granularity, expireAfterSeconds] of tsSpecs) {
  if (!existing.includes(name)) {
    mdb.createCollection(name, {
      timeseries: { timeField, metaField, granularity },
      expireAfterSeconds,
    });
  }
}

// 3. Seed Global Attendance Config
mdb.attendance_configs.updateOne(
  { scope: "global", scope_id: "global" },
  {
    $setOnInsert: {
      scope: "global",
      scope_id: "global",
      rules: {
        default_shift_start: "09:00",
        default_shift_end: "18:00",
        default_duty_hours: 8.0,
        start_window_mins: 10,
        evaluation_grace_mins: 60,
        allowed_shortfall_mins: 15,
        geofence_radius_m: 100.0,
        standing_grace_mins: 0,
        weekly_off_days: [6],
        supervisor_max_delay_mins: 30,
        supervisor_max_shortfall_mins: 60,
        flags_requiring_escalation: [],
        offday_pay_rule: "extra_duty",
        r_payroll_treatment: "blocked",
      },
      updated_by: null,
      updated_at: new Date(),
    },
  },
  { upsert: true }
);

// 4. Seed Tax Regime Rules (Global PF/ESIC/TDS + State PT Slabs)
const taxSeeds = [
  {
    scope: "global",
    scope_id: "global",
    effective_from: new Date("2026-04-01T00:00:00Z"),
    effective_to: null,
    pf_emp_pct: 12.0,
    pf_empr_pct: 12.0,
    pf_wage_ceiling: null,
    pf_components: ["basic"],
    esic_emp_pct: 0.75,
    esic_empr_pct: 3.25,
    esic_wage_ceiling: 21000.0,
    esic_disabled_ceiling: 25000.0,
    esic_min_daily_wage_exempt: 176.0,
    esic_eligibility_components: ["basic", "hra", "conveyance", "other_allowance"],
    esic_deduction_components: ["basic", "hra", "conveyance", "other_allowance", "overtime"],
    tds_slabs: { regime: "New Regime (Sec 115BAC)", std_deduction: 75000, cess_pct: 4 },
    custom_columns: [],
    is_active: true,
  },
  {
    scope: "state",
    scope_id: "MAHARASHTRA",
    effective_from: new Date("2026-04-01T00:00:00Z"),
    effective_to: null,
    pt_slabs: [
      { gender: "Male", min_inr: 0, max_inr: 7500, amount_inr: 0, month_override: null },
      { gender: "Male", min_inr: 7501, max_inr: 10000, amount_inr: 175, month_override: null },
      { gender: "Male", min_inr: 10001, max_inr: null, amount_inr: 200, month_override: null },
      { gender: "Female", min_inr: 0, max_inr: 25000, amount_inr: 0, month_override: null },
      { gender: "Female", min_inr: 25001, max_inr: null, amount_inr: 200, month_override: null },
      { gender: "All", min_inr: 10001, max_inr: null, amount_inr: 300, month_override: 2 },
    ],
    is_active: true,
  },
  {
    scope: "state",
    scope_id: "GUJARAT",
    effective_from: new Date("2026-04-01T00:00:00Z"),
    effective_to: null,
    pt_slabs: [
      { gender: "All", min_inr: 0, max_inr: 12000, amount_inr: 0, month_override: null },
      { gender: "All", min_inr: 12001, max_inr: null, amount_inr: 200, month_override: null },
    ],
    is_active: true,
  },
  {
    scope: "state",
    scope_id: "KARNATAKA",
    effective_from: new Date("2026-04-01T00:00:00Z"),
    effective_to: null,
    pt_slabs: [
      { gender: "All", min_inr: 0, max_inr: 24999, amount_inr: 0, month_override: null },
      { gender: "All", min_inr: 25000, max_inr: null, amount_inr: 200, month_override: null },
    ],
    is_active: true,
  },
];

for (const doc of taxSeeds) {
  mdb.tax_regime_rules.updateOne(
    { scope: doc.scope, scope_id: doc.scope_id, effective_from: doc.effective_from },
    { $setOnInsert: doc },
    { upsert: true }
  );
}

print("AutoRiders MongoDB autoriders_docs initialized successfully.");

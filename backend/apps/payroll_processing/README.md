# payroll_processing

## Owns
- Models: `PayrollRun`, `PayrollLine`, `PayrollExtraAllowance`, `PayrollDeductionEntry`, `PayrollStageLog`
- URLs: `apps/payroll_processing/urls.py` (`/v1/admin/payroll/runs*`)

## Business rules
- Maker-Checker enforced: the admin who computes a `PayrollRun` (`created_by`) cannot verify, lock, or publish it.
- `PL/pgSQL` immutability triggers block edits/deletes on `LOCKED`, `PUBLISHED`, and `PAID` runs/lines and `payroll_stage_log`.
- Run totals (`total_gross`, `total_deductions`, `total_net_pay`) must equal the `Decimal` sum of its `PayrollLine` rows.

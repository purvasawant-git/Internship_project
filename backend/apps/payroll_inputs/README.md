# payroll_inputs

## Owns
- Models: `PayrollGroup`, `AllowanceType`, `DriverLoan`, `LoanRepaymentSchedule`, `ReimbursementClaim`, `SalaryHold`, `PayrollArrear`, `FinalSettlement`, `DriverSalaryPackage`, `TaxRegimeRule`, `TaxRegimeSettings`
- URLs: `apps/payroll_inputs/urls.py` (`/v1/admin/payroll/*` inputs, salaries, overtime-rates, tax-rules, loans, holds)

## Business rules
- One-way dependency: `payroll_inputs` has no imports from `payroll_processing` or `payroll_published` (`LoanRepaymentSchedule.payroll_run_id` is an integer ID reference).
- Restricted to `super_admin` and `payroll_manager` (`edit_payroll_inputs`, `view_payroll_inputs`).

## Income Tax / Statutory Rules (`TaxRegimeRule`) Behaviour
- **Why effective-dated history is immutable:** Payroll runs and published payslips depend on the exact `PF`, `ESIC`, and `PT` rules active in that month. Overwriting a past month would cause historical payslips and payment slips to disagree with the rule table.
- **Past vs Present/Future months:**
  - **Past months** (before the current month, or any month covered by a `LOCKED` / `PUBLISHED` / `PAID` payroll run) are **strictly read-only** in both UI and backend. Selecting a past month in `Effective from` displays the historical rule effective in that month with no Save/Edit controls.
  - **Present and future months** allow editing. Edits are staged locally and saved only after explicit confirmation in the modal (`Confirm & Save`), creating a new effective-dated version from `effective_from` and closing the previous version (`effective_to = effective_from`) without modifying past versions.
  - PostgreSQL `ExclusionConstraint` (`excl_tax_rule_branch_no_overlap`) enforces one active rule per branch per date range.
- **UI Layout & Column Rules (`PayrollInputsIncomeTaxPage.tsx`):**
  - **Frozen layout:** Top bar, filter bar, table header, `#`, and `Branch / State` columns remain sticky while `PF`, `ESIC`, `PT`, custom columns, and `Action` scroll horizontally and vertically.
  - **Sorting:** Clicking `Branch / State` sorts alphabetically (`asc` / `desc` / default).
  - **Protected statutory columns:** `PF`, `ESIC`, and `PT` can never be deleted. Only custom-added columns can be deleted (with confirmation).
  - **PF:** `Category` (`Capped` / `Uncapped`), `Salary Cap` (disabled when `Uncapped`), `Emp %`, `Empr %`, `Salary type` (`Gross` / `Basic`).
  - **ESIC:** `Category` (`General` default, optional `Disabled` via `+ Add slab`), `Salary type` (`Gross` / `Basic`), `Salary cap ₹`, `Exempt` (daily wage exemption), `Emp %`, `Empr %`.
  - **PT (UI design pending backend linkage):** `Deduction frequency` (`Monthly` / `Half-Yearly` / `Yearly`), `Extra month PT` (`February` / `March` / `None`), default `Male` column with `+ Add category` (`Male`, `Female`, `Disabled`), `Extra ₹`, `Range`, `Amt`, and `+ Add slab`.

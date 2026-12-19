# payroll_inputs

## Owns
- Models: `PayrollGroup`, `AllowanceType`, `DriverLoan`, `LoanRepaymentSchedule`, `ReimbursementClaim`, `SalaryHold`, `PayrollArrear`, `FinalSettlement`
- URLs: `apps/payroll_inputs/urls.py` (`/v1/admin/payroll/*` inputs, loans, holds)

## Business rules
- One-way dependency: `payroll_inputs` has no imports from `payroll_processing` or `payroll_published` (`LoanRepaymentSchedule.payroll_run_id` is an integer ID reference).
- Restricted to `super_admin` and `payroll_manager` (`edit_payroll_inputs`, `view_payroll_inputs`).

# payroll_published

## Owns
- Published payslips, statements, and reports views/exports (`apps/payroll_published/urls.py`).

## Business rules
- Serves read-only outputs from `PUBLISHED` / `PAID` `PayrollRun` and `PayrollLine` records (`export_payroll` permission).

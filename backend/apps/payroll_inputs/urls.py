from django.urls import path
from apps.payroll_inputs import driver_views, views

urlpatterns = [
    path("v1/driver/expenses", driver_views.DriverExpenseListCreateView.as_view(), name="driver-expenses"),
    path("v1/admin/payroll/groups", views.PayrollGroupListCreateView.as_view(), name="payroll-groups"),
    path("v1/admin/payroll/allowances", views.AllowanceTypeListCreateView.as_view(), name="payroll-allowances"),
    path("v1/admin/payroll/salaries", views.DriverSalaryListView.as_view(), name="payroll-salaries"),
    path("v1/admin/payroll/salaries/<int:driver_id>", views.DriverSalaryDetailView.as_view(), name="payroll-salary-detail"),
    path("v1/admin/payroll/overtime-rates", views.DriverOvertimeRateListView.as_view(), name="payroll-overtime-rates"),
    path("v1/admin/payroll/overtime-rates/<int:driver_id>", views.DriverOvertimeRateDetailView.as_view(), name="payroll-overtime-rate-detail"),
    path("v1/admin/payroll/salary-configs", views.MongoSalaryConfigView.as_view(), name="payroll-salary-configs"),
    path("v1/admin/payroll/tax-rules", views.MongoTaxRuleView.as_view(), name="payroll-tax-rules"),
    path("v1/admin/payroll/tax-rules/<int:rule_id>", views.TaxRuleDetailView.as_view(), name="payroll-tax-rule-detail"),
    path("v1/admin/payroll/loans", views.LoanListCreateView.as_view(), name="payroll-loans"),
    path("v1/admin/payroll/loans/<int:loan_id>", views.LoanDetailView.as_view(), name="payroll-loan-detail"),
    path("v1/admin/payroll/loans/<int:loan_id>/schedule", views.LoanScheduleView.as_view(), name="payroll-loan-schedule"),
    path("v1/admin/payroll/loans/<int:loan_id>/skip-month", views.LoanSkipMonthView.as_view(), name="payroll-loan-skip-month"),
    path("v1/admin/payroll/holds", views.SalaryHoldListCreateView.as_view(), name="payroll-holds"),
    path("v1/admin/payroll/holds/<int:hold_id>", views.SalaryHoldDetailView.as_view(), name="payroll-hold-detail"),
    path("v1/admin/payroll/arrears", views.PayrollArrearListCreateView.as_view(), name="payroll-arrears"),
    path("v1/admin/payroll/arrears/<int:arrear_id>", views.PayrollArrearDetailView.as_view(), name="payroll-arrear-detail"),
    path("v1/admin/payroll/reimbursements", views.ReimbursementListCreateView.as_view(), name="payroll-reimbursements"),
    path("v1/admin/payroll/reimbursements/<int:claim_id>", views.ReimbursementDetailView.as_view(), name="payroll-reimbursement-detail"),
    path("v1/admin/payroll/reimbursements/<int:claim_id>/receipt", views.ReimbursementReceiptView.as_view(), name="payroll-reimbursement-receipt"),
    path("v1/admin/payroll/settlements", views.FinalSettlementListCreateView.as_view(), name="payroll-settlements"),
    path("v1/admin/payroll/settlements/<int:settlement_id>", views.FinalSettlementDetailView.as_view(), name="payroll-settlement-detail"),
]

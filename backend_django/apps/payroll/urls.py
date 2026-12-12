from django.urls import path
from apps.payroll import views
from apps.payroll.models import PayrollRunStatus

urlpatterns = [
    path("v1/admin/payroll/components", views.SalaryComponentListCreateView.as_view(), name="payroll-components"),
    path("v1/admin/payroll/drivers/<int:driver_id>/salary", views.DriverSalaryProfileView.as_view(), name="payroll-driver-salary"),

    path("v1/admin/payroll/loans", views.LoanListCreateView.as_view(), name="payroll-loans"),
    path("v1/admin/payroll/loans/<int:loan_id>/schedule", views.LoanScheduleView.as_view(), name="payroll-loan-schedule"),

    path("v1/admin/payroll/runs", views.PayrollRunListCreateView.as_view(), name="payroll-runs"),
    path("v1/admin/payroll/runs/<int:run_id>", views.PayrollRunDetailView.as_view(), name="payroll-run-detail"),
    path("v1/admin/payroll/runs/<int:run_id>/lock", views.PayrollRunStatusActionView.as_view(target_status=PayrollRunStatus.LOCKED), name="payroll-run-lock"),
    path("v1/admin/payroll/runs/<int:run_id>/publish", views.PayrollRunStatusActionView.as_view(target_status=PayrollRunStatus.PUBLISHED), name="payroll-run-publish"),
]

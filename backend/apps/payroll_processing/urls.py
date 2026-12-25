from django.urls import path
from apps.payroll_processing import views

urlpatterns = [
    path("v1/admin/payroll/runs", views.PayrollRunListCreateView.as_view(), name="payroll-runs"),
    path("v1/admin/payroll/runs/<int:run_id>", views.PayrollRunDetailView.as_view(), name="payroll-run-detail"),
    path("v1/admin/payroll/runs/<int:run_id>/verify", views.PayrollRunVerifyView.as_view(), name="payroll-run-verify"),
    path("v1/admin/payroll/runs/<int:run_id>/reopen", views.PayrollRunReopenView.as_view(), name="payroll-run-reopen"),
    path("v1/admin/payroll/runs/<int:run_id>/lock", views.PayrollRunLockView.as_view(), name="payroll-run-lock"),
]

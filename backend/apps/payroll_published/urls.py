from django.urls import path
from apps.payroll_published import views

urlpatterns = [
    path("v1/admin/payroll/runs/<int:run_id>/publish", views.PayrollRunPublishView.as_view(), name="payroll-run-publish"),
    path("v1/admin/payroll/lines/<int:line_id>/payment", views.PayrollLinePaymentUpdateView.as_view(), name="payroll-line-payment"),
    path("v1/admin/payroll/runs/<int:run_id>/export", views.PayrollExportView.as_view(), name="payroll-run-export"),
]
